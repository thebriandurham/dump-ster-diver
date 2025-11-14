import json
import re
from typing import List, Dict, Any, Tuple
import logging
import ollama
from models import Entity, EntityType

logger = logging.getLogger(__name__)


class EntityExtractor:
    """Extracts entities from text using Ollama LLM"""
    
    def __init__(self, ollama_host: str, text_model: str):
        """Initialize entity extractor"""
        self.ollama_host = ollama_host
        self.text_model = text_model
        self.client = ollama.Client(host=ollama_host, timeout=120.0)  # 2 minute timeout
    
    def extract_entities(self, text: str, source_document: str, 
                        metadata: Dict[str, Any] = None) -> List[Entity]:
        """Extract all entities from text"""
        if not text or len(text.strip()) < 10:
            logger.info("Text too short for entity extraction")
            return []
        
        try:
            # Extract entities using LLM
            raw_entities = self._extract_with_llm(text, metadata)
            
            # Convert to Entity objects
            entities = []
            for entity_data in raw_entities:
                try:
                    entity = Entity(
                        name=entity_data['name'],
                        entity_type=EntityType[entity_data['type'].upper()],
                        confidence=entity_data['confidence'],
                        properties=entity_data.get('properties', {}),
                        source_documents=[source_document]
                    )
                    entities.append(entity)
                except Exception as e:
                    logger.warning(f"Could not create entity from {entity_data}: {e}")
            
            logger.info(f"Extracted {len(entities)} entities from document")
            return entities
        
        except Exception as e:
            logger.error(f"Error extracting entities: {e}")
            return []
    
    def _extract_with_llm(self, text: str, metadata: Dict[str, Any] = None) -> List[Dict[str, Any]]:
        """Use LLM to extract entities from text"""
        
        # Truncate very long texts
        max_length = 8000
        if len(text) > max_length:
            logger.info(f"Truncating text from {len(text)} to {max_length} characters")
            text = text[:max_length] + "\n[... text truncated ...]"
        
        # Build context from metadata
        context = ""
        if metadata:
            if metadata.get('subject'):
                context += f"Email subject: {metadata['subject']}\n"
            if metadata.get('from'):
                from_info = metadata['from']
                if isinstance(from_info, dict):
                    context += f"From: {from_info.get('name', '')} <{from_info.get('email', '')}>\n"
            if metadata.get('date'):
                context += f"Date: {metadata['date']}\n"
        
        prompt = f"""Extract named entities from the document text below.

OUTPUT FORMAT (JSON array only):
[
{{"name":"<entity_name>","type":"<ENTITY_TYPE>","confidence":<0.0-1.0>,"properties":{{"key":"value"}}}}
]

IMPORTANT: The format example above is NOT an entity to extract. Only extract entities that actually appear in the document text.

Entity Types: PERSON, ORGANIZATION, EVENT, LOCATION

Instructions:
- Only extract entities explicitly mentioned in the text
- Add properties when context is available (role, title, type, etc)
- confidence should reflect how certain you are (0.0-1.0)
- Output ONLY the JSON array starting with [
- If no entities found, output: []

{context}

Document text to analyze:
{text}

Output JSON array:"""

        try:
            logger.info(f"Calling LLM for entity extraction (model: {self.text_model})...")
            logger.debug(f"Prompt length: {len(prompt)} chars")
            
            import time
            start_time = time.time()
            
            response = self.client.generate(
                model=self.text_model,
                prompt=prompt,
                options={
                    'temperature': 0.1,  # Very low for predictable JSON output
                    'top_p': 0.9,
                    'num_predict': 2048,  # Enough for many entities with properties
                }
            )
            
            elapsed = time.time() - start_time
            logger.info(f"LLM responded in {elapsed:.1f} seconds")
            
            response_text = response['response'].strip()
            logger.info(f"LLM response (first 500 chars): {response_text[:500]}")
            
            # Strip common preamble text before parsing
            if response_text.startswith(("Here is", "Here are", "The JSON", "Below is")):
                bracket_idx = response_text.find('[')
                if bracket_idx > 0:
                    response_text = response_text[bracket_idx:]
                    logger.debug(f"Stripped preamble from entity response")
            
            # Parse JSON response
            entities = self._parse_llm_response(response_text)
            logger.info(f"Parsed {len(entities)} entities from LLM response")
            
            # Validate and clean entities
            entities = self._validate_entities(entities)
            logger.info(f"After validation: {len(entities)} entities")
            
            return entities
        
        except Exception as e:
            logger.error(f"Error in LLM extraction: {e}", exc_info=True)
            # Fallback to rule-based extraction
            logger.info("Falling back to rule-based extraction")
            return self._fallback_extraction(text)
    
    def _parse_llm_response(self, response_text: str) -> List[Dict[str, Any]]:
        """Parse LLM JSON response with robust error handling"""
        # Strip common preambles and markdown code blocks
        cleaned = response_text.strip()
        
        # Remove markdown code blocks
        if cleaned.startswith('```'):
            lines = cleaned.split('\n')
            # Remove first line (```json or similar)
            if lines[0].startswith('```'):
                lines = lines[1:]
            # Remove last line if it's ```
            if lines and lines[-1].strip() == '```':
                lines = lines[:-1]
            cleaned = '\n'.join(lines).strip()
        
        # Try to find the actual JSON content
        # Look for array start
        array_start = cleaned.find('[')
        if array_start > 0:
            # There's text before the array, remove it
            preamble = cleaned[:array_start].strip()
            if preamble:
                logger.debug(f"Removed preamble: {preamble[:100]}")
            cleaned = cleaned[array_start:]
        
        try:
            # Try direct JSON parse
            parsed = json.loads(cleaned)
            
            # Prefer direct array (what we asked for)
            if isinstance(parsed, list):
                logger.debug("LLM returned direct array format (expected)")
                return parsed
            
            # Handle wrapper formats (LLM ignored instructions)
            elif isinstance(parsed, dict):
                logger.warning(f"LLM returned wrapped format instead of array. Keys: {list(parsed.keys())}")
                
                # Try common wrapper keys
                for key in ['entities', 'json', 'user_output', 'response', 'result', 'data']:
                    if key in parsed:
                        inner_data = parsed[key]
                        if isinstance(inner_data, str):
                            try:
                                return json.loads(inner_data)
                            except:
                                pass
                        elif isinstance(inner_data, list):
                            return inner_data
                
                logger.warning(f"Could not extract array from wrapper: {parsed.keys()}")
                return []
            else:
                logger.warning(f"Unexpected JSON type: {type(parsed)}")
                return []
        
        except json.JSONDecodeError as e:
            logger.warning(f"JSON parse error: {e}. Attempting advanced extraction...")
            
            # Strategy 1: Find balanced brackets
            try:
                array_start = response_text.find('[')
                if array_start >= 0:
                    # Find matching closing bracket
                    bracket_count = 0
                    for i in range(array_start, len(response_text)):
                        if response_text[i] == '[':
                            bracket_count += 1
                        elif response_text[i] == ']':
                            bracket_count -= 1
                            if bracket_count == 0:
                                # Found matching bracket
                                json_str = response_text[array_start:i+1]
                                result = json.loads(json_str)
                                logger.info("Successfully extracted array using bracket matching")
                                return result
            except Exception as bracket_error:
                logger.debug(f"Bracket matching failed: {bracket_error}")
            
            # Strategy 2: Try to extract just until first major error
            try:
                # Look for incomplete JSON and try to fix common issues
                array_start = response_text.find('[')
                if array_start >= 0:
                    # Get text from [ onwards
                    json_candidate = response_text[array_start:]
                    
                    # Try to find the last valid closing bracket
                    for end_pos in range(len(json_candidate)-1, 0, -1):
                        if json_candidate[end_pos] == ']':
                            try:
                                test_json = json_candidate[:end_pos+1]
                                result = json.loads(test_json)
                                logger.info("Successfully recovered partial JSON array")
                                return result
                            except:
                                continue
            except Exception as partial_error:
                logger.debug(f"Partial JSON recovery failed: {partial_error}")
            
            logger.error("All JSON extraction strategies failed")
            return []
    
    def _validate_entities(self, entities: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Validate and clean extracted entities"""
        validated = []
        
        for entity in entities:
            # Check required fields
            if not entity.get('name') or not entity.get('type'):
                continue
            
            # Normalize type
            entity_type = entity['type'].upper()
            if entity_type not in ['PERSON', 'ORGANIZATION', 'EVENT', 'LOCATION']:
                logger.debug(f"Unknown entity type: {entity_type}")
                continue
            
            # Validate confidence
            confidence = entity.get('confidence', 0.5)
            if not isinstance(confidence, (int, float)):
                confidence = 0.5
            confidence = max(0.0, min(1.0, float(confidence)))
            
            # Clean name
            name = str(entity['name']).strip()
            if len(name) < 2 or len(name) > 200:
                continue
            
            # Ensure properties is a dict
            properties = entity.get('properties', {})
            if not isinstance(properties, dict):
                properties = {}
            
            validated.append({
                'name': name,
                'type': entity_type,
                'confidence': confidence,
                'properties': properties
            })
        
        return validated
    
    def _fallback_extraction(self, text: str) -> List[Dict[str, Any]]:
        """Rule-based entity extraction as fallback"""
        entities = []
        
        # Extract email addresses as entities
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        emails = re.findall(email_pattern, text)
        for email in set(emails):
            # Extract name from email if possible
            name_part = email.split('@')[0]
            name = name_part.replace('.', ' ').replace('_', ' ').title()
            entities.append({
                'name': name,
                'type': 'PERSON',
                'confidence': 0.4,
                'properties': {'email': email}
            })
        
        # Extract capitalized names (simple heuristic)
        name_pattern = r'\b([A-Z][a-z]+ [A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\b'
        names = re.findall(name_pattern, text)
        for name in set(names):
            if name not in [e['name'] for e in entities]:
                entities.append({
                    'name': name,
                    'type': 'PERSON',
                    'confidence': 0.3,
                    'properties': {}
                })
        
        # Extract potential organizations (words with Corp, Inc, LLC, etc.)
        org_pattern = r'\b([A-Z][A-Za-z\s&]+(?:Corp|Corporation|Inc|LLC|Ltd|Company|Co\.|Group|Agency|Department))\b'
        orgs = re.findall(org_pattern, text)
        for org in set(orgs):
            entities.append({
                'name': org.strip(),
                'type': 'ORGANIZATION',
                'confidence': 0.5,
                'properties': {}
            })
        
        logger.info(f"Fallback extraction found {len(entities)} entities")
        return entities
    
    def extract_from_email_metadata(self, metadata: Dict[str, Any], source_document: str) -> List[Entity]:
        """Extract entities specifically from email metadata"""
        entities = []
        
        # Extract sender as Person entity
        if metadata.get('from'):
            from_info = metadata['from']
            if isinstance(from_info, dict):
                name = from_info.get('name', '')
                email = from_info.get('email', '')
                
                if name:
                    entities.append(Entity(
                        name=name,
                        entity_type=EntityType.PERSON,
                        confidence=0.95,
                        properties={'email': email, 'role': 'sender'},
                        source_documents=[source_document]
                    ))
                elif email:
                    # Use email address to create name
                    name = email.split('@')[0].replace('.', ' ').title()
                    entities.append(Entity(
                        name=name,
                        entity_type=EntityType.PERSON,
                        confidence=0.7,
                        properties={'email': email, 'role': 'sender'},
                        source_documents=[source_document]
                    ))
        
        # Extract recipients as Person entities
        for recipient_list in ['to', 'cc', 'bcc']:
            if metadata.get(recipient_list):
                recipients = metadata[recipient_list]
                if isinstance(recipients, list):
                    for recipient in recipients:
                        if isinstance(recipient, dict):
                            name = recipient.get('name', '')
                            email = recipient.get('email', '')
                            
                            if name:
                                entities.append(Entity(
                                    name=name,
                                    entity_type=EntityType.PERSON,
                                    confidence=0.95,
                                    properties={'email': email, 'role': 'recipient'},
                                    source_documents=[source_document]
                                ))
        
        return entities
    
    def merge_duplicate_entities(self, entities: List[Entity]) -> List[Entity]:
        """Merge duplicate entities within a single document"""
        merged = {}
        
        for entity in entities:
            key = (entity.entity_type, entity.name.lower())
            
            if key in merged:
                # Merge: keep higher confidence, combine properties
                existing = merged[key]
                if entity.confidence > existing.confidence:
                    existing.confidence = entity.confidence
                
                # Merge properties
                existing.properties.update(entity.properties)
            else:
                merged[key] = entity
        
        return list(merged.values())

