import base64
from pathlib import Path
from typing import Dict, Any, Optional
import logging
from PIL import Image
import ollama
import time

logger = logging.getLogger(__name__)


class ImageProcessor:
    """Processes image files using Ollama vision models for OCR and description"""
    
    def __init__(self, ollama_host: str, vision_model: str):
        """Initialize image processor"""
        self.ollama_host = ollama_host
        self.vision_model = vision_model
        self.supported_extensions = ['.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.webp']
        
        # Configure Ollama client
        self.client = ollama.Client(host=ollama_host, timeout=120.0)  # 2 minute timeout for vision
    
    def can_process(self, file_path: Path) -> bool:
        """Check if file can be processed by this processor"""
        return file_path.suffix.lower() in self.supported_extensions
    
    def process_file(self, file_path: Path) -> Dict[str, Any]:
        """Process an image file - generate a summary description"""
        try:
            # Get image data (no resizing)
            image_data = self._prepare_image(file_path)
            
            # Extract image metadata
            metadata = self._extract_image_metadata(file_path)
            
            # Get a summary description of the image
            logger.info(f"Generating summary for {file_path.name} using model {self.vision_model}")
            summary = self._summarize_image(file_path, image_data)
            logger.info(f"Summary for {file_path.name}: length={len(summary)} chars")
            
            result = {
                'content': summary,
                'type': 'image',
                'metadata': {
                    **metadata,
                    'summary': summary,
                    'image_type': 'photo',  # Mark all images as photos so frontend shows image viewer
                    'needs_simple_processing': True
                }
            }
            
            logger.info(f"Processed image: {file_path.name} ({len(summary)} chars summary)")
            return result
        
        except Exception as e:
            logger.error(f"Error processing image {file_path}: {e}")
            raise
    
    def _prepare_image(self, file_path: Path) -> bytes:
        """Prepare image for processing - use original resolution for best OCR quality"""
        try:
            # For OCR accuracy, we should NOT resize images
            # Vision models work better with full resolution for text extraction
            with open(file_path, 'rb') as f:
                return f.read()
        
        except Exception as e:
            logger.error(f"Error preparing image {file_path}: {e}")
            raise
    
    def _summarize_image(self, file_path: Path, image_data: bytes) -> str:
        """Generate a concise summary of the image"""
        max_retries = 3
        retry_delay = 2  # seconds
        
        for attempt in range(max_retries):
            try:
                prompt = """Provide a concise 2-3 sentence summary of this image.

Focus on:
- What type of document or image this is
- The main content, subject matter, or key information visible
- Any notable elements (text headers, logos, diagrams, people, etc.)

Keep your response factual and under 150 words."""
                
                response = self.client.generate(
                    model=self.vision_model,
                    prompt=prompt,
                    images=[image_data],
                    options={
                        'temperature': 0.3,
                    }
                )
                
                summary = response['response'].strip()
                
                if summary and len(summary) > 10:
                    logger.info(f"Successfully generated summary for {file_path.name}")
                    return summary
                else:
                    logger.warning(f"Summary too short for {file_path.name}: '{summary}'")
                    return "Image processed but no description could be generated."
            
            except Exception as e:
                if attempt < max_retries - 1:
                    logger.warning(f"Error summarizing image {file_path} (attempt {attempt+1}/{max_retries}): {e}. Retrying in {retry_delay}s...")
                    time.sleep(retry_delay)
                    retry_delay *= 2
                else:
                    logger.error(f"Error summarizing image {file_path} after {max_retries} attempts: {e}")
                    return f"[Summary generation failed: {str(e)}]"
    
    def _classify_image_OLD(self, file_path: Path, image_data: bytes) -> str:
        """Classify image as scanned document or actual photo"""
        max_retries = 3
        retry_delay = 2  # seconds
        
        for attempt in range(max_retries):
            try:
                prompt = """Is this a scanned document/text/email/letter or an actual photo/diagram/image?

Classify as:
- "scanned-document" if it contains primarily text, handwriting, or appears to be a scanned/photographed document, email, memo, letter, form, or any text-based content
- "photo" if it's an actual photograph, diagram, chart, illustration, or non-text visual content

Respond with ONLY one word: either "scanned-document" or "photo" """
                
                response = self.client.generate(
                    model=self.vision_model,
                    prompt=prompt,
                    images=[image_data],
                    options={
                        'temperature': 0.1,
                    }
                )
                
                classification = response['response'].strip().lower()
                
                # Parse response to get classification
                if 'scanned-document' in classification or 'scanned' in classification or 'document' in classification:
                    return 'scanned-document'
                elif 'photo' in classification:
                    return 'photo'
                else:
                    # Default to scanned-document if unclear
                    logger.warning(f"Unclear classification for {file_path}: {classification}, defaulting to scanned-document")
                    return 'scanned-document'
            
            except Exception as e:
                if attempt < max_retries - 1:
                    logger.warning(f"Error classifying image {file_path} (attempt {attempt+1}/{max_retries}): {e}. Retrying in {retry_delay}s...")
                    time.sleep(retry_delay)
                    retry_delay *= 2  # Exponential backoff
                else:
                    logger.error(f"Error classifying image {file_path} after {max_retries} attempts: {e}")
                    # Default to scanned-document on error
                    return 'scanned-document'
    
    def _transcribe_image(self, file_path: Path, image_data: bytes) -> str:
        """Use Ollama vision model to transcribe text from image (OCR)"""
        max_retries = 3
        retry_delay = 2  # seconds
        
        for attempt in range(max_retries):
            try:
                prompt = """Please transcribe all visible text from this image.
If this appears to be a scanned document, extract all text exactly as it appears.
Include any headers, dates, names, addresses, or other important information.
If there is no readable text, respond with '[No text detected]'.
Provide only the transcribed text without any commentary."""
                
                response = self.client.generate(
                    model=self.vision_model,
                    prompt=prompt,
                    images=[image_data],
                    options={
                        'temperature': 0.1,  # Low temperature for accuracy
                    }
                )
                
                transcription = response['response'].strip()
                
                # Log the raw transcription response for debugging
                logger.info(f"Raw transcription response for {file_path.name}: '{transcription[:500]}'")
                
                # Clean up the transcription
                if '[No text detected]' in transcription.lower() or 'no text' in transcription.lower():
                    logger.info(f"Transcription marked as 'no text detected' for {file_path.name}")
                    return ""
                
                if not transcription or len(transcription) == 0:
                    logger.warning(f"Empty transcription returned for {file_path.name}")
                    return ""
                
                logger.info(f"Successfully transcribed {file_path.name}: {len(transcription)} chars")
                return transcription
            
            except Exception as e:
                if attempt < max_retries - 1:
                    logger.warning(f"Error transcribing image {file_path} (attempt {attempt+1}/{max_retries}): {e}. Retrying in {retry_delay}s...")
                    time.sleep(retry_delay)
                    retry_delay *= 2  # Exponential backoff
                else:
                    logger.error(f"Error transcribing image {file_path} after {max_retries} attempts: {e}")
                    import traceback
                    logger.error(f"Traceback: {traceback.format_exc()}")
                    # Return error message on final failure
                    return f"[Transcription failed after {max_retries} attempts: {str(e)}]"
    
    def _describe_image(self, file_path: Path, image_data: bytes) -> str:
        """Use Ollama vision model to describe the image content"""
        max_retries = 3
        retry_delay = 2  # seconds
        
        for attempt in range(max_retries):
            try:
                prompt = """Analyze this image and provide a concise description.
Focus on:
1. Type of document (letter, memo, form, photo, etc.)
2. Key visual elements (logos, signatures, stamps, etc.)
3. Overall layout and structure
4. Any notable features or markings
Keep the description factual and under 200 words."""
                
                response = self.client.generate(
                    model=self.vision_model,
                    prompt=prompt,
                    images=[image_data],
                    options={
                        'temperature': 0.3,
                    }
                )
                
                description = response['response'].strip()
                return description
            
            except Exception as e:
                if attempt < max_retries - 1:
                    logger.warning(f"Error describing image {file_path} (attempt {attempt+1}/{max_retries}): {e}. Retrying in {retry_delay}s...")
                    time.sleep(retry_delay)
                    retry_delay *= 2  # Exponential backoff
                else:
                    logger.error(f"Error describing image {file_path} after {max_retries} attempts: {e}")
                    return f"[Description failed after {max_retries} attempts: {str(e)}]"
    
    def _extract_image_metadata(self, file_path: Path) -> Dict[str, Any]:
        """Extract technical metadata from image"""
        try:
            with Image.open(file_path) as img:
                metadata = {
                    'format': img.format,
                    'mode': img.mode,
                    'width': img.width,
                    'height': img.height,
                    'size_pixels': img.width * img.height,
                }
                
                # Extract EXIF data if available
                exif_data = {}
                if hasattr(img, '_getexif') and img._getexif():
                    from PIL.ExifTags import TAGS
                    exif = img._getexif()
                    for tag_id, value in exif.items():
                        tag = TAGS.get(tag_id, tag_id)
                        exif_data[tag] = str(value)
                
                if exif_data:
                    metadata['exif'] = exif_data
                
                return metadata
        
        except Exception as e:
            logger.warning(f"Could not extract image metadata from {file_path}: {e}")
            return {}
    
    def batch_process_images(self, file_paths: list[Path]) -> Dict[Path, Dict[str, Any]]:
        """Process multiple images (currently sequential, could be parallelized)"""
        results = {}
        for file_path in file_paths:
            try:
                results[file_path] = self.process_file(file_path)
            except Exception as e:
                logger.error(f"Failed to process {file_path}: {e}")
                results[file_path] = {
                    'error': str(e),
                    'content': '',
                    'type': 'image',
                    'metadata': {}
                }
        return results


