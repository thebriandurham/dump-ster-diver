from flask import Flask, jsonify, request
from flask_cors import CORS
import logging
from pathlib import Path
import threading
import time
from datetime import datetime

from config import Config
from db.neo4j_client import Neo4jClient
from state_manager import StateManager
from processors.text_processor import TextProcessor
from processors.image_processor import ImageProcessor, PDFProcessor
from processors.document_summarizer import DocumentSummarizer
from processors.simple_processor import SimpleProcessor
from extractors.entity_extractor import EntityExtractor
from extractors.relationship_extractor import RelationshipExtractor
from deduplication.entity_matcher import EntityMatcher
from similarity.document_similarity import DocumentSimilarity
from models import Document, EntityType, RelationshipType

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Initialize Flask app
app = Flask(__name__)
CORS(app)
app.config.from_object(Config)

# Global state
processing_active = False
processing_thread = None
activity_log = []  # Recent activity entries for UI
MAX_ACTIVITY_LOG_SIZE = 100
current_text_model = Config.TEXT_MODEL  # Dynamically changeable model

# Initialize components
try:
    neo4j_client = Neo4jClient(Config.NEO4J_URI, Config.NEO4J_USER, Config.NEO4J_PASSWORD)
    state_manager = StateManager(Config.STATE_FILE)
    text_processor = TextProcessor()
    image_processor = ImageProcessor(Config.OLLAMA_HOST, Config.VISION_MODEL)
    pdf_processor = PDFProcessor(Config.OLLAMA_HOST, Config.VISION_MODEL)
    document_summarizer = DocumentSummarizer(Config.OLLAMA_HOST, Config.TEXT_MODEL)
    simple_processor = SimpleProcessor(Config.OLLAMA_HOST, Config.TEXT_MODEL)
    entity_extractor = EntityExtractor(Config.OLLAMA_HOST, Config.TEXT_MODEL)
    relationship_extractor = RelationshipExtractor(Config.OLLAMA_HOST, Config.TEXT_MODEL)
    entity_matcher = EntityMatcher(Config.OLLAMA_HOST, Config.TEXT_MODEL)
    doc_similarity = DocumentSimilarity()
    
    logger.info("All components initialized successfully")
except Exception as e:
    logger.error(f"Failed to initialize components: {e}")
    raise


def add_activity(message: str, level: str = 'info'):
    """Add an activity log entry"""
    global activity_log
    entry = {
        'timestamp': datetime.utcnow().isoformat(),
        'message': message,
        'level': level
    }
    activity_log.insert(0, entry)
    
    # Keep only last MAX_ACTIVITY_LOG_SIZE entries
    if len(activity_log) > MAX_ACTIVITY_LOG_SIZE:
        activity_log = activity_log[:MAX_ACTIVITY_LOG_SIZE]


