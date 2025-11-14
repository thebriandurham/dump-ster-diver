import Levenshtein
import re
from typing import List, Dict, Tuple, Optional, Set
import logging
import ollama
from models import Entity, EntityType

logger = logging.getLogger(__name__)


class EntityMatcher:
    """Fuzzy matching and deduplication of entities"""
    
    def __init__(self, ollama_host: str, text_model: str):
        """Initialize entity matcher"""
        self.ollama_host = ollama_host
        self.text_model = text_model
        self.client = ollama.Client(host=ollama_host, timeout=60.0)  # 1 minute timeout
        
        # Matching thresholds
        self.exact_match_threshold = 0.95
        self.fuzzy_match_threshold = 0.85
        self.context_match_threshold = 0.75
    
    def find_duplicates(self, entities: List[Entity]) -> List[List[Entity]]:
        """Find groups of duplicate entities"""
        duplicate_groups = []
        processed = set()
        
        for i, entity1 in enumerate(entities):
            if i in processed:
                continue
            
            group = [entity1]
            processed.add(i)
            
            for j, entity2 in enumerate(entities[i+1:], start=i+1):
                if j in processed:
                    continue
                
                if self.are_duplicates(entity1, entity2):
                    group.append(entity2)
                    processed.add(j)
            
            if len(group) > 1:
                duplicate_groups.append(group)
        
        logger.info(f"Found {len(duplicate_groups)} duplicate groups")
        return duplicate_groups
    
    def are_duplicates(self, entity1: Entity, entity2: Entity) -> bool:
        """Check if two entities are duplicates"""
        # Must be same type
        if entity1.entity_type != entity2.entity_type:
            return False
        
        # Check name similarity
        similarity = self._calculate_name_similarity(entity1.name, entity2.name)
        
        if similarity >= self.exact_match_threshold:
            return True
        
        if similarity >= self.fuzzy_match_threshold:
            # Check context for additional confidence
            context_match = self._check_context_match(entity1, entity2)
            if context_match:
                return True
        
        # Check for aliases or abbreviations
        if self._are_aliases(entity1.name, entity2.name):
            return True
        
        return False
    
    def _calculate_name_similarity(self, name1: str, name2: str) -> float:
        """Calculate similarity between two names"""
        # Normalize names
        norm1 = self._normalize_name(name1)
        norm2 = self._normalize_name(name2)
        
        # Exact match after normalization
        if norm1 == norm2:
            return 1.0
        
        # Levenshtein distance
        distance = Levenshtein.distance(norm1, norm2)
        max_len = max(len(norm1), len(norm2))
        similarity = 1.0 - (distance / max_len)
        
        return similarity
    
    def _normalize_name(self, name: str) -> str:
        """Normalize name for comparison"""
        # Convert to lowercase
        name = name.lower()
        
        # Remove common suffixes and prefixes
        name = re.sub(r'\b(mr|mrs|ms|dr|prof|jr|sr|inc|llc|corp|ltd)\b', '', name)
        
        # Remove punctuation
        name = re.sub(r'[.,;:\-_]', ' ', name)
        
        # Normalize whitespace
        name = ' '.join(name.split())
        
        return name.strip()
    
    def _check_context_match(self, entity1: Entity, entity2: Entity) -> bool:
        """Check if entities have matching context/properties"""
        # Check if they share source documents
        common_docs = set(entity1.source_documents) & set(entity2.source_documents)
        if common_docs:
            return True
        
        # Check property overlap
        props1 = entity1.properties
        props2 = entity2.properties
        
        # Email match is strong indicator
        if props1.get('email') and props2.get('email'):
            if props1['email'].lower() == props2['email'].lower():
                return True
        
        # Organization match for persons
        if entity1.entity_type == EntityType.PERSON:
            org1 = props1.get('organization', '').lower()
            org2 = props2.get('organization', '').lower()
            if org1 and org2 and org1 == org2:
                return True
        
        return False
    
    def _are_aliases(self, name1: str, name2: str) -> bool:
        """Check if names are aliases or abbreviations of each other"""
        # Check if one is initials of the other
        if self._is_initials(name1, name2) or self._is_initials(name2, name1):
            logger.debug(f"    Initials match: '{name1}' <-> '{name2}'")
            return True
        
        # Check for first name + abbreviated last name
        # e.g., "Jeffrey E." matches "Jeffrey Epstein"
        if self._is_first_plus_initial(name1, name2):
            logger.debug(f"    First+initial match (1->2): '{name1}' <-> '{name2}'")
            return True
        if self._is_first_plus_initial(name2, name1):
            logger.debug(f"    First+initial match (2->1): '{name1}' <-> '{name2}'")
            return True
        
        # Check if one is contained in the other (e.g., "John Smith" vs "Smith")
        norm1 = self._normalize_name(name1)
        norm2 = self._normalize_name(name2)
        
        if norm1 in norm2 or norm2 in norm1:
            # But require at least some minimum length
            if min(len(norm1), len(norm2)) >= 4:
                logger.debug(f"    Substring match: '{name1}' <-> '{name2}'")
                return True
        
        return False
    
    def _is_initials(self, name1: str, name2: str) -> bool:
        """Check if name1 is initials of name2"""
        # Extract initials from name2
        parts = self._normalize_name(name2).split()
        if len(parts) < 2:
            return False
        
        initials = ''.join([part[0] for part in parts if part])
        
        # Check if name1 matches initials
        norm1 = self._normalize_name(name1).replace(' ', '').replace('.', '')
        
        return norm1 == initials
    
    def _is_first_plus_initial(self, name1: str, name2: str) -> bool:
        """Check if name1 is first name + last name initial (e.g., 'Jeffrey E.' vs 'Jeffrey Epstein')"""
        parts1 = self._normalize_name(name1).split()
        parts2 = self._normalize_name(name2).split()
        
        logger.debug(f"      _is_first_plus_initial: '{name1}' vs '{name2}'")
        logger.debug(f"        Normalized parts: {parts1} vs {parts2}")
        
        # Need at least first and last name
        if len(parts1) < 2 or len(parts2) < 2:
            logger.debug(f"        Not enough parts")
            return False
        
        # Check if first names match
        if parts1[0] != parts2[0]:
            logger.debug(f"        First names don't match: '{parts1[0]}' != '{parts2[0]}'")
            return False
        
        # Check if last part of name1 is initial of last part of name2
        # Handle cases like "e" matching "epstein"
        last1 = parts1[-1].replace('.', '')
        last2 = parts2[-1]
        
        logger.debug(f"        Last parts: '{last1}' vs '{last2}'")
        
        # Check if it's just a single letter (initial)
        if len(last1) == 1 and last2.startswith(last1):
            logger.debug(f"        Match! '{last1}' is initial of '{last2}'")
            return True
        
        # Also check the reverse - if last2 is initial of last1
        if len(last2) == 1 and last1.startswith(last2):
            logger.debug(f"        Match! '{last2}' is initial of '{last1}'")
            return True
        
        logger.debug(f"        No match")
        return False
    
    def merge_entities(self, entities: List[Entity]) -> Entity:
        """Merge multiple entities into one canonical entity"""
        if not entities:
            raise ValueError("Cannot merge empty entity list")
        
        if len(entities) == 1:
            return entities[0]
        
        # Choose the entity with highest confidence as base
        canonical = max(entities, key=lambda e: e.confidence)
        
        # Merge source documents
        all_sources = set()
        for entity in entities:
            all_sources.update(entity.source_documents)
        canonical.source_documents = list(all_sources)
        
        # Merge properties
        merged_properties = {}
        for entity in entities:
            merged_properties.update(entity.properties)
        canonical.properties = merged_properties
        
        # Use the longest/most complete name
        names = [e.name for e in entities]
        canonical.name = max(names, key=len)
        
        # Keep highest confidence
        canonical.confidence = max(e.confidence for e in entities)
        
        # Merge notes
        notes = [e.notes for e in entities if e.notes]
        if notes:
            canonical.notes = " | ".join(notes)
        
        logger.info(f"Merged {len(entities)} entities into: {canonical.name}")
        return canonical
    
    def find_similar_entities_in_db(self, entity: Entity, 
                                   existing_entities: List[Dict]) -> Optional[Dict]:
        """Find if this entity matches any existing entity in database"""
        logger.debug(f"Checking '{entity.name}' against {len(existing_entities)} existing entities")
        
        for existing in existing_entities:
            # Skip if different type
            if existing.get('entity_type') != entity.entity_type.value:
                continue
            
            # Calculate similarity
            similarity = self._calculate_name_similarity(entity.name, existing['name'])
            logger.debug(f"  Comparing '{entity.name}' vs '{existing['name']}': similarity={similarity:.2f}")
            
            if similarity >= self.exact_match_threshold:
                logger.info(f"✓ Exact match: '{entity.name}' -> '{existing['name']}'")
                return existing
            
            # Check for aliases/abbreviations (e.g., "Jeffrey E." matches "Jeffrey Epstein")
            is_alias = self._are_aliases(entity.name, existing['name'])
            if is_alias:
                logger.info(f"✓ Alias match: '{entity.name}' -> '{existing['name']}'")
                return existing
            else:
                logger.debug(f"  Not aliases: '{entity.name}' vs '{existing['name']}'")
            
            if similarity >= self.fuzzy_match_threshold:
                # Additional context check
                if self._check_db_context_match(entity, existing):
                    logger.info(f"✓ Fuzzy match: '{entity.name}' -> '{existing['name']}'")
                    return existing
        
        logger.debug(f"No match found for '{entity.name}'")
        return None
    
    def _check_db_context_match(self, entity: Entity, db_entity: Dict) -> bool:
        """Check context match between new entity and DB entity"""
        # Check email match
        if entity.properties.get('email') and db_entity.get('properties', {}).get('email'):
            if entity.properties['email'].lower() == db_entity['properties']['email'].lower():
                return True
        
        # Check organization match for persons
        if entity.entity_type == EntityType.PERSON:
            org1 = entity.properties.get('organization', '').lower()
            org2 = db_entity.get('properties', {}).get('organization', '').lower()
            if org1 and org2 and org1 == org2:
                return True
        
        return False
    
    def disambiguate_with_llm(self, entity1: Entity, entity2: Entity) -> bool:
        """Use LLM to disambiguate ambiguous entity matches"""
        try:
            prompt = f"""Are these two entities referring to the same real-world entity? Answer with only "yes" or "no".

Entity 1:
- Name: {entity1.name}
- Type: {entity1.entity_type.value}
- Properties: {entity1.properties}

Entity 2:
- Name: {entity2.name}
- Type: {entity2.entity_type.value}
- Properties: {entity2.properties}

Answer (yes/no):"""
            
            response = self.client.generate(
                model=self.text_model,
                prompt=prompt,
                options={'temperature': 0.1}
            )
            
            answer = response['response'].strip().lower()
            
            if 'yes' in answer:
                logger.info(f"LLM confirmed match: {entity1.name} == {entity2.name}")
                return True
            else:
                logger.info(f"LLM rejected match: {entity1.name} != {entity2.name}")
                return False
        
        except Exception as e:
            logger.error(f"Error in LLM disambiguation: {e}")
            # Fall back to conservative approach (no match)
            return False
    
    def suggest_merges(self, entities: List[Entity], 
                      confidence_threshold: float = 0.85) -> List[Tuple[Entity, Entity, float]]:
        """Suggest potential entity merges with confidence scores"""
        suggestions = []
        
        for i, entity1 in enumerate(entities):
            for entity2 in entities[i+1:]:
                if entity1.entity_type != entity2.entity_type:
                    continue
                
                similarity = self._calculate_name_similarity(entity1.name, entity2.name)
                
                if similarity >= confidence_threshold:
                    context_match = self._check_context_match(entity1, entity2)
                    confidence = similarity * (1.1 if context_match else 1.0)
                    confidence = min(1.0, confidence)
                    
                    suggestions.append((entity1, entity2, confidence))
        
        # Sort by confidence
        suggestions.sort(key=lambda x: x[2], reverse=True)
        
        return suggestions

