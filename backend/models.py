from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from datetime import datetime
from enum import Enum

class EntityType(Enum):
    """Entity types in the knowledge graph"""
    PERSON = "Person"
    ORGANIZATION = "Organization"
    EVENT = "Event"
    LOCATION = "Location"
    EMAIL = "Email"
    DOCUMENT = "Document"

class RelationshipType(Enum):
    """Relationship types in the knowledge graph"""
    SENT_TO = "SENT_TO"
    CC = "CC"
    BCC = "BCC"
    MENTIONED_IN = "MENTIONED_IN"
    WORKS_FOR = "WORKS_FOR"
    ATTENDED = "ATTENDED"
    LOCATED_AT = "LOCATED_AT"
    SIMILAR_TO = "SIMILAR_TO"

@dataclass
class Entity:
    """Represents an entity in the knowledge graph"""
    name: str
    entity_type: EntityType
    confidence: float
    properties: Dict[str, Any] = field(default_factory=dict)
    source_documents: List[str] = field(default_factory=list)
    extraction_timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    verified: bool = False
    notes: str = ""
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert entity to dictionary"""
        return {
            'name': self.name,
            'entity_type': self.entity_type.value,
            'confidence': self.confidence,
            'properties': self.properties,
            'source_documents': self.source_documents,
            'extraction_timestamp': self.extraction_timestamp,
            'verified': self.verified,
            'notes': self.notes
        }

@dataclass
class Relationship:
    """Represents a relationship between entities"""
    source: str
    target: str
    relationship_type: RelationshipType
    confidence: float
    evidence: str = ""
    properties: Dict[str, Any] = field(default_factory=dict)
    source_document: str = ""  # File path of the document this relationship was extracted from
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert relationship to dictionary"""
        return {
            'source': self.source,
            'target': self.target,
            'relationship_type': self.relationship_type.value,
            'confidence': self.confidence,
            'evidence': self.evidence,
            'properties': self.properties,
            'source_document': self.source_document,
            'timestamp': self.timestamp
        }

@dataclass
class Document:
    """Represents a document being processed"""
    file_path: str
    file_name: str
    file_size: int
    file_hash: str
    file_type: str
    processing_timestamp: Optional[str] = None
    llm_model: Optional[str] = None
    processing_duration: Optional[float] = None
    status: str = "pending"  # pending, processing, completed, failed
    error_message: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert document to dictionary"""
        return {
            'file_path': self.file_path,
            'file_name': self.file_name,
            'file_size': self.file_size,
            'file_hash': self.file_hash,
            'file_type': self.file_type,
            'processing_timestamp': self.processing_timestamp,
            'llm_model': self.llm_model,
            'processing_duration': self.processing_duration,
            'status': self.status,
            'error_message': self.error_message,
            'metadata': self.metadata
        }

@dataclass
class ExtractedData:
    """Container for extracted entities and relationships from a document"""
    entities: List[Entity] = field(default_factory=list)
    relationships: List[Relationship] = field(default_factory=list)
    document: Optional[Document] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert extracted data to dictionary"""
        return {
            'entities': [e.to_dict() for e in self.entities],
            'relationships': [r.to_dict() for r in self.relationships],
            'document': self.document.to_dict() if self.document else None
        }