def process_document(file_path: Path) -> bool:
    """Process a single document file"""
    try:
        start_time = time.time()
        file_hash = state_manager.get_file_hash(file_path)
        
        # Mark as processing
        state_manager.mark_file_processing(str(file_path), file_hash)
        
        # Determine processor
        if text_processor.can_process(file_path):
            processor = text_processor
            llm_model = Config.TEXT_MODEL
        elif image_processor.can_process(file_path):
            processor = image_processor
            llm_model = Config.VISION_MODEL
        elif pdf_processor.can_process(file_path):
            processor = pdf_processor
            llm_model = Config.VISION_MODEL
        else:
            state_manager.mark_file_skipped(str(file_path), "Unsupported file type")
            return False
        
        # Process file
        logger.info(f"Processing: {file_path.name}")
        add_activity(f"Processing {file_path.name}")
        processed_data = processor.process_file(file_path)
        
        # Generate document summary
        content = processed_data['content']
        metadata = processed_data.get('metadata', {})
        
        summary = document_summarizer.generate_summary(content, metadata, max_words=100)
        metadata['summary'] = summary
        
        # Create document node
        document = Document(
            file_path=str(file_path),
            file_name=file_path.name,
            file_size=file_path.stat().st_size,
            file_hash=file_hash,
            file_type=processed_data['type'],
            processing_timestamp=datetime.utcnow().isoformat(),
            llm_model=llm_model,
            status='processing',
            metadata=metadata
        )
        
        # Save document to database
        neo4j_client.create_document(document)
        
        # Extract entities
        content = processed_data['content']
        metadata = processed_data.get('metadata', {})
        
        entities = entity_extractor.extract_entities(content, str(file_path), metadata)
        
        # Add entities from email metadata
        if metadata.get('type') == 'email':
            email_entities = entity_extractor.extract_from_email_metadata(metadata, str(file_path))
            entities.extend(email_entities)
        
        # Merge duplicates within document
        entities = entity_extractor.merge_duplicate_entities(entities)
        logger.info(f"After merging duplicates: {len(entities)} entities")
        
        # Deduplicate against existing entities in DB
        for entity in entities:
            # Check if similar entity exists
            existing_entities = neo4j_client.get_entities(
                entity_type=entity.entity_type,
                confidence_threshold=0.0
            )
            
            similar = entity_matcher.find_similar_entities_in_db(entity, existing_entities)
            
            if similar:
                # Update existing entity
                entity.name = similar['name']  # Use canonical name
            
            # Save entity
            neo4j_client.create_entity(entity)
        
        logger.info(f"Saved {len(entities)} entities to database")
        
        # Extract relationships
        logger.info(f"Extracting relationships from {len(entities)} entities...")
        relationships = relationship_extractor.extract_relationships(content, entities, metadata, str(file_path))
        logger.info(f"Extracted {len(relationships)} relationships")
        
        # Add inferred organizational relationships
        org_rels = relationship_extractor.infer_organizational_relationships(entities)
        for rel in org_rels:
            rel.source_document = str(file_path)
        relationships.extend(org_rels)
        
        # Save relationships
        for relationship in relationships:
            neo4j_client.create_relationship(relationship)
        
        # Compute document embedding for similarity
        if content and len(content.strip()) > 20:
            embedding = doc_similarity.compute_embedding(content)
            doc_similarity.cache_embedding(str(file_path), embedding)
            
            # Find similar documents
            cached_embeddings = [
                (doc_id, emb) for doc_id, emb in doc_similarity.embedding_cache.items()
                if doc_id != str(file_path)
            ]
            
            if cached_embeddings:
                similar_docs = doc_similarity.find_similar_documents(
                    embedding,
                    cached_embeddings,
                    threshold=Config.SIMILARITY_THRESHOLD,
                    top_k=10
                )
                
                for similar_doc, similarity in similar_docs:
                    neo4j_client.add_similarity_relationship(
                        str(file_path),
                        similar_doc,
                        similarity
                    )
        
        # Mark document as completed
        document.status = 'completed'
        document.processing_duration = time.time() - start_time
        neo4j_client.create_document(document)
        
        # Update state
        state_manager.mark_file_completed(
            str(file_path),
            document.processing_duration,
            len(entities)
        )
        
        logger.info(f"Completed: {file_path.name} ({len(entities)} entities, {len(relationships)} relationships)")
        add_activity(f"✓ Completed {file_path.name} - {len(entities)} entities, {len(relationships)} relationships", 'success')
        return True
    
    except Exception as e:
        logger.error(f"Error processing {file_path}: {e}")
        add_activity(f"✗ Failed {file_path.name}: {str(e)[:100]}", 'error')
        state_manager.mark_file_failed(str(file_path), str(e))
        
        # Update document status
        try:
            document.status = 'failed'
            document.error_message = str(e)
            neo4j_client.create_document(document)
        except:
            pass
        
        return False


