from neo4j import GraphDatabase
from typing import List, Dict, Any, Optional
import logging
import json
from datetime import datetime

from models import Entity, Relationship, Document, EntityType, RelationshipType

logger = logging.getLogger(__name__)


class Neo4jClient:
    """Neo4j database client for knowledge graph operations"""
    
    def __init__(self, uri: str, user: str, password: str):
        """Initialize Neo4j connection"""
        self.driver = GraphDatabase.driver(uri, auth=(user, password))
        self._verify_connection()
        self._create_schema()
    
    def _verify_connection(self):
        """Verify database connection"""
        try:
            self.driver.verify_connectivity()
            logger.info("Successfully connected to Neo4j")
        except Exception as e:
            logger.error(f"Failed to connect to Neo4j: {e}")
            raise
    
    def _create_schema(self):
        """Create database schema with indexes and constraints"""
        with self.driver.session() as session:
            # Create constraints for uniqueness
            constraints = [
                "CREATE CONSTRAINT IF NOT EXISTS FOR (p:Person) REQUIRE p.name IS UNIQUE",
                "CREATE CONSTRAINT IF NOT EXISTS FOR (o:Organization) REQUIRE o.name IS UNIQUE",
                "CREATE CONSTRAINT IF NOT EXISTS FOR (e:Event) REQUIRE e.name IS UNIQUE",
                "CREATE CONSTRAINT IF NOT EXISTS FOR (l:Location) REQUIRE l.name IS UNIQUE",
                "CREATE CONSTRAINT IF NOT EXISTS FOR (d:Document) REQUIRE d.file_path IS UNIQUE",
                "CREATE CONSTRAINT IF NOT EXISTS FOR (e:Email) REQUIRE e.message_id IS UNIQUE",
                "CREATE CONSTRAINT IF NOT EXISTS FOR (t:Tag) REQUIRE t.name IS UNIQUE",
            ]
            
            # Create indexes for performance
            indexes = [
                "CREATE INDEX IF NOT EXISTS FOR (p:Person) ON (p.name)",
                "CREATE INDEX IF NOT EXISTS FOR (o:Organization) ON (o.name)",
                "CREATE INDEX IF NOT EXISTS FOR (e:Event) ON (e.name, e.date)",
                "CREATE INDEX IF NOT EXISTS FOR (l:Location) ON (l.name)",
                "CREATE INDEX IF NOT EXISTS FOR (d:Document) ON (d.file_name)",
                "CREATE INDEX IF NOT EXISTS FOR (d:Document) ON (d.file_hash)",
                "CREATE INDEX IF NOT EXISTS FOR (d:Document) ON (d.processing_timestamp)",
                "CREATE INDEX IF NOT EXISTS FOR (t:Tag) ON (t.name)",
            ]
            
            for constraint in constraints:
                try:
                    session.run(constraint)
                    logger.debug(f"Created constraint: {constraint[:50]}...")
                except Exception as e:
                    logger.warning(f"Constraint creation failed (may already exist): {e}")
            
            for index in indexes:
                try:
                    session.run(index)
                    logger.debug(f"Created index: {index[:50]}...")
                except Exception as e:
                    logger.warning(f"Index creation failed (may already exist): {e}")
            
            logger.info("Schema creation completed")
    
    def close(self):
        """Close database connection"""
        self.driver.close()
        logger.info("Neo4j connection closed")
    
    # ===== Entity Operations =====
    
    def create_entity(self, entity: Entity) -> str:
        """Create or update an entity in the database"""
        with self.driver.session() as session:
            query = f"""
            MERGE (e:{entity.entity_type.value} {{name: $name}})
            SET e.confidence = $confidence,
                e.properties = $properties,
                e.extraction_timestamp = $extraction_timestamp,
                e.verified = $verified,
                e.notes = $notes
            WITH e
            UNWIND $source_documents as doc
            MERGE (d:Document {{file_path: doc}})
            MERGE (e)-[:EXTRACTED_FROM]->(d)
            RETURN elementId(e) as entity_id
            """
            
            # Convert properties to JSON string for Neo4j storage
            properties_json = json.dumps(entity.properties) if entity.properties else '{}'
            logger.debug(f"Storing entity {entity.name} with properties type: {type(entity.properties)}, JSON: {properties_json[:100]}")
            
            result = session.run(query, 
                name=entity.name,
                confidence=entity.confidence,
                properties=properties_json,
                extraction_timestamp=entity.extraction_timestamp,
                verified=entity.verified,
                notes=entity.notes,
                source_documents=entity.source_documents
            )
            
            record = result.single()
            entity_id = record['entity_id'] if record else None
            logger.debug(f"Created/updated entity: {entity.name} ({entity.entity_type.value})")
            return entity_id
    
    def get_entity(self, name: str, entity_type: Optional[EntityType] = None) -> Optional[Dict[str, Any]]:
        """Retrieve an entity by name and optional type"""
        with self.driver.session() as session:
            if entity_type:
                query = f"""
                MATCH (e:{entity_type.value} {{name: $name}})
                OPTIONAL MATCH (e)-[:EXTRACTED_FROM]->(d:Document)
                RETURN e, collect(d.file_path) as source_documents
                """
            else:
                query = """
                MATCH (e {name: $name})
                WHERE e:Person OR e:Organization OR e:Event OR e:Location
                OPTIONAL MATCH (e)-[:EXTRACTED_FROM]->(d:Document)
                RETURN e, labels(e) as labels, collect(d.file_path) as source_documents
                """
            
            result = session.run(query, name=name)
            record = result.single()
            
            if record:
                entity_data = dict(record['e'])
                entity_data['source_documents'] = record['source_documents']
                if not entity_type:
                    entity_data['entity_type'] = record['labels'][0]
                
                # Parse JSON properties back to dict
                if 'properties' in entity_data:
                    if isinstance(entity_data['properties'], str):
                        try:
                            entity_data['properties'] = json.loads(entity_data['properties'])
                            logger.debug(f"Parsed properties for {entity_data.get('name')}: {type(entity_data['properties'])}")
                        except Exception as e:
                            logger.warning(f"Failed to parse properties for {entity_data.get('name')}: {e}")
                            entity_data['properties'] = {}
                    elif not isinstance(entity_data['properties'], dict):
                        logger.warning(f"Properties for {entity_data.get('name')} is unexpected type: {type(entity_data['properties'])}")
                        entity_data['properties'] = {}
                
                return entity_data
            return None
    
    def get_entities(self, entity_type: Optional[EntityType] = None, 
                     confidence_threshold: float = 0.0,
                     limit: int = 1000) -> List[Dict[str, Any]]:
        """Get entities with optional filtering"""
        with self.driver.session() as session:
            if entity_type:
                query = f"""
                MATCH (e:{entity_type.value})
                WHERE e.confidence >= $confidence_threshold
                OPTIONAL MATCH (e)-[:EXTRACTED_FROM]->(d:Document)
                WITH e, collect(d.file_path) as source_documents
                RETURN e, source_documents
                ORDER BY e.confidence DESC
                LIMIT $limit
                """
            else:
                query = """
                MATCH (e)
                WHERE (e:Person OR e:Organization OR e:Event OR e:Location)
                  AND e.confidence >= $confidence_threshold
                OPTIONAL MATCH (e)-[:EXTRACTED_FROM]->(d:Document)
                WITH e, labels(e) as labels, collect(d.file_path) as source_documents
                RETURN e, labels, source_documents
                ORDER BY e.confidence DESC
                LIMIT $limit
                """
            
            result = session.run(query, 
                confidence_threshold=confidence_threshold,
                limit=limit
            )
            
            entities = []
            for record in result:
                entity_data = dict(record['e'])
                entity_data['source_documents'] = record['source_documents']
                if not entity_type:
                    entity_data['entity_type'] = record['labels'][0]
                
                # Parse JSON properties back to dict
                if 'properties' in entity_data:
                    if isinstance(entity_data['properties'], str):
                        try:
                            entity_data['properties'] = json.loads(entity_data['properties'])
                            logger.debug(f"Parsed properties for {entity_data.get('name')}: {type(entity_data['properties'])}")
                        except Exception as e:
                            logger.warning(f"Failed to parse properties for {entity_data.get('name')}: {e}")
                            entity_data['properties'] = {}
                    elif not isinstance(entity_data['properties'], dict):
                        logger.warning(f"Properties for {entity_data.get('name')} is unexpected type: {type(entity_data['properties'])}")
                        entity_data['properties'] = {}
                
                entities.append(entity_data)
            
            return entities
    
    def update_entity(self, name: str, entity_type: EntityType, updates: Dict[str, Any]):
        """Update entity properties"""
        with self.driver.session() as session:
            set_clause = ", ".join([f"e.{key} = ${key}" for key in updates.keys()])
            query = f"""
            MATCH (e:{entity_type.value} {{name: $name}})
            SET {set_clause}
            RETURN e
            """
            
            session.run(query, name=name, **updates)
            logger.debug(f"Updated entity: {name}")
    
    def merge_entities(self, source_name: str, target_name: str, entity_type: EntityType):
        """Merge two entities, keeping the target and transferring all relationships"""
        with self.driver.session() as session:
            query = f"""
            MATCH (source:{entity_type.value} {{name: $source_name}})
            MATCH (target:{entity_type.value} {{name: $target_name}})
            
            // Transfer all outgoing relationships
            OPTIONAL MATCH (source)-[r]->(other)
            WITH source, target, type(r) as rel_type, other, properties(r) as rel_props
            WHERE other <> target
            CALL apoc.create.relationship(target, rel_type, rel_props, other) YIELD rel
            
            // Transfer all incoming relationships
            WITH source, target
            OPTIONAL MATCH (other)-[r]->(source)
            WITH source, target, other, type(r) as rel_type, properties(r) as rel_props
            WHERE other <> target
            CALL apoc.create.relationship(other, rel_type, rel_props, target) YIELD rel
            
            // Update target's source documents
            WITH source, target
            MATCH (source)-[:EXTRACTED_FROM]->(d:Document)
            MERGE (target)-[:EXTRACTED_FROM]->(d)
            
            // Delete source entity
            WITH source
            DETACH DELETE source
            """
            
            session.run(query, source_name=source_name, target_name=target_name)
            logger.info(f"Merged {source_name} into {target_name}")
    
    def delete_entity(self, name: str, entity_type: EntityType):
        """Delete an entity and all its relationships"""
        with self.driver.session() as session:
            query = f"""
            MATCH (e:{entity_type.value} {{name: $name}})
            DETACH DELETE e
            """
            session.run(query, name=name)
            logger.info(f"Deleted entity: {name}")
    
    # ===== Relationship Operations =====
    
    def create_relationship(self, relationship: Relationship) -> str:
        """Create a relationship between entities"""
        with self.driver.session() as session:
            query = f"""
            MATCH (source {{name: $source_name}})
            MATCH (target {{name: $target_name}})
            MERGE (source)-[r:{relationship.relationship_type.value}]->(target)
            SET r.confidence = $confidence,
                r.evidence = $evidence,
                r.properties = $properties,
                r.source_document = $source_document,
                r.evidence_line_start = $evidence_line_start,
                r.evidence_line_end = $evidence_line_end,
                r.timestamp = $timestamp
            RETURN elementId(r) as rel_id
            """
            
            # JSON encode properties dict
            properties_json = json.dumps(relationship.properties) if relationship.properties else '{}'
            logger.debug(f"Storing relationship {relationship.source}->{relationship.target} with properties type: {type(relationship.properties)}, JSON: {properties_json[:100]}")
            
            result = session.run(query,
                source_name=relationship.source,
                target_name=relationship.target,
                confidence=relationship.confidence,
                evidence=relationship.evidence,
                properties=properties_json,
                source_document=relationship.source_document,
                evidence_line_start=relationship.evidence_line_start,
                evidence_line_end=relationship.evidence_line_end,
                timestamp=relationship.timestamp
            )
            
            record = result.single()
            rel_id = record['rel_id'] if record else None
            logger.debug(f"Created relationship: {relationship.source} -> {relationship.target}")
            return rel_id
    
    def get_relationships(self, entity_name: Optional[str] = None,
                         relationship_type: Optional[RelationshipType] = None) -> List[Dict[str, Any]]:
        """Get relationships with optional filtering"""
        with self.driver.session() as session:
            if entity_name and relationship_type:
                query = f"""
                MATCH (source)-[r:{relationship_type.value}]->(target)
                WHERE source.name = $entity_name OR target.name = $entity_name
                RETURN source.name as source, target.name as target, 
                       type(r) as type, r.confidence as confidence, 
                       r.evidence as evidence, r.source_document as source_document,
                       r.evidence_line_start as evidence_line_start,
                       r.evidence_line_end as evidence_line_end,
                       r.properties as properties
                """
            elif entity_name:
                query = """
                MATCH (source)-[r]->(target)
                WHERE (source.name = $entity_name OR target.name = $entity_name)
                  AND type(r) <> 'EXTRACTED_FROM'
                RETURN source.name as source, target.name as target,
                       type(r) as type, r.confidence as confidence, 
                       r.evidence as evidence, r.source_document as source_document,
                       r.evidence_line_start as evidence_line_start,
                       r.evidence_line_end as evidence_line_end,
                       r.properties as properties
                """
            elif relationship_type:
                query = f"""
                MATCH (source)-[r:{relationship_type.value}]->(target)
                RETURN source.name as source, target.name as target,
                       type(r) as type, r.confidence as confidence, 
                       r.evidence as evidence, r.source_document as source_document,
                       r.evidence_line_start as evidence_line_start,
                       r.evidence_line_end as evidence_line_end,
                       r.properties as properties
                """
            else:
                query = """
                MATCH (source)-[r]->(target)
                WHERE type(r) <> 'EXTRACTED_FROM'
                RETURN source.name as source, target.name as target,
                       type(r) as type, r.confidence as confidence, 
                       r.evidence as evidence, r.source_document as source_document,
                       r.evidence_line_start as evidence_line_start,
                       r.evidence_line_end as evidence_line_end,
                       r.properties as properties
                LIMIT 1000
                """
            
            result = session.run(query, entity_name=entity_name)
            
            relationships = []
            for record in result:
                # Parse JSON properties back to dict
                properties_str = record.get('properties', '{}')
                properties = {}
                if properties_str and isinstance(properties_str, str):
                    try:
                        properties = json.loads(properties_str)
                    except Exception as e:
                        logger.warning(f"Failed to parse relationship properties: {e}")
                        properties = {}
                elif isinstance(properties_str, dict):
                    properties = properties_str
                
                rel_data = {
                    'source': record['source'],
                    'target': record['target'],
                    'type': record['type'],
                    'confidence': record.get('confidence', 0.5),
                    'evidence': record.get('evidence', ''),
                    'source_document': record.get('source_document', ''),
                    'evidence_line_start': record.get('evidence_line_start', 0),
                    'evidence_line_end': record.get('evidence_line_end', 0),
                    'properties': properties
                }
                relationships.append(rel_data)
            
            return relationships
    
    def delete_relationship(self, source: str, target: str, relationship_type: RelationshipType):
        """Delete a specific relationship"""
        with self.driver.session() as session:
            query = f"""
            MATCH (source {{name: $source}})-[r:{relationship_type.value}]->(target {{name: $target}})
            DELETE r
            """
            session.run(query, source=source, target=target)
            logger.info(f"Deleted relationship: {source} -> {target}")
    
    # ===== Document Operations =====
    
    def create_document(self, document: Document) -> str:
        """Create or update a document node"""
        with self.driver.session() as session:
            query = """
            MERGE (d:Document {file_path: $file_path})
            SET d.file_name = $file_name,
                d.file_size = $file_size,
                d.file_hash = $file_hash,
                d.file_type = $file_type,
                d.processing_timestamp = $processing_timestamp,
                d.llm_model = $llm_model,
                d.processing_duration = $processing_duration,
                d.status = $status,
                d.error_message = $error_message,
                d.metadata = $metadata
            RETURN elementId(d) as doc_id
            """
            
            result = session.run(query,
                file_path=document.file_path,
                file_name=document.file_name,
                file_size=document.file_size,
                file_hash=document.file_hash,
                file_type=document.file_type,
                processing_timestamp=document.processing_timestamp,
                llm_model=document.llm_model,
                processing_duration=document.processing_duration,
                status=document.status,
                error_message=document.error_message,
                metadata=json.dumps(document.metadata) if document.metadata else '{}'
            )
            
            record = result.single()
            doc_id = record['doc_id'] if record else None
            logger.debug(f"Created/updated document: {document.file_name}")
            return doc_id
    
    def get_document(self, file_path: str) -> Optional[Dict[str, Any]]:
        """Retrieve document by file path"""
        with self.driver.session() as session:
            query = """
            MATCH (d:Document {file_path: $file_path})
            OPTIONAL MATCH (e)-[:EXTRACTED_FROM]->(d)
            RETURN d, count(e) as entity_count
            """
            
            result = session.run(query, file_path=file_path)
            record = result.single()
            
            if record:
                doc_data = dict(record['d'])
                doc_data['entity_count'] = record['entity_count']
                return doc_data
            return None
    
    def get_documents(self, status: Optional[str] = None, limit: int = 1000) -> List[Dict[str, Any]]:
        """Get documents with optional status filter"""
        with self.driver.session() as session:
            if status:
                query = """
                MATCH (d:Document {status: $status})
                OPTIONAL MATCH (e)-[:EXTRACTED_FROM]->(d)
                WITH d, count(e) as entity_count
                RETURN d, entity_count
                ORDER BY d.processing_timestamp DESC
                LIMIT $limit
                """
                result = session.run(query, status=status, limit=limit)
            else:
                query = """
                MATCH (d:Document)
                OPTIONAL MATCH (e)-[:EXTRACTED_FROM]->(d)
                WITH d, count(e) as entity_count
                RETURN d, entity_count
                ORDER BY d.processing_timestamp DESC
                LIMIT $limit
                """
                result = session.run(query, limit=limit)
            
            documents = []
            for record in result:
                doc_data = dict(record['d'])
                doc_data['entity_count'] = record['entity_count']
                
                # Parse JSON metadata back to dict
                if 'metadata' in doc_data and isinstance(doc_data['metadata'], str):
                    try:
                        doc_data['metadata'] = json.loads(doc_data['metadata'])
                    except:
                        doc_data['metadata'] = {}
                
                documents.append(doc_data)
            
            return documents
    
    def clear_all_data(self):
        """Clear all data from the database (use with caution!)"""
        with self.driver.session() as session:
            # Delete all nodes and relationships
            session.run("MATCH (n) DETACH DELETE n")
            logger.info("Cleared all data from Neo4j database")
            
            # Recreate schema
            self._create_schema()
            logger.info("Recreated schema after clearing database")
    
    # ===== Graph Operations =====
    
    def get_graph_data(self, confidence_threshold: float = 0.5) -> Dict[str, Any]:
        """Get node-only graph data for visualization (no relationships)"""
        with self.driver.session() as session:
            # Get nodes with document mention counts
            nodes_query = """
            MATCH (n)
            WHERE (n:Person OR n:Organization OR n:Event OR n:Location)
              AND n.confidence >= $confidence_threshold
            OPTIONAL MATCH (n)-[:EXTRACTED_FROM]->(d:Document)
            WITH n, labels(n) as node_labels, count(DISTINCT d) as doc_mentions
            RETURN elementId(n) as id, n.name as name, node_labels[0] as type,
                   n.confidence as confidence, doc_mentions
            ORDER BY doc_mentions DESC
            LIMIT 500
            """
            
            nodes_result = session.run(nodes_query, confidence_threshold=confidence_threshold)
            nodes = [dict(record) for record in nodes_result]
            
            return {'nodes': nodes}
    
    # ===== Search Operations =====
    
    def search(self, query: str, entity_types: Optional[List[EntityType]] = None) -> Dict[str, List[Dict[str, Any]]]:
        """Full-text search across entities and documents"""
        with self.driver.session() as session:
            # Search entities
            if entity_types:
                type_filter = " OR ".join([f"n:{et.value}" for et in entity_types])
                entity_query = f"""
                MATCH (n)
                WHERE ({type_filter})
                  AND (toLower(n.name) CONTAINS toLower($query)
                       OR any(prop IN keys(n.properties) WHERE toLower(toString(n.properties[prop])) CONTAINS toLower($query)))
                RETURN n, labels(n) as labels
                LIMIT 50
                """
            else:
                entity_query = """
                MATCH (n)
                WHERE (n:Person OR n:Organization OR n:Event OR n:Location)
                  AND (toLower(n.name) CONTAINS toLower($query)
                       OR any(prop IN keys(n.properties) WHERE toLower(toString(n.properties[prop])) CONTAINS toLower($query)))
                RETURN n, labels(n) as labels
                LIMIT 50
                """
            
            entity_result = session.run(entity_query, query=query)
            entities = []
            for record in entity_result:
                entity_data = dict(record['n'])
                entity_data['entity_type'] = record['labels'][0]
                entities.append(entity_data)
            
            # Search documents
            doc_query = """
            MATCH (d:Document)
            WHERE toLower(d.file_name) CONTAINS toLower($query)
               OR any(prop IN keys(d.metadata) WHERE toLower(toString(d.metadata[prop])) CONTAINS toLower($query))
            RETURN d
            LIMIT 20
            """
            
            doc_result = session.run(doc_query, query=query)
            documents = [dict(record['d']) for record in doc_result]
            
            return {'entities': entities, 'documents': documents}
    
    # ===== Timeline Operations =====
    
    def get_timeline_data(self, start_date: Optional[str] = None, 
                         end_date: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get chronological timeline of events and emails"""
        with self.driver.session() as session:
            query = """
            MATCH (n)
            WHERE (n:Event OR n:Email)
              AND exists(n.date)
            """
            
            if start_date:
                query += " AND n.date >= $start_date"
            if end_date:
                query += " AND n.date <= $end_date"
            
            query += """
            OPTIONAL MATCH (n)-[r]-(related)
            WHERE related:Person OR related:Organization OR related:Location
            WITH n, labels(n) as labels, collect({name: related.name, type: labels(related)[0]}) as related_entities
            RETURN n, labels[0] as type, related_entities
            ORDER BY n.date ASC
            """
            
            result = session.run(query, start_date=start_date, end_date=end_date)
            
            timeline = []
            for record in result:
                item = dict(record['n'])
                item['type'] = record['type']
                item['related_entities'] = record['related_entities']
                timeline.append(item)
            
            return timeline
    
    # ===== Similarity Operations =====
    
    def add_similarity_relationship(self, doc1_path: str, doc2_path: str, similarity_score: float):
        """Add a SIMILAR_TO relationship between documents"""
        with self.driver.session() as session:
            query = """
            MATCH (d1:Document {file_path: $doc1_path})
            MATCH (d2:Document {file_path: $doc2_path})
            MERGE (d1)-[r:SIMILAR_TO]-(d2)
            SET r.similarity_score = $similarity_score,
                r.timestamp = $timestamp
            """
            
            session.run(query,
                doc1_path=doc1_path,
                doc2_path=doc2_path,
                similarity_score=similarity_score,
                timestamp=datetime.utcnow().isoformat()
            )
    
    def get_similar_documents(self, file_path: str, threshold: float = 0.7, limit: int = 10) -> List[Dict[str, Any]]:
        """Get similar documents above a similarity threshold"""
        with self.driver.session() as session:
            query = """
            MATCH (d1:Document {file_path: $file_path})-[r:SIMILAR_TO]-(d2:Document)
            WHERE r.similarity_score >= $threshold
            RETURN d2, r.similarity_score as similarity
            ORDER BY r.similarity_score DESC
            LIMIT $limit
            """
            
            result = session.run(query, file_path=file_path, threshold=threshold, limit=limit)
            
            similar_docs = []
            for record in result:
                doc_data = dict(record['d2'])
                doc_data['similarity'] = record['similarity']
                similar_docs.append(doc_data)
            
            return similar_docs
    
    # ===== Statistics =====
    
    def get_stats(self) -> Dict[str, Any]:
        """Get database statistics"""
        with self.driver.session() as session:
            query = """
            MATCH (p:Person) WITH count(p) as person_count
            MATCH (o:Organization) WITH person_count, count(o) as org_count
            MATCH (e:Event) WITH person_count, org_count, count(e) as event_count
            MATCH (l:Location) WITH person_count, org_count, event_count, count(l) as location_count
            MATCH (d:Document) WITH person_count, org_count, event_count, location_count, count(d) as doc_count
            MATCH ()-[r]->() WHERE type(r) <> 'EXTRACTED_FROM'
            RETURN person_count, org_count, event_count, location_count, doc_count, count(r) as relationship_count
            """
            
            result = session.run(query)
            record = result.single()
            
            if record:
                return {
                    'persons': record['person_count'],
                    'organizations': record['org_count'],
                    'events': record['event_count'],
                    'locations': record['location_count'],
                    'documents': record['doc_count'],
                    'relationships': record['relationship_count']
                }
            return {}
    
    # ===== Simple Document Operations (for alternate processing flow) =====
    
    def create_simple_document(self, file_path: str, file_name: str, summary: str, 
                               tags: List[str], metadata: Dict[str, Any] = None,
                               file_size: int = 0, file_hash: str = None,
                               document_type: str = 'document', reviewed: bool = False,
                               flag: Optional[str] = None) -> str:
        """
        Create a simple document node with summary and tags.
        This is for the alternate processing flow.
        
        Args:
            document_type: Meta classification like 'email', 'text', 'image', 'pdf', 'imessage'
            reviewed: User review tracking (default: False)
            flag: Flag type: "important", "needs-review", "follow-up", or None
        """
        with self.driver.session() as session:
            query = """
            MERGE (d:Document {file_path: $file_path})
            SET d.file_name = $file_name,
                d.file_size = $file_size,
                d.file_hash = $file_hash,
                d.summary = $summary,
                d.processing_timestamp = $processing_timestamp,
                d.status = 'completed',
                d.metadata = $metadata,
                d.processing_mode = 'simple',
                d.document_type = $document_type,
                d.reviewed = $reviewed,
                d.flag = $flag
            WITH d
            UNWIND $tags as tag_name
            MERGE (t:Tag {name: tag_name})
            MERGE (d)-[:HAS_TAG]->(t)
            RETURN elementId(d) as doc_id
            """
            
            result = session.run(query,
                file_path=file_path,
                file_name=file_name,
                file_size=file_size,
                file_hash=file_hash,
                summary=summary,
                tags=tags,
                processing_timestamp=datetime.utcnow().isoformat(),
                metadata=json.dumps(metadata) if metadata else '{}',
                document_type=document_type,
                reviewed=reviewed,
                flag=flag
            )
            
            record = result.single()
            doc_id = record['doc_id'] if record else None
            logger.debug(f"Created simple document: {file_name} with {len(tags)} tags, type: {document_type}")
            return doc_id
    
    def get_simple_documents(self, tag: Optional[str] = None, document_type: Optional[str] = None, 
                           review_status: Optional[str] = None, flag_filter: Optional[str] = None,
                           limit: int = 1000) -> List[Dict[str, Any]]:
        """
        Get simple documents with optional filters.
        Returns documents with their summaries, tags, document_type, review status, and flags.
        
        Args:
            tag: Optional tag name to filter by
            document_type: Optional document type to filter by (email, text, image, pdf, imessage)
            review_status: Optional review filter ("reviewed", "unreviewed", "all" or None)
            flag_filter: Optional flag filter ("important", "needs-review", "follow-up", "flagged", "unflagged", "all" or None)
        """
        with self.driver.session() as session:
            # Build query based on filters
            where_clauses = ["d.processing_mode = 'simple'"]
            params = {'limit': limit}
            
            if document_type:
                where_clauses.append("d.document_type = $document_type")
                params['document_type'] = document_type
            
            # Add review status filter
            if review_status == "reviewed":
                where_clauses.append("d.reviewed = true")
            elif review_status == "unreviewed":
                where_clauses.append("(d.reviewed = false OR d.reviewed IS NULL)")
            
            # Add flag filter
            if flag_filter == "important":
                where_clauses.append("d.flag = 'important'")
            elif flag_filter == "needs-review":
                where_clauses.append("d.flag = 'needs-review'")
            elif flag_filter == "follow-up":
                where_clauses.append("d.flag = 'follow-up'")
            elif flag_filter == "flagged":
                where_clauses.append("d.flag IS NOT NULL")
            elif flag_filter == "unflagged":
                where_clauses.append("d.flag IS NULL")
            
            where_clause = " AND ".join(where_clauses)
            
            if tag:
                query = f"""
                MATCH (d:Document)-[:HAS_TAG]->(t:Tag {{name: $tag}})
                WHERE {where_clause}
                OPTIONAL MATCH (d)-[:HAS_TAG]->(all_tags:Tag)
                WITH d, collect(DISTINCT all_tags.name) as tags
                RETURN d.file_path as file_path,
                       d.file_name as file_name,
                       d.summary as summary,
                       d.processing_timestamp as processing_timestamp,
                       d.file_size as file_size,
                       d.metadata as metadata,
                       d.document_type as document_type,
                       d.reviewed as reviewed,
                       d.flag as flag,
                       tags
                ORDER BY d.processing_timestamp DESC
                LIMIT $limit
                """
                params['tag'] = tag
                result = session.run(query, params)
            else:
                query = f"""
                MATCH (d:Document)
                WHERE {where_clause}
                OPTIONAL MATCH (d)-[:HAS_TAG]->(t:Tag)
                WITH d, collect(DISTINCT t.name) as tags
                RETURN d.file_path as file_path,
                       d.file_name as file_name,
                       d.summary as summary,
                       d.processing_timestamp as processing_timestamp,
                       d.file_size as file_size,
                       d.metadata as metadata,
                       d.document_type as document_type,
                       d.reviewed as reviewed,
                       d.flag as flag,
                       tags
                ORDER BY d.processing_timestamp DESC
                LIMIT $limit
                """
                result = session.run(query, params)
            
            documents = []
            for record in result:
                doc_data = {
                    'file_path': record['file_path'],
                    'file_name': record['file_name'],
                    'summary': record['summary'],
                    'processing_timestamp': record['processing_timestamp'],
                    'file_size': record['file_size'],
                    'document_type': record['document_type'] or 'document',
                    'reviewed': record['reviewed'] if record['reviewed'] is not None else False,
                    'flag': record['flag'],
                    'tags': record['tags'] or []
                }
                
                # Parse JSON metadata back to dict
                if record['metadata']:
                    try:
                        doc_data['metadata'] = json.loads(record['metadata'])
                    except:
                        doc_data['metadata'] = {}
                else:
                    doc_data['metadata'] = {}
                
                documents.append(doc_data)
            
            return documents
    
    def update_document_review_status(self, file_path: str, reviewed: bool) -> bool:
        """
        Update the review status of a document.
        
        Args:
            file_path: Document file path
            reviewed: Review status (True/False)
            
        Returns:
            True if successful, False otherwise
        """
        with self.driver.session() as session:
            query = """
            MATCH (d:Document {file_path: $file_path})
            SET d.reviewed = $reviewed
            RETURN d
            """
            
            result = session.run(query, file_path=file_path, reviewed=reviewed)
            record = result.single()
            
            if record:
                logger.debug(f"Updated review status for {file_path}: {reviewed}")
                return True
            else:
                logger.warning(f"Document not found: {file_path}")
                return False
    
    def update_document_flag(self, file_path: str, flag: Optional[str]) -> bool:
        """
        Update the flag status of a document.
        
        Args:
            file_path: Document file path
            flag: Flag type ("important", "needs-review", "follow-up", or None to clear)
            
        Returns:
            True if successful, False otherwise
        """
        with self.driver.session() as session:
            query = """
            MATCH (d:Document {file_path: $file_path})
            SET d.flag = $flag
            RETURN d
            """
            
            result = session.run(query, file_path=file_path, flag=flag)
            record = result.single()
            
            if record:
                logger.debug(f"Updated flag for {file_path}: {flag}")
                return True
            else:
                logger.warning(f"Document not found: {file_path}")
                return False
    
    def get_all_tags(self) -> List[Dict[str, Any]]:
        """Get all tags with document counts"""
        with self.driver.session() as session:
            query = """
            MATCH (t:Tag)<-[:HAS_TAG]-(d:Document)
            WHERE d.processing_mode = 'simple'
            WITH t, count(d) as doc_count
            RETURN t.name as name, doc_count
            ORDER BY doc_count DESC, t.name ASC
            """
            
            result = session.run(query)
            tags = []
            for record in result:
                tags.append({
                    'name': record['name'],
                    'count': record['doc_count']
                })
            
            return tags
    
    def get_document_types(self) -> List[Dict[str, Any]]:
        """Get all document types with counts for simple documents"""
        with self.driver.session() as session:
            query = """
            MATCH (d:Document)
            WHERE d.processing_mode = 'simple'
            WITH coalesce(d.document_type, 'document') as doc_type, count(d) as doc_count
            RETURN doc_type as type, doc_count as count
            ORDER BY doc_count DESC, doc_type ASC
            """
            
            result = session.run(query)
            types = []
            for record in result:
                types.append({
                    'type': record['type'],
                    'count': record['count']
                })
            
            return types
    
    def get_simple_document_detail(self, file_path: str) -> Optional[Dict[str, Any]]:
        """Get full details of a simple document including tags"""
        with self.driver.session() as session:
            query = """
            MATCH (d:Document {file_path: $file_path})
            WHERE d.processing_mode = 'simple'
            OPTIONAL MATCH (d)-[:HAS_TAG]->(t:Tag)
            RETURN d, collect(t.name) as tags
            """
            
            result = session.run(query, file_path=file_path)
            record = result.single()
            
            if record:
                doc_data = dict(record['d'])
                doc_data['tags'] = record['tags'] or []
                
                # Parse JSON metadata back to dict
                if 'metadata' in doc_data and isinstance(doc_data['metadata'], str):
                    try:
                        doc_data['metadata'] = json.loads(doc_data['metadata'])
                    except:
                        doc_data['metadata'] = {}
                
                return doc_data
            return None