class PDFProcessor:
    """Processes PDF files by converting to images and using OCR"""
    
    def __init__(self, ollama_host: str, vision_model: str):
        """Initialize PDF processor"""
        self.ollama_host = ollama_host
        self.vision_model = vision_model
        self.image_processor = ImageProcessor(ollama_host, vision_model)
        self.supported_extensions = ['.pdf']
    
    def can_process(self, file_path: Path) -> bool:
        """Check if file can be processed by this processor"""
        return file_path.suffix.lower() in self.supported_extensions
    
    def process_file(self, file_path: Path) -> Dict[str, Any]:
        """Process a PDF file by converting pages to images and OCR"""
        try:
            # Note: PDF processing requires pdf2image which needs poppler
            # For now, we'll keep this as a placeholder
            # In production, you'd want to install pdf2image and poppler-utils
            
            logger.warning(f"PDF processing not fully implemented yet: {file_path.name}")
            
            return {
                'content': '[PDF processing requires pdf2image library]',
                'type': 'pdf',
                'metadata': {
                    'note': 'PDF processing not implemented in this version'
                }
            }
        
        except Exception as e:
            logger.error(f"Error processing PDF {file_path}: {e}")
            raise
    
    def _convert_pdf_to_images(self, file_path: Path) -> list:
        """Convert PDF pages to images"""
        # Placeholder - would use pdf2image here
        # from pdf2image import convert_from_path
        # images = convert_from_path(file_path)
        # return images
        pass

