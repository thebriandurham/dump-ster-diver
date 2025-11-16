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
from similarity.document_similarity import DocumentSimilarity
from models import Document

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
# Simple processing uses its own state management
processing_active = False
processing_thread = None
activity_log = []
MAX_ACTIVITY_LOG_SIZE = 100

# Initialize components
try:
    neo4j_client = Neo4jClient(Config.NEO4J_URI, Config.NEO4J_USER, Config.NEO4J_PASSWORD)
    state_manager = StateManager(Config.STATE_FILE)
    text_processor = TextProcessor()
    image_processor = ImageProcessor(Config.OLLAMA_HOST, Config.VISION_MODEL)
    pdf_processor = PDFProcessor(Config.OLLAMA_HOST, Config.VISION_MODEL)
    document_summarizer = DocumentSummarizer(Config.OLLAMA_HOST, Config.TEXT_MODEL)
    simple_processor = SimpleProcessor(Config.OLLAMA_HOST, Config.TEXT_MODEL)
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
        
        # For scanned documents, use SimpleProcessor for classification and tagging
        if metadata.get('needs_simple_processing'):
            logger.info(f"Using SimpleProcessor for scanned document: {file_path.name}")
            simple_result = simple_processor.generate_summary_and_tags(content, metadata)
            metadata['summary'] = simple_result['summary']
            metadata['tags'] = simple_result.get('tags', [])
            metadata['document_type'] = simple_result.get('document_type', 'generic-document')
        else:
            # Use regular document summarizer for non-scanned images and text documents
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