def process_all_documents():
    """Process all documents in the data directory"""
    global processing_active
    
    try:
        processing_active = True
        
        # Find all files
        data_dir = Config.DATA_DIR
        all_files = []
        
        for ext in ['.txt', '.eml', '.msg', '.jpg', '.jpeg', '.png', '.gif', '.pdf']:
            all_files.extend(data_dir.glob(f'**/*{ext}'))
        
        logger.info(f"Found {len(all_files)} total files")
        add_activity(f"Found {len(all_files)} total files")
        
        # Get unprocessed files
        files_to_process = state_manager.get_unprocessed_files(all_files)
        logger.info(f"Need to process {len(files_to_process)} files")
        add_activity(f"Processing {len(files_to_process)} files")
        
        if not files_to_process:
            logger.info("No files to process")
            processing_active = False
            return
        
        # Start processing session
        state_manager.start_processing_session(len(files_to_process))
        
        # Process each file sequentially
        for file_path in files_to_process:
            if not processing_active:
                logger.info("Processing interrupted")
                break
            
            process_document(file_path)
        
        # End processing session
        state_manager.end_processing_session()
        
        logger.info("Document processing completed")
    
    except Exception as e:
        logger.error(f"Error in processing pipeline: {e}")
    
    finally:
        processing_active = False


# API Endpoints

@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({'status': 'healthy', 'timestamp': datetime.utcnow().isoformat()})


