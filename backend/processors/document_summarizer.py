import logging
import ollama
from typing import Dict, Any

logger = logging.getLogger(__name__)


class DocumentSummarizer:
    """Generate summaries for documents using LLM"""
    
    def __init__(self, ollama_host: str, text_model: str):
        """Initialize document summarizer"""
        self.ollama_host = ollama_host
        self.text_model = text_model
        self.client = ollama.Client(host=ollama_host, timeout=60.0)  # 1 minute timeout
    
    def generate_summary(self, content: str, metadata: Dict[str, Any] = None, 
                        max_words: int = 100) -> str:
        """Generate a concise summary of document content"""
        
        if not content or len(content.strip()) < 50:
            return "Document too short to summarize."
        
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
            
            prompt = f"""{context}Provide a concise summary of the following document in approximately {max_words} words.
Focus on:
1. Main topic or purpose
2. Key points or findings
3. Important people, organizations, or events mentioned
4. Any significant dates or actions

Document:
{content}

Summary (approximately {max_words} words):"""
            
            response = self.client.generate(
                model=self.text_model,
                prompt=prompt,
                options={
                    'temperature': 0.3,
                    'top_p': 0.9,
                }
            )
            
            summary = response['response'].strip()
            
            # Limit summary length
            words = summary.split()
            if len(words) > max_words * 1.5:
                summary = ' '.join(words[:int(max_words * 1.5)]) + '...'
            
            logger.info(f"Generated summary ({len(summary)} chars)")
            return summary
        
        except Exception as e:
            logger.error(f"Error generating summary: {e}")
            return f"[Summary generation failed: {str(e)}]"
    
    def generate_brief_summary(self, content: str, metadata: Dict[str, Any] = None) -> str:
        """Generate a very brief summary (1-2 sentences)"""
        return self.generate_summary(content, metadata, max_words=30)
    
    def generate_detailed_summary(self, content: str, metadata: Dict[str, Any] = None) -> str:
        """Generate a detailed summary"""
        return self.generate_summary(content, metadata, max_words=200)