@app.route('/documents/image/<path:file_path>', methods=['GET'])
def view_image(file_path):
    """Serve binary image file"""
    try:
        from pathlib import Path
        from flask import send_file
        import mimetypes
        
        logger.info(f"Request to view image: {file_path}")
        
        # Handle both absolute paths and relative paths
        if file_path.startswith('data/'):
            safe_path = Path('/') / file_path
        elif file_path.startswith('/'):
            safe_path = Path(file_path)
        else:
            safe_path = Path(Config.DATA_DIR) / file_path
        
        # Resolve to absolute path
        safe_path = safe_path.resolve()
        data_dir = Path(Config.DATA_DIR).resolve()
        
        logger.info(f"Resolved image path: {safe_path}")
        
        # Security check: ensure file is within data directory
        try:
            safe_path.relative_to(data_dir)
        except ValueError:
            logger.warning(f"Access denied: {safe_path} is outside {data_dir}")
            return jsonify({'error': 'Access denied: file outside data directory'}), 403
        
        # Check file exists
        if not safe_path.exists():
            logger.warning(f"Image not found: {safe_path}")
            return jsonify({'error': f'Image not found: {safe_path}'}), 404
        
        # Verify it's an image file
        image_extensions = ['.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.tif', '.webp']
        if safe_path.suffix.lower() not in image_extensions:
            logger.warning(f"Not an image file: {safe_path}")
            return jsonify({'error': 'Not an image file'}), 400
        
        # Determine mimetype
        mimetype, _ = mimetypes.guess_type(str(safe_path))
        if not mimetype:
            # Default to common image types
            ext_to_mime = {
                '.jpg': 'image/jpeg',
                '.jpeg': 'image/jpeg',
                '.png': 'image/png',
                '.gif': 'image/gif',
                '.bmp': 'image/bmp',
                '.tiff': 'image/tiff',
                '.tif': 'image/tiff',
                '.webp': 'image/webp'
            }
            mimetype = ext_to_mime.get(safe_path.suffix.lower(), 'application/octet-stream')
        
        logger.info(f"Serving image with mimetype: {mimetype}")
        
        # Send the file
        return send_file(
            str(safe_path),
            mimetype=mimetype,
            as_attachment=False,
            download_name=safe_path.name
        )
    
    except Exception as e:
        logger.error(f"Error serving image: {e}")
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
        # Clear Neo4j database
        neo4j_client.clear_all_data()
        
        # Reset processing state
        state_manager.reset_all()
        
        logger.info("Database and processing state cleared successfully")
        return jsonify({'message': 'Database and processing state cleared successfully'})
    except Exception as e:
        logger.error(f"Error clearing database: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/database/clean-entities', methods=['POST'])
def clean_entities():
    """Remove all entity nodes and relationships, keep only documents"""
    try:
        with neo4j_client.driver.session() as session:
            # Delete all entity nodes (Person, Organization, Event, Location) and their relationships
            result = session.run("""
                MATCH (n)
                WHERE n:Person OR n:Organization OR n:Event OR n:Location
                DETACH DELETE n
                RETURN count(n) as deleted_count
            """)
            record = result.single()
            deleted_count = record['deleted_count'] if record else 0
            
            logger.info(f"Cleaned {deleted_count} entity nodes from database")
            return jsonify({
                'message': f'Successfully removed {deleted_count} entities and their relationships',
                'deleted_count': deleted_count
            })
    except Exception as e:
        logger.error(f"Error cleaning entities: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/config/vision-model', methods=['GET'])
def get_vision_model():
    """Get current vision model for image processing"""
    try:
        return jsonify({
            'vision_model': Config.VISION_MODEL,
            'success': True
        })
    except Exception as e:
        logger.error(f"Error getting vision model: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/config/vision-model', methods=['POST'])
def set_vision_model():
    """Set vision model for image processing"""
    try:
        data = request.get_json()
        new_model = data.get('model')
        
        if not new_model:
            return jsonify({'error': 'Model name required'}), 400
        
        # Update the config (in memory for this session)
        Config.VISION_MODEL = new_model
        
        # Update the image processor instance
        global image_processor, pdf_processor
        image_processor = ImageProcessor(Config.OLLAMA_HOST, Config.VISION_MODEL)
        pdf_processor = PDFProcessor(Config.OLLAMA_HOST, Config.VISION_MODEL)
        
        logger.info(f"Vision model changed to: {new_model}")
        
        return jsonify({
            'success': True,
            'vision_model': Config.VISION_MODEL,
            'message': f'Vision model set to {new_model}'
        })
    except Exception as e:
        logger.error(f"Error setting vision model: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/config/model', methods=['GET'])
def get_model():
    """Get current text model for simple processing"""
    try:
        return jsonify({
            'current_model': Config.TEXT_MODEL,
            'available_models': [
                'llama3.2:3b',
                'qwen3:4b-instruct',
                'qwen3:8b',
                'qwen3:30b-a3b-instruct-2507-fp16'
            ]
        })
    except Exception as e:
        logger.error(f"Error getting model config: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/config/model', methods=['POST'])
def set_model():
    """Set text model for simple processing"""
    try:
        data = request.json
        new_model = data.get('model')
        
        if not new_model:
            return jsonify({'error': 'Model name required'}), 400
        
        # Validate model is in allowed list
        allowed_models = ['llama3.2:3b', 'qwen3:4b-instruct', 'qwen3:8b', 'qwen3:30b-a3b-instruct-2507-fp16']
        if new_model not in allowed_models:
            return jsonify({'error': f'Invalid model. Must be one of: {", ".join(allowed_models)}'}), 400
        
        logger.info(f"Switching text model to {new_model}")
        
        # Reinitialize simple processor with new model
        global simple_processor, document_summarizer
        document_summarizer = DocumentSummarizer(Config.OLLAMA_HOST, new_model)
        simple_processor = SimpleProcessor(Config.OLLAMA_HOST, new_model)
        
        logger.info(f"Successfully switched to model: {new_model}")
        return jsonify({
            'message': f'Model changed to {new_model}',
            'current_model': new_model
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
        
        # Log the content length for debugging
        logger.info(f"Processing {file_path.name}: content length = {len(content)} chars")
        
        # Generate summary, tags, and document type classification
        result = simple_processor.generate_summary_and_tags(content, metadata)
        
        # Check if processing actually failed
        if result.get('processing_failed', False):
            error_msg = f"Processing failed: {result['summary']}"
            logger.error(f"Failed to process {file_path.name}: {error_msg}")
            add_activity(f"✗ Failed {file_path.name}: {error_msg}", 'error')
            state_manager.mark_file_failed(str(file_path), error_msg)
            return False
        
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


@app.route('/simple/process/stop', methods=['POST'])
def stop_simple_processing():
    """Stop simple document processing"""
    global processing_active
    
    if not processing_active:
        return jsonify({'message': 'No processing active'}), 200
    
    try:
        processing_active = False
        return jsonify({'message': 'Processing stopped', 'status': 'stopped'})
    except Exception as e:
        logger.error(f"Error stopping processing: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/simple/process/status', methods=['GET'])
def get_simple_processing_status():
    """Get simple processing status"""
    try:
        stats = state_manager.get_processing_stats()
        current_file = state_manager.get_current_file()
        
        return jsonify({
            'active': processing_active,
            'status': 'running' if processing_active else 'idle',
            'current_file': current_file,
            'stats': {
                'total_files': stats.get('total_files', 0),
                'completed': stats.get('completed', 0),
                'failed': stats.get('failed', 0),
                'skipped': stats.get('skipped', 0),
                'average_time': stats.get('average_time', 0),
                'progress_percentage': stats.get('progress_percentage', 0),
                'eta_seconds': stats.get('eta_seconds', 0)
            },
            'start_time': stats.get('start_time', None)
        })
    except Exception as e:
        logger.error(f"Error getting processing status: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/simple/process/activity', methods=['GET'])
def get_simple_processing_activity():
    """Get recent processing activity"""
    try:
        limit = int(request.args.get('limit', 20))
        return jsonify({
            'activities': activity_log[:limit]
        })
    except Exception as e:
        logger.error(f"Error getting activity: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/simple/documents', methods=['GET'])
def get_simple_documents():
    """Get simple documents with optional filters"""
    try:
        tag = request.args.get('tag')
        document_type = request.args.get('document_type')
        review_status = request.args.get('review_status')
        flag_filter = request.args.get('flag_filter')
        limit = int(request.args.get('limit', 1000))
        
        documents = neo4j_client.get_simple_documents(tag, document_type, review_status, flag_filter, limit)
        
        return jsonify({
            'documents': documents,
            'count': len(documents),
            'filtered_by_tag': tag,
            'filtered_by_type': document_type,
            'filtered_by_review': review_status,
            'filtered_by_flag': flag_filter
        })
    except Exception as e:
        logger.error(f"Error getting simple documents: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/simple/document/<path:file_path>/review', methods=['PATCH'])
def update_document_review_status(file_path):
    """Update document review status"""
    try:
        # Flask's <path> converter removes leading slashes, so add it back if needed
        if not file_path.startswith('/'):
            file_path = '/' + file_path
        
        data = request.get_json()
        if data is None or 'reviewed' not in data:
            return jsonify({'error': 'Missing "reviewed" field in request body'}), 400
        
        reviewed = bool(data['reviewed'])
        success = neo4j_client.update_document_review_status(file_path, reviewed)
        
        if success:
            return jsonify({
                'success': True,
                'file_path': file_path,
                'reviewed': reviewed
            })
        else:
            return jsonify({'error': 'Document not found'}), 404
    except Exception as e:
        logger.error(f"Error updating review status: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/simple/document/<path:file_path>/flag', methods=['PATCH'])
def update_document_flag(file_path):
    """Update document flag"""
    try:
        # Flask's <path> converter removes leading slashes, so add it back if needed
        if not file_path.startswith('/'):
            file_path = '/' + file_path
        
        data = request.get_json()
        if data is None or 'flag' not in data:
            return jsonify({'error': 'Missing "flag" field in request body'}), 400
        
        flag = data['flag']
        
        # Validate flag value
        valid_flags = ['important', 'needs-review', 'follow-up', None]
        if flag not in valid_flags:
            return jsonify({'error': f'Invalid flag value. Must be one of: {valid_flags}'}), 400
        
        success = neo4j_client.update_document_flag(file_path, flag)
        
        if success:
            return jsonify({
                'success': True,
                'file_path': file_path,
                'flag': flag
            })
        else:
            return jsonify({'error': 'Document not found'}), 404
    except Exception as e:
        logger.error(f"Error updating flag: {e}")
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
    logger.info("Starting Dump-ster Diver - Knowledge Graph Forensics System")
    logger.info(f"Neo4j URI: {Config.NEO4J_URI}")
    logger.info(f"Ollama Host: {Config.OLLAMA_HOST}")
    logger.info(f"Data Directory: {Config.DATA_DIR}")
    
    app.run(host='0.0.0.0', port=5000, debug=Config.FLASK_DEBUG)