@app.route('/stats', methods=['GET'])
def get_stats():
    """Get database statistics"""
    try:
        db_stats = neo4j_client.get_stats()
        processing_stats = state_manager.get_processing_stats()
        
        return jsonify({
            'database': db_stats,
            'processing': processing_stats
        })
    except Exception as e:
        logger.error(f"Error getting stats: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/process/start', methods=['POST'])
def start_processing():
    """Start document processing"""
    global processing_thread, processing_active
    
    if processing_active:
        return jsonify({'error': 'Processing already active'}), 400
    
    try:
        processing_thread = threading.Thread(target=process_all_documents)
        processing_thread.start()
        
        return jsonify({'message': 'Processing started', 'status': 'running'})
    except Exception as e:
        logger.error(f"Error starting processing: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/process/stop', methods=['POST'])
def stop_processing():
    """Stop document processing"""
    global processing_active
    
    if not processing_active:
        return jsonify({'error': 'No processing active'}), 400
    
    processing_active = False
    return jsonify({'message': 'Processing stopped'})


@app.route('/process/status', methods=['GET'])
def get_processing_status():
    """Get processing status"""
    try:
        stats = state_manager.get_processing_stats()
        current_file = state_manager.get_current_file()
        
        return jsonify({
            'active': processing_active,
            'current_file': current_file,
            'stats': stats
        })
    except Exception as e:
        logger.error(f"Error getting processing status: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/process/activity', methods=['GET'])
def get_activity_log():
    """Get recent activity log entries"""
    try:
        # Get the number of entries requested (default 50)
        limit = request.args.get('limit', 50, type=int)
        return jsonify({'activities': activity_log[:limit]})
    except Exception as e:
        logger.error(f"Error getting activity log: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/entities', methods=['GET'])
def get_entities():
    """Get entities with optional filtering"""
    try:
        entity_type_str = request.args.get('type')
        confidence = float(request.args.get('confidence', 0.0))
        limit = int(request.args.get('limit', 1000))
        
        entity_type = None
        if entity_type_str:
            entity_type = EntityType[entity_type_str.upper()]
        
        entities = neo4j_client.get_entities(entity_type, confidence, limit)
        
        return jsonify({'entities': entities, 'count': len(entities)})
    except Exception as e:
        logger.error(f"Error getting entities: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/entities/<name>', methods=['GET'])
def get_entity(name):
    """Get specific entity"""
    try:
        entity_type_str = request.args.get('type')
        entity_type = EntityType[entity_type_str.upper()] if entity_type_str else None
        
        entity = neo4j_client.get_entity(name, entity_type)
        
        if entity:
            return jsonify(entity)
        else:
            return jsonify({'error': 'Entity not found'}), 404
    except Exception as e:
        logger.error(f"Error getting entity: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/relationships', methods=['GET'])
def get_relationships():
    """Get relationships with optional filtering"""
    try:
        entity_name = request.args.get('entity')
        rel_type_str = request.args.get('type')
        
        rel_type = None
        if rel_type_str:
            rel_type = RelationshipType[rel_type_str.upper()]
        
        relationships = neo4j_client.get_relationships(entity_name, rel_type)
        
        return jsonify({'relationships': relationships, 'count': len(relationships)})
    except Exception as e:
        logger.error(f"Error getting relationships: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/graph', methods=['GET'])
def get_graph():
    """Get graph data for visualization"""
    try:
        confidence = float(request.args.get('confidence', 0.5))
        
        graph_data = neo4j_client.get_graph_data(confidence)
        
        return jsonify(graph_data)
    except Exception as e:
        logger.error(f"Error getting graph data: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/timeline', methods=['GET'])
def get_timeline():
    """Get timeline data"""
    try:
        start_date = request.args.get('start')
        end_date = request.args.get('end')
        
        timeline = neo4j_client.get_timeline_data(start_date, end_date)
        
        return jsonify({'timeline': timeline, 'count': len(timeline)})
    except Exception as e:
        logger.error(f"Error getting timeline: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/search', methods=['GET'])
def search():
    """Search entities and documents"""
    try:
        query = request.args.get('q', '')
        entity_types_str = request.args.get('types', '')
        
        if not query:
            return jsonify({'error': 'Query parameter required'}), 400
        
        entity_types = None
        if entity_types_str:
            entity_types = [EntityType[t.strip().upper()] for t in entity_types_str.split(',')]
        
        results = neo4j_client.search(query, entity_types)
        
        return jsonify(results)
    except Exception as e:
        logger.error(f"Error searching: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/documents', methods=['GET'])
def get_documents():
    """Get documents with optional filtering"""
    try:
        status = request.args.get('status')
        limit = int(request.args.get('limit', 1000))
        
        documents = neo4j_client.get_documents(status, limit)
        
        return jsonify({'documents': documents, 'count': len(documents)})
    except Exception as e:
        logger.error(f"Error getting documents: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/documents/<path:file_path>', methods=['GET'])
def get_document(file_path):
    """Get specific document metadata"""
    try:
        document = neo4j_client.get_document(file_path)
        
        if document:
            return jsonify(document)
        else:
            return jsonify({'error': 'Document not found'}), 404
    except Exception as e:
        logger.error(f"Error getting document: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/documents/view/<path:file_path>', methods=['GET'])
def view_document(file_path):
    """View document content from file system"""
    try:
        # Ensure the file_path doesn't escape the data directory
        from pathlib import Path
        import os
        
        logger.info(f"Request to view document: {file_path}")
        
        # Handle both absolute paths and relative paths
        # If path starts with 'data/', treat it as absolute from root
        if file_path.startswith('data/'):
            safe_path = Path('/') / file_path
        elif file_path.startswith('/'):
            safe_path = Path(file_path)
        else:
            # Relative path - join with data directory
            safe_path = Path(Config.DATA_DIR) / file_path
        
        # Resolve to absolute path
        safe_path = safe_path.resolve()
        data_dir = Path(Config.DATA_DIR).resolve()
        
        logger.info(f"Resolved path: {safe_path}")
        logger.info(f"DATA_DIR: {data_dir}")
        
        # Check if the file is within the data directory
        try:
            safe_path.relative_to(data_dir)
        except ValueError:
            logger.warning(f"Access denied: {safe_path} is outside {data_dir}")
            return jsonify({'error': 'Access denied: file outside data directory'}), 403
        
        if not safe_path.exists():
            logger.warning(f"File not found: {safe_path}")
            return jsonify({'error': f'File not found on disk: {safe_path}'}), 404
        
        # Read the file content
        logger.info(f"Reading file from: {safe_path}")
        try:
            with open(safe_path, 'r', encoding='utf-8') as f:
                content = f.read()
        except UnicodeDecodeError:
            logger.info("UTF-8 failed, trying latin-1 encoding")
            # Try with latin-1 if UTF-8 fails
            with open(safe_path, 'r', encoding='latin-1') as f:
                content = f.read()
        
        logger.info(f"Successfully read {len(content)} characters")
        
        # Split content into lines for easier highlighting
        lines = content.split('\n')
        
        return jsonify({
            'file_path': str(file_path),
            'file_name': safe_path.name,
            'content': content,
            'lines': lines,
            'line_count': len(lines),
            'metadata': {}
        })
    
    except Exception as e:
        logger.error(f"Error viewing document: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return jsonify({'error': str(e)}), 500


@app.route('/similar/<path:file_path>', methods=['GET'])
def get_similar_documents(file_path):
    """Get similar documents"""
    try:
        threshold = float(request.args.get('threshold', 0.7))
        limit = int(request.args.get('limit', 10))
        
        similar = neo4j_client.get_similar_documents(file_path, threshold, limit)
        
        return jsonify({'similar_documents': similar, 'count': len(similar)})
    except Exception as e:
        logger.error(f"Error getting similar documents: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/annotate', methods=['POST'])
def annotate():
    """Manual annotation of entities"""
    try:
        data = request.json
        action = data.get('action')  # update, merge, delete
        
        if action == 'update':
            name = data.get('name')
            entity_type = EntityType[data.get('type').upper()]
            updates = data.get('updates', {})
            
            neo4j_client.update_entity(name, entity_type, updates)
            return jsonify({'message': 'Entity updated'})
        
        elif action == 'merge':
            source = data.get('source')
            target = data.get('target')
            entity_type = EntityType[data.get('type').upper()]
            
            neo4j_client.merge_entities(source, target, entity_type)
            return jsonify({'message': 'Entities merged'})
        
        elif action == 'delete':
            name = data.get('name')
            entity_type = EntityType[data.get('type').upper()]
            
            neo4j_client.delete_entity(name, entity_type)
            return jsonify({'message': 'Entity deleted'})
        
        else:
            return jsonify({'error': 'Invalid action'}), 400
    
    except Exception as e:
        logger.error(f"Error in annotation: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/state/reset', methods=['POST'])
def reset_state():
    """Reset processing state"""
    try:
        state_manager.reset_all()
        return jsonify({'message': 'State reset'})
    except Exception as e:
        logger.error(f"Error resetting state: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/state/reset-failed', methods=['POST'])
def reset_failed():
    """Reset failed files"""
    try:
        count = state_manager.reset_failed_files()
        return jsonify({'message': f'Reset {count} failed files'})
    except Exception as e:
        logger.error(f"Error resetting failed files: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/state/reset-all', methods=['POST'])
def reset_all():
    """Reset all processing state"""
    try:
        state_manager.reset_all()
        return jsonify({'message': 'All processing state has been reset'})
    except Exception as e:
        logger.error(f"Error resetting all state: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/database/clear', methods=['POST'])
def clear_database():
    """Clear all data from Neo4j database and reset processing state"""
    try:
        # Stop any active processing first
        global processing_active
        if processing_active:
            return jsonify({'error': 'Cannot clear database while processing is active. Stop processing first.'}), 400
        
        # Clear Neo4j database
        neo4j_client.clear_all_data()
        
        # Reset processing state
        state_manager.reset_all()
        
        # Clear activity log
        global activity_log
        activity_log = []
        
        logger.info("Database and processing state cleared successfully")
        return jsonify({'message': 'Database and processing state cleared successfully'})
    except Exception as e:
        logger.error(f"Error clearing database: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/config/model', methods=['GET'])
def get_model():
    """Get current text model"""
    try:
        return jsonify({
            'current_model': current_text_model,
            'available_models': [
                'llama3.2:3b',
                'qwen3:4b-instruct',
                'qwen3:8b'
            ]
        })
    except Exception as e:
        logger.error(f"Error getting model config: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/config/model', methods=['POST'])
def set_model():
    """Set text model (affects entity extraction, relationship extraction, and summarization)"""
    try:
        global current_text_model, entity_extractor, relationship_extractor, entity_matcher, document_summarizer
        
        # Check if processing is active
        if processing_active:
            return jsonify({'error': 'Cannot change model while processing is active. Stop processing first.'}), 400
        
        data = request.json
        new_model = data.get('model')
        
        if not new_model:
            return jsonify({'error': 'Model name required'}), 400
        
        # Validate model is in allowed list
        allowed_models = ['llama3.2:3b', 'qwen3:4b-instruct', 'qwen3:8b', 'qwen3:30b-a3b-instruct-2507-fp16']
        if new_model not in allowed_models:
            return jsonify({'error': f'Invalid model. Must be one of: {", ".join(allowed_models)}'}), 400
        
        logger.info(f"Switching text model from {current_text_model} to {new_model}")
        
        # Update global model
        current_text_model = new_model
        
        # Reinitialize components that use the text model
        entity_extractor = EntityExtractor(Config.OLLAMA_HOST, current_text_model)
        relationship_extractor = RelationshipExtractor(Config.OLLAMA_HOST, current_text_model)
        entity_matcher = EntityMatcher(Config.OLLAMA_HOST, current_text_model)
        document_summarizer = DocumentSummarizer(Config.OLLAMA_HOST, current_text_model)
        simple_processor = SimpleProcessor(Config.OLLAMA_HOST, current_text_model)
        
        logger.info(f"Successfully switched to model: {new_model}")
        return jsonify({
            'message': f'Model changed to {new_model}',
            'current_model': current_text_model
        })
    except Exception as e:
        logger.error(f"Error setting model: {e}")
        return jsonify({'error': str(e)}), 500


# ===== Simple Processing Endpoints (Alternate Flow) =====

def process_document_simple(file_path: Path) -> bool:
    """Process a single document with the simple flow (summary + tags only)"""
    try:
        start_time = time.time()
        file_hash = state_manager.get_file_hash(file_path)
        
        # Mark as processing
        state_manager.mark_file_processing(str(file_path), file_hash)
        
        # Determine processor to get content
        if text_processor.can_process(file_path):
            processor = text_processor
        elif image_processor.can_process(file_path):
            processor = image_processor
        elif pdf_processor.can_process(file_path):
            processor = pdf_processor
        else:
            state_manager.mark_file_skipped(str(file_path), "Unsupported file type")
            return False
        
        # Process file to get content
        logger.info(f"Simple processing: {file_path.name}")
        add_activity(f"Simple processing {file_path.name}")
        processed_data = processor.process_file(file_path)
        
        content = processed_data['content']
        metadata = processed_data.get('metadata', {})
        
        # Generate summary, tags, and document type classification
        result = simple_processor.generate_summary_and_tags(content, metadata)
        
        # Save to database with LLM-determined document type
        neo4j_client.create_simple_document(
            file_path=str(file_path),
            file_name=file_path.name,
            summary=result['summary'],
            tags=result['tags'],
            metadata=metadata,
            file_size=file_path.stat().st_size,
            file_hash=file_hash,
            document_type=result.get('document_type', 'generic-document')
        )
        
        # Update state
        processing_duration = time.time() - start_time
        state_manager.mark_file_completed(
            str(file_path),
            processing_duration,
            0  # no entities in simple mode
        )
        
        logger.info(f"Completed simple processing: {file_path.name} ({len(result['tags'])} tags)")
        add_activity(f"✓ Completed {file_path.name} - {len(result['tags'])} tags", 'success')
        return True
    
    except Exception as e:
        logger.error(f"Error in simple processing {file_path}: {e}")
        add_activity(f"✗ Failed {file_path.name}: {str(e)[:100]}", 'error')
        state_manager.mark_file_failed(str(file_path), str(e))
        return False


def process_all_documents_simple():
    """Process all documents with the simple flow"""
    global processing_active
    
    try:
        processing_active = True
        
        # Find all files
        data_dir = Config.DATA_DIR
        all_files = []
        
        for ext in ['.txt', '.eml', '.msg', '.jpg', '.jpeg', '.png', '.gif', '.pdf']:
            all_files.extend(data_dir.glob(f'**/*{ext}'))
        
        logger.info(f"Found {len(all_files)} total files for simple processing")
        add_activity(f"Found {len(all_files)} total files")
        
        # Get unprocessed files
        files_to_process = state_manager.get_unprocessed_files(all_files)
        logger.info(f"Need to process {len(files_to_process)} files")
        add_activity(f"Simple processing {len(files_to_process)} files")
        
        if not files_to_process:
            logger.info("No files to process")
            processing_active = False
            return
        
        # Start processing session
        state_manager.start_processing_session(len(files_to_process))
        
        # Process each file sequentially
        for file_path in files_to_process:
            if not processing_active:
                logger.info("Processing interrupted")
                break
            
            process_document_simple(file_path)
        
        # End processing session
        state_manager.end_processing_session()
        
        logger.info("Simple document processing completed")
    
    except Exception as e:
        logger.error(f"Error in simple processing pipeline: {e}")
    
    finally:
        processing_active = False


@app.route('/simple/process/start', methods=['POST'])
def start_simple_processing():
    """Start simple document processing (summary + tags only)"""
    global processing_thread, processing_active
    
    if processing_active:
        return jsonify({'error': 'Processing already active'}), 400
    
    try:
        processing_thread = threading.Thread(target=process_all_documents_simple)
        processing_thread.start()
        
        return jsonify({'message': 'Simple processing started', 'status': 'running'})
    except Exception as e:
        logger.error(f"Error starting simple processing: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/simple/documents', methods=['GET'])
def get_simple_documents():
    """Get simple documents with optional tag and document_type filters"""
    try:
        tag = request.args.get('tag')
        document_type = request.args.get('document_type')
        limit = int(request.args.get('limit', 1000))
        
        documents = neo4j_client.get_simple_documents(tag, document_type, limit)
        
        return jsonify({
            'documents': documents,
            'count': len(documents),
            'filtered_by_tag': tag,
            'filtered_by_type': document_type
        })
    except Exception as e:
        logger.error(f"Error getting simple documents: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/simple/tags', methods=['GET'])
def get_tags():
    """Get all tags with document counts"""
    try:
        tags = neo4j_client.get_all_tags()
        
        return jsonify({
            'tags': tags,
            'count': len(tags)
        })
    except Exception as e:
        logger.error(f"Error getting tags: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/simple/document-types', methods=['GET'])
def get_document_types():
    """Get all document types with counts"""
    try:
        types = neo4j_client.get_document_types()
        
        return jsonify({
            'document_types': types,
            'count': len(types)
        })
    except Exception as e:
        logger.error(f"Error getting document types: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/simple/document/<path:file_path>', methods=['GET'])
def get_simple_document_detail(file_path):
    """Get detailed information about a simple document"""
    try:
        # Flask's <path> converter removes leading slashes, so add it back if needed
        if not file_path.startswith('/'):
            file_path = '/' + file_path
        
        logger.info(f"Fetching simple document detail for: {file_path}")
        document = neo4j_client.get_simple_document_detail(file_path)
        
        if document:
            logger.info(f"Found document: {document.get('file_name', 'unknown')}")
            return jsonify(document)
        else:
            logger.warning(f"Document not found in database: {file_path}")
            # Also try without the leading slash
            if file_path.startswith('/'):
                logger.info(f"Trying without leading slash: {file_path[1:]}")
                document = neo4j_client.get_simple_document_detail(file_path[1:])
                if document:
                    logger.info(f"Found document with alternate path")
                    return jsonify(document)
            
            return jsonify({'error': f'Document not found: {file_path}'}), 404
    except Exception as e:
        logger.error(f"Error getting simple document detail for '{file_path}': {e}")
        import traceback
        logger.error(traceback.format_exc())
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    logger.info("Starting Knowledge Graph Forensics System")
    logger.info(f"Neo4j URI: {Config.NEO4J_URI}")
    logger.info(f"Ollama Host: {Config.OLLAMA_HOST}")
    logger.info(f"Data Directory: {Config.DATA_DIR}")
    
    app.run(host='0.0.0.0', port=5000, debug=Config.FLASK_DEBUG)

