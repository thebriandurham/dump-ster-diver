import os
from pathlib import Path

class Config:
    """Application configuration"""
    
    # Neo4j Configuration
    NEO4J_URI = os.getenv('NEO4J_URI', 'bolt://neo4j:7687')
    NEO4J_USER = os.getenv('NEO4J_USER', 'neo4j')
    NEO4J_PASSWORD = os.getenv('NEO4J_PASSWORD', 'knowledge_graph_2024')
    
    # Ollama Configuration
    OLLAMA_HOST = os.getenv('OLLAMA_HOST', 'http://host.docker.internal:11434')
    TEXT_MODEL = os.getenv('TEXT_MODEL', 'qwen3:4b-instruct')  # Best balance of speed and quality
    VISION_MODEL = os.getenv('VISION_MODEL', 'qwen3-vl:8b')
    
    # Processing Configuration
    CONFIDENCE_THRESHOLD = float(os.getenv('CONFIDENCE_THRESHOLD', '0.5'))
    SIMILARITY_THRESHOLD = float(os.getenv('SIMILARITY_THRESHOLD', '0.7'))
    BATCH_SIZE = int(os.getenv('BATCH_SIZE', '1'))
    
    # Paths
    DATA_DIR = Path('/data/documents')
    STATE_FILE = Path('/app/state/processed_state.json')
    
    # Flask Configuration
    FLASK_ENV = os.getenv('FLASK_ENV', 'development')
    FLASK_DEBUG = os.getenv('FLASK_DEBUG', '1') == '1'
    
    # Entity Types
    ENTITY_TYPES = ['Person', 'Organization', 'Event', 'Location', 'Email', 'Document']
    
    # Relationship Types
    RELATIONSHIP_TYPES = [
        'SENT_TO', 'CC', 'BCC', 'MENTIONED_IN', 
        'WORKS_FOR', 'ATTENDED', 'LOCATED_AT', 'SIMILAR_TO'
    ]

