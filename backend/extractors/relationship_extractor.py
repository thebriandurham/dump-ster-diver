import json
import re
from typing import List, Dict, Any
import logging
import ollama
from models import Relationship, RelationshipType, Entity

logger = logging.getLogger(__name__)


class RelationshipExtractor:
    """Extracts relationships between entities using Ollama LLM"""
    
    def __init__(self, ollama_host: str, text_model: str):
        """Initialize relationship extractor"""
        self.ollama_host = ollama_host
        self.text_model = text_model
        self.client = ollama.Client(host=ollama_host, timeout=120.0)  # 2 minute timeout
    
    def extract_relationships(self, text: str, entities: List[Entity], 
                             metadata: Dict[str, Any] = None,
                             source_document: str = "") -> List[Relationship]:
        """Extract relationships between entities"""
        if not entities or len(entities) < 2:
            logger.info("Not enough entities to extract relationships")
            return []
        
        try:
            # Extract from email metadata first (high confidence)
            relationships = []
            if metadata and metadata.get('type') == 'email':
                relationships.extend(self._extract_email_relationships(entities, metadata))
            
            # Extract from content using LLM
            if text and len(text.strip()) > 20:
                content_relationships = self._extract_with_llm(text, entities)
                relationships.extend(content_relationships)
            
            # Remove duplicates
            relationships = self._deduplicate_relationships(relationships)
            
            # Set source document on all relationships
            for rel in relationships:
                rel.source_document = source_document
            
            logger.info(f"Extracted {len(relationships)} relationships")
            return relationships
        
        except Exception as e:
            logger.error(f"Error extracting relationships: {e}")
            return []
    
    def _extract_email_relationships(self, entities: List[Entity], 
                                    metadata: Dict[str, Any]) -> List[Relationship]:
        """Extract relationships from email metadata"""
        relationships = []
        
        # Find sender entity
        sender_entity = None
        if metadata.get('from'):
            from_info = metadata['from']
            sender_name = from_info.get('name', '') if isinstance(from_info, dict) else ''
            
            for entity in entities:
                if entity.name == sender_name or \
                   (entity.properties.get('email') == from_info.get('email')):
                    sender_entity = entity
                    break
        
        # Create SENT_TO relationships
        if sender_entity:
            for recipient_type in ['to', 'cc', 'bcc']:
                if metadata.get(recipient_type):
                    recipients = metadata[recipient_type]
                    if isinstance(recipients, list):
                        for recipient in recipients:
                            recipient_name = recipient.get('name', '') if isinstance(recipient, dict) else ''
                            recipient_email = recipient.get('email', '') if isinstance(recipient, dict) else ''
                            
                            # Find recipient entity
                            for entity in entities:
                                if entity.name == recipient_name or \
                                   (entity.properties.get('email') == recipient_email):
                                    
                                    # Determine relationship type
                                    if recipient_type == 'to':
                                        rel_type = RelationshipType.SENT_TO
                                    elif recipient_type == 'cc':
                                        rel_type = RelationshipType.CC
                                    else:  # bcc
                                        rel_type = RelationshipType.BCC
                                    
                                    relationships.append(Relationship(
                                        source=sender_entity.name,
                                        target=entity.name,
                                        relationship_type=rel_type,
                                        confidence=0.98,
                                        evidence="Email metadata",
                                        properties={'date': metadata.get('date', '')}
                                    ))
                                    break
        
        return relationships
    
    def _extract_with_llm(self, text: str, entities: List[Entity]) -> List[Relationship]:
        """Use LLM to extract relationships from text"""
        
        # Truncate very long texts - store what the LLM actually sees
        max_length = 8000  # Use consistent limit
        truncated_for_llm = text
        was_truncated = False
        
        if len(text) > max_length:
            truncated_for_llm = text[:max_length]
            was_truncated = True
            logger.info(f"Truncating text from {len(text)} to {max_length} characters for LLM")
        
        # Build entity list for prompt - limit to 50 entities
        entity_names = [e.name for e in entities[:50]]
        
        # Improved prompt with clearer instructions
        prompt = f"""Extract relationships ONLY if explicitly stated in the text. Do not infer or assume.

Output format (JSON array):
[
{{"source":"PersonA","target":"CompanyB","type":"WORKS_FOR","confidence":0.9,"evidence":"exact quote from text"}}
]

Entities found: {", ".join(entity_names)}

Document text:
{truncated_for_llm}

Relationship types (use ONLY these):
PROFESSIONAL: WORKS_FOR, BOARD_MEMBER_OF, FOUNDER_OF, PARTNER_IN
PERSONAL: KNOWS, RELATED_TO, ASSOCIATED_WITH
FINANCIAL: OWNS, PAID, RECEIVED_PAYMENT_FROM, INVESTED_IN
LOCATION/EVENT: ATTENDED, LOCATED_AT, TRAVELED_TO, MET_WITH
OTHER: MENTIONED_IN

CRITICAL RULES:
1. ONLY extract relationships EXPLICITLY stated in the text
2. Source and target MUST be from the entities list above
3. Use lower confidence (0.5-0.7) if the relationship is implied or uncertain
4. Evidence MUST be a SINGLE EXACT QUOTE copied word-for-word from the document text above
   - DO NOT paraphrase or summarize
   - DO NOT combine multiple quotes
   - COPY the exact words, punctuation, and spacing from the text
   - Pick ONE sentence or phrase that best shows the relationship
   - Keep quotes under 200 characters when possible
5. If no clear relationships: []

Output ONLY the JSON array starting with [. No explanations."""

        try:
            logger.info(f"Calling LLM for relationship extraction with {len(entities)} entities...")
            logger.debug(f"Prompt length: {len(prompt)} chars")
            
            import time
            start_time = time.time()
            
            response = self.client.generate(
                model=self.text_model,
                prompt=prompt,
                options={
                    'temperature': 0.1,  # Very low for predictable JSON output
                    'top_p': 0.9,
                    'num_predict': 2048,  # Enough for many relationships with evidence
                }
            )
            
            elapsed = time.time() - start_time
            logger.info(f"LLM responded in {elapsed:.1f} seconds")
            
            response_text = response['response'].strip()
            
            if not response_text:
                logger.error("LLM returned EMPTY response for relationships!")
                logger.debug(f"Full response object: {response}")
                return []
            
            logger.info(f"LLM response ({len(response_text)} chars, first 500): {response_text[:500]}")
            
            # Strip common preamble text before parsing
            # LLMs often add "Here is..." or similar
            if response_text.startswith(("Here is", "Here are", "The JSON", "Below is")):
                # Find the first [ which starts the JSON array
                bracket_idx = response_text.find('[')
                if bracket_idx > 0:
                    response_text = response_text[bracket_idx:]
                    logger.debug(f"Stripped preamble, new length: {len(response_text)}")
            
            # Parse JSON response
            relationships_data = self._parse_llm_response(response_text)
            logger.info(f"Parsed {len(relationships_data)} relationships from LLM response")
            
            # Convert to Relationship objects
            relationships = []
            entity_names = {e.name for e in entities}
            
            logger.info(f"Attempting to create relationships from {len(relationships_data)} parsed items")
            
            for rel_data in relationships_data:
                try:
                    # Validate that entities exist
                    if rel_data['source'] not in entity_names or rel_data['target'] not in entity_names:
                        logger.warning(f"Skipping relationship - entity not found. Source: {rel_data.get('source')}, Target: {rel_data.get('target')}")
                        continue
                    
                    # Validate relationship type
                    rel_type_str = rel_data['type'].upper()
                    if rel_type_str not in [rt.name for rt in RelationshipType]:
                        logger.warning(f"Skipping relationship - unknown type '{rel_type_str}'. Valid types: {[rt.name for rt in RelationshipType]}")
                        continue
                    
                    evidence_text = rel_data.get('evidence', '')
                    
                    # Check if evidence quote actually exists in the document (not paraphrased)
                    if evidence_text and len(evidence_text.strip()) >= 10:
                        # Strip leading/trailing quotes that LLM might have added
                        evidence_stripped = evidence_text.strip()
                        evidence_stripped = evidence_stripped.strip('"\'')
                        
                        evidence_clean = evidence_stripped.lower()
                        # Normalize: remove ALL quotes (not just leading/trailing) and whitespace
                        evidence_normalized = ' '.join(evidence_clean.split())
                        evidence_normalized = evidence_normalized.replace('"', '').replace("'", '').replace('◆', '')
                        
                        text_clean = truncated_for_llm.lower()
                        text_normalized = ' '.join(text_clean.split())
                        text_normalized = text_normalized.replace('"', '').replace("'", '').replace('◆', '')
                        
                        if evidence_normalized not in text_normalized:
                            logger.warning(f"Evidence quote NOT FOUND in document - LLM may have paraphrased: '{evidence_text[:80]}...'")
                        else:
                            logger.debug(f"Evidence quote verified in document: '{evidence_stripped[:60]}...'")
                    
                    # Validate that the evidence actually contains or is near the entities being linked
                    # We pass the truncated text to search in what the LLM actually saw
                    is_valid, confidence_penalty = self._validate_evidence_contains_entities(
                        evidence_text, 
                        rel_data['source'], 
                        rel_data['target'],
                        truncated_for_llm
                    )
                    
                    if not is_valid:
                        logger.warning(f"Evidence validation failed for {rel_data['source']} -> {rel_data['target']})")
                    
                    # Apply confidence penalty
                    original_confidence = float(rel_data.get('confidence', 0.5))
                    adjusted_confidence = max(0.1, original_confidence - confidence_penalty)
                    
                    if confidence_penalty > 0:
                        logger.debug(f"Applied confidence penalty: {original_confidence:.2f} -> {adjusted_confidence:.2f} (penalty: {confidence_penalty:.2f})")
                    
                    # Line numbers are no longer used - frontend searches for quotes directly
                    relationship = Relationship(
                        source=rel_data['source'],
                        target=rel_data['target'],
                        relationship_type=RelationshipType[rel_type_str],
                        confidence=adjusted_confidence,
                        evidence=evidence_text,
                        properties=rel_data.get('properties', {}),
                        evidence_line_start=0,
                        evidence_line_end=0
                    )
                    relationships.append(relationship)
                    logger.debug(f"Created relationship: {relationship.source} --{relationship.relationship_type.name}--> {relationship.target} (confidence: {adjusted_confidence:.2f})")
                
                except Exception as e:
                    logger.warning(f"Could not create relationship from {rel_data}: {e}")
            
            logger.info(f"Successfully created {len(relationships)} relationship objects")
            return relationships
        
        except Exception as e:
            logger.error(f"Error in LLM relationship extraction: {e}")
            return []
    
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
                for key in ['relationships', 'json', 'user_output', 'response', 'result', 'data']:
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
    
    def _validate_evidence_contains_entities(self, evidence: str, source_name: str, target_name: str, 
                                            full_text: str) -> tuple[bool, float]:
        """Validate that evidence actually contains or is near the entities being linked
        
        Returns:
            Tuple of (is_valid, confidence_penalty) where confidence_penalty is 0.0-0.3
        """
        if not evidence or not evidence.strip():
            logger.debug("Evidence is empty, validation failed")
            return (False, 0.3)
        
        evidence_lower = evidence.lower()
        source_lower = source_name.lower()
        target_lower = target_name.lower()
        
        # Check if both entity names appear in the evidence
        source_in_evidence = source_lower in evidence_lower
        target_in_evidence = target_lower in evidence_lower
        
        if source_in_evidence and target_in_evidence:
            logger.debug(f"Both entities found in evidence - validation passed")
            return (True, 0.0)
        
        # Check for partial name matches (e.g., "John" for "John Smith")
        source_parts = source_lower.split()
        target_parts = target_lower.split()
        
        source_partial_match = any(part in evidence_lower for part in source_parts if len(part) > 3)
        target_partial_match = any(part in evidence_lower for part in target_parts if len(part) > 3)
        
        if source_partial_match and target_partial_match:
            logger.debug(f"Partial name matches found - validation passed with penalty")
            return (True, 0.15)
        
        # If one entity is in evidence, that's still acceptable
        if source_in_evidence or target_in_evidence:
            logger.debug(f"One entity found in evidence - validation passed with penalty")
            return (True, 0.15)
        
        # Validation failed - entities not found in evidence
        logger.warning(f"Evidence validation failed: '{source_name}' and/or '{target_name}' not found in evidence: '{evidence[:100]}...'")
        return (False, 0.3)
    
    def _deduplicate_relationships(self, relationships: List[Relationship]) -> List[Relationship]:
        """Remove duplicate relationships, keeping higher confidence ones"""
        seen = {}
        
        for rel in relationships:
            key = (rel.source, rel.target, rel.relationship_type)
            
            if key in seen:
                # Keep higher confidence
                if rel.confidence > seen[key].confidence:
                    seen[key] = rel
            else:
                seen[key] = rel
        
        return list(seen.values())
    
    def extract_cooccurrence_relationships(self, entities: List[Entity], 
                                          window_size: int = 100) -> List[Relationship]:
        """Extract relationships based on entity co-occurrence in text windows"""
        # This would require the original text with entity positions
        # For now, this is a placeholder for future enhancement
        relationships = []
        
        # Could implement sliding window analysis to find entities that
        # frequently appear near each other in the text
        
        return relationships
    
    def infer_organizational_relationships(self, entities: List[Entity]) -> List[Relationship]:
        """Infer organizational relationships from entity properties"""
        relationships = []
        
        # Find people and organizations
        people = [e for e in entities if e.entity_type.value == 'Person']
        orgs = [e for e in entities if e.entity_type.value == 'Organization']
        
        # Check if person's properties mention an organization
        for person in people:
            person_org = person.properties.get('organization', '')
            if person_org:
                for org in orgs:
                    # Fuzzy match organization name
                    if org.name.lower() in person_org.lower() or \
                       person_org.lower() in org.name.lower():
                        relationships.append(Relationship(
                            source=person.name,
                            target=org.name,
                            relationship_type=RelationshipType.WORKS_FOR,
                            confidence=0.7,
                            evidence=f"Inferred from properties: {person_org}",
                            properties={}
                        ))
        
        return relationships

