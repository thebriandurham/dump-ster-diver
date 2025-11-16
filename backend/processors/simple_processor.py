import logging
import ollama
from typing import Dict, Any, List
from pathlib import Path

logger = logging.getLogger(__name__)


class SimpleProcessor:
    """Simple document processing that generates summaries and tags"""
    
    def __init__(self, ollama_host: str, text_model: str):
        """Initialize simple processor"""
        self.ollama_host = ollama_host
        self.text_model = text_model
        self.client = ollama.Client(host=ollama_host, timeout=60.0)
    
    def generate_summary_and_tags(self, content: str, metadata: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Generate a 1-2 sentence summary and relevant tags for a document.
        
        Returns:
            dict with 'summary' and 'tags' keys
        """
        # Check for empty content
        if not content or len(content.strip()) < 10:
            logger.warning(f"Content too short or empty. Length: {len(content) if content else 0}, Content preview: '{content[:100] if content else 'None'}'")
            return {
                'summary': 'Document too short to analyze.',
                'tags': ['processing-error'],
                'processing_failed': True
            }
        
        # Check if content indicates a processing failure
        if content.startswith('[Summary generation failed') or content.startswith('[Processing failed'):
            logger.error(f"Processing failure detected: {content[:200]}")
            return {
                'summary': 'Image processing failed.',
                'tags': ['processing-error'],
                'processing_failed': True
            }
        
        try:
            # Build context from metadata
            context = ""
            if metadata:
                doc_type = metadata.get('type', 'document')
                if doc_type == 'email':
                    context = f"This is an email"
                    if metadata.get('subject'):
                        context += f" with subject: {metadata['subject']}"
                    if metadata.get('from'):
                        from_info = metadata['from']
                        if isinstance(from_info, dict):
                            sender = from_info.get('name') or from_info.get('email', '')
                            if sender:
                                context += f" from {sender}"
                    if metadata.get('date'):
                        context += f" dated {metadata['date']}"
                    context += ".\n\n"
            
            # Truncate long content
            max_length = 6000
            if len(content) > max_length:
                content = content[:max_length] + "\n[... content truncated ...]"
            
            prompt = f"""{context}Analyze the following document and provide:
1. Document type - classify the content as one of: email, imessage, article, memo, legal-document, chat, notes, report, letter, or generic-document
2. A concise 1-2 sentence summary of the main topic and purpose
3. A list of 3-8 relevant tags/keywords that categorize this document

Tags should be single words or short phrases (2-3 words max) that describe:
- Topic/subject matter
- Key entities (people, organizations, locations)
- Themes or categories
- Time period (if relevant)

Do NOT include the document type or generic terms like "email" or "document" in your tags.

Document:
{content}

Respond in this exact format:
TYPE: [document type from the list above]
SUMMARY: [your 1-2 sentence summary here]
TAGS: tag1, tag2, tag3, tag4

Response:"""
            
            response = self.client.generate(
                model=self.text_model,
                prompt=prompt,
                options={
                    'temperature': 0.3,
                    'top_p': 0.9,
                }
            )
            
            result = response['response'].strip()
            
            # Parse the response
            document_type = None
            summary = ""
            tags = []
            
            lines = result.split('\n')
            for line in lines:
                line = line.strip()
                if line.startswith('TYPE:'):
                    document_type = line.replace('TYPE:', '').strip().lower()
                elif line.startswith('SUMMARY:'):
                    summary = line.replace('SUMMARY:', '').strip()
                elif line.startswith('TAGS:'):
                    tags_str = line.replace('TAGS:', '').strip()
                    # Split by comma and clean up
                    tags = [tag.strip().lower() for tag in tags_str.split(',') if tag.strip()]
                    # Remove any extra whitespace and limit length
                    tags = [tag for tag in tags if len(tag) > 0 and len(tag) < 30][:15]
            
            # Fallback if parsing failed
            if not summary:
                # Try to extract first few sentences
                sentences = result.split('.')
                summary = '. '.join(sentences[:2]).strip()
                if summary and not summary.endswith('.'):
                    summary += '.'
            
            if not tags:
                # Try to find any comma-separated words in the response
                for line in lines:
                    if ',' in line and not line.startswith('SUMMARY') and not line.startswith('TYPE'):
                        potential_tags = [t.strip().lower() for t in line.split(',')]
                        tags = [t for t in potential_tags if len(t) > 0 and len(t) < 30][:10]
                        break
            
            # Filter out generic document type tags
            excluded_tags = {'email', 'document', 'text', 'file', 'doc', 'message', 'imessage', 
                           'article', 'memo', 'legal-document', 'chat', 'notes', 'report', 'letter'}
            tags = [tag for tag in tags if tag not in excluded_tags]
            
            # Validate document type
            valid_types = {'email', 'imessage', 'article', 'memo', 'legal-document', 
                          'chat', 'notes', 'report', 'letter', 'generic-document'}
            if not document_type or document_type not in valid_types:
                # Try to infer from metadata or default
                if metadata and metadata.get('type') == 'email':
                    document_type = 'email'
                else:
                    document_type = 'generic-document'
            
            # Ensure we have at least something
            if not summary:
                summary = "Document processed successfully."
            
            if not tags:
                tags = ['uncategorized']
            
            logger.info(f"Classified as '{document_type}', generated summary ({len(summary)} chars) and {len(tags)} tags")
            
            return {
                'document_type': document_type,
                'summary': summary,
                'tags': tags
            }
        
        except Exception as e:
            logger.error(f"Error generating summary and tags: {e}")
            return {
                'document_type': 'generic-document',
                'summary': f"[Processing failed: {str(e)}]",
                'tags': ['error']
            }
    
    def process_document_simple(self, content: str, file_path: str, 
                               metadata: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Process a document with the simple flow.
        
        Returns:
            dict with file info, summary, and tags
        """
        result = self.generate_summary_and_tags(content, metadata)
        
        path_obj = Path(file_path)
        
        return {
            'file_path': str(file_path),
            'file_name': path_obj.name,
            'summary': result['summary'],
            'tags': result['tags'],
            'metadata': metadata or {}
        }

