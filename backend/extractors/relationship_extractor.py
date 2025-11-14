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
        
        # Truncate very long texts
        max_length = 6000
        if len(text) > max_length:
            text = text[:max_length] + "\n[... text truncated ...]"
        
        # Build entity list for prompt - limit to 30 entities
        entity_names = [e.name for e in entities[:30]]
        
        # Improved prompt with clearer instructions
        prompt = f"""Extract relationships ONLY if explicitly stated in the text. Do not infer or assume.

Output format (JSON array):
[
{{"source":"PersonA","target":"CompanyB","type":"WORKS_FOR","confidence":0.9,"evidence":"direct quote"}}
]

Entities found: {", ".join(entity_names)}

Document text:
{text[:5000]}

Relationship types (use ONLY these):
- WORKS_FOR: employment, leadership (CEO of, works at)
- ATTENDED: participation in events
- LOCATED_AT: physical presence/location (person in city, office in building)
- MENTIONED_IN: one entity mentions another

Rules:
1. ONLY extract relationships EXPLICITLY stated in the text
2. Source and target MUST be from the entities list above
3. Use lower confidence (0.5-0.7) if the relationship is implied or uncertain
4. Include a short quote as evidence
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
                    'temperature': 0.2,  # Lower temp for more factual extraction
                    'top_p': 0.9,
                    'num_predict': 768,  # Enough for several relationships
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
                    
                    relationship = Relationship(
                        source=rel_data['source'],
                        target=rel_data['target'],
                        relationship_type=RelationshipType[rel_type_str],
                        confidence=float(rel_data.get('confidence', 0.5)),
                        evidence=rel_data.get('evidence', ''),
                        properties=rel_data.get('properties', {})
                    )
                    relationships.append(relationship)
                    logger.debug(f"Created relationship: {relationship.source} --{relationship.relationship_type.name}--> {relationship.target}")
                
                except Exception as e:
                    logger.warning(f"Could not create relationship from {rel_data}: {e}")
            
            logger.info(f"Successfully created {len(relationships)} relationship objects")
            return relationships
        
        except Exception as e:
            logger.error(f"Error in LLM relationship extraction: {e}")
            return []
    
    def _parse_llm_response(self, response_text: str) -> List[Dict[str, Any]]:
        """Parse LLM JSON response"""
        try:
            # Try direct JSON parse
            parsed = json.loads(response_text)
            
            # Prefer direct array (what we asked for)
            if isinstance(parsed, list):
                logger.debug("LLM returned direct array format (expected)")
                return parsed
            
            # Handle wrapper formats (LLM ignored instructions)
            elif isinstance(parsed, dict):
                logger.warning(f"LLM returned wrapped format instead of array. Keys: {list(parsed.keys())}")
                
                # Try common wrapper keys
                for key in ['relationships', 'json', 'user_output', 'response', 'result']:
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
            logger.warning(f"JSON parse error: {e}. Attempting regex extraction...")
            
            # Last resort: extract JSON array using regex
            json_match = re.search(r'\[.*\]', response_text, re.DOTALL)
            if json_match:
                try:
                    result = json.loads(json_match.group(0))
                    logger.info("Successfully extracted array using regex")
                    return result
                except:
                    logger.error("Regex extraction failed")
            
            return []
    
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

