import re
import email
from email import policy
from email.parser import BytesParser
from pathlib import Path
from typing import Dict, Any, Optional, List
from datetime import datetime
from dateutil import parser as date_parser
import logging

logger = logging.getLogger(__name__)


class TextProcessor:
    """Processes text files and emails to extract content and metadata"""
    
    def __init__(self):
        """Initialize text processor"""
        self.supported_extensions = ['.txt', '.eml', '.msg', '.text']
    
    def can_process(self, file_path: Path) -> bool:
        """Check if file can be processed by this processor"""
        return file_path.suffix.lower() in self.supported_extensions
    
    def process_file(self, file_path: Path) -> Dict[str, Any]:
        """Process a text file and extract content and metadata"""
        try:
            file_type = self._detect_file_type(file_path)
            
            if file_type == 'email':
                return self._process_email(file_path)
            else:
                return self._process_text(file_path)
        
        except Exception as e:
            logger.error(f"Error processing file {file_path}: {e}")
            raise
    
    def _detect_file_type(self, file_path: Path) -> str:
        """Detect if file is email or plain text"""
        if file_path.suffix.lower() in ['.eml', '.msg']:
            return 'email'
        
        # Try to detect email format in .txt files
        try:
            with open(file_path, 'rb') as f:
                first_bytes = f.read(1024)
                first_text = first_bytes.decode('utf-8', errors='ignore')
                
                # Look for email headers
                if any(header in first_text for header in ['From:', 'To:', 'Subject:', 'Date:']):
                    return 'email'
        except Exception as e:
            logger.debug(f"Could not detect email format: {e}")
        
        return 'text'
    
    def _process_email(self, file_path: Path) -> Dict[str, Any]:
        """Process an email file (.eml or .msg)"""
        try:
            with open(file_path, 'rb') as f:
                msg = BytesParser(policy=policy.default).parse(f)
            
            # Extract headers
            from_addr = self._parse_email_address(msg.get('From', ''))
            to_addrs = self._parse_email_addresses(msg.get('To', ''))
            cc_addrs = self._parse_email_addresses(msg.get('Cc', ''))
            bcc_addrs = self._parse_email_addresses(msg.get('Bcc', ''))
            subject = msg.get('Subject', '')
            date_str = msg.get('Date', '')
            message_id = msg.get('Message-ID', '')
            
            # Parse date
            email_date = None
            if date_str:
                try:
                    email_date = date_parser.parse(date_str).isoformat()
                except Exception as e:
                    logger.warning(f"Could not parse date '{date_str}': {e}")
            
            # Extract body
            body = self._extract_email_body(msg)
            
            # Extract attachments info
            attachments = self._extract_attachment_info(msg)
            
            result = {
                'content': body,
                'type': 'email',
                'metadata': {
                    'from': from_addr,
                    'to': to_addrs,
                    'cc': cc_addrs,
                    'bcc': bcc_addrs,
                    'subject': subject,
                    'date': email_date,
                    'message_id': message_id,
                    'attachments': attachments,
                    'has_attachments': len(attachments) > 0,
                    'preview': body[:500] if body else ''  # First 500 chars for quick preview
                }
            }
            
            logger.info(f"Processed email: {subject[:50]}...")
            return result
        
        except Exception as e:
            logger.error(f"Error processing email {file_path}: {e}")
            raise
    
    def _process_text(self, file_path: Path) -> Dict[str, Any]:
        """Process a plain text file"""
        try:
            # Try different encodings
            encodings = ['utf-8', 'latin-1', 'cp1252', 'iso-8859-1']
            content = None
            encoding_used = None
            
            for encoding in encodings:
                try:
                    with open(file_path, 'r', encoding=encoding) as f:
                        content = f.read()
                    encoding_used = encoding
                    break
                except UnicodeDecodeError:
                    continue
            
            if content is None:
                raise ValueError("Could not decode file with any supported encoding")
            
            # Extract basic metadata
            lines = content.split('\n')
            word_count = len(content.split())
            char_count = len(content)
            
            # Try to extract dates from content
            dates = self._extract_dates_from_text(content)
            
            result = {
                'content': content,
                'type': 'text',
                'metadata': {
                    'encoding': encoding_used,
                    'line_count': len(lines),
                    'word_count': word_count,
                    'char_count': char_count,
                    'dates_found': dates[:10],  # Limit to first 10 dates
                    'preview': content[:500]  # First 500 chars for quick preview
                }
            }
            
            logger.info(f"Processed text file: {file_path.name} ({word_count} words)")
            return result
        
        except Exception as e:
            logger.error(f"Error processing text file {file_path}: {e}")
            raise
    
    def _parse_email_address(self, addr_str: str) -> Dict[str, str]:
        """Parse an email address string into name and email"""
        if not addr_str:
            return {'name': '', 'email': ''}
        
        # Use email.utils to parse
        from email.utils import parseaddr
        name, email_addr = parseaddr(addr_str)
        
        return {
            'name': name.strip(),
            'email': email_addr.strip()
        }
    
    def _parse_email_addresses(self, addr_str: str) -> List[Dict[str, str]]:
        """Parse multiple email addresses"""
        if not addr_str:
            return []
        
        from email.utils import getaddresses
        addresses = getaddresses([addr_str])
        
        return [
            {'name': name.strip(), 'email': email_addr.strip()}
            for name, email_addr in addresses
            if email_addr
        ]
    
    def _extract_email_body(self, msg) -> str:
        """Extract body text from email message"""
        body = ""
        
        if msg.is_multipart():
            for part in msg.walk():
                content_type = part.get_content_type()
                content_disposition = str(part.get("Content-Disposition", ""))
                
                # Skip attachments
                if "attachment" in content_disposition:
                    continue
                
                # Get text content
                if content_type == "text/plain":
                    try:
                        body += part.get_content()
                    except Exception as e:
                        logger.warning(f"Could not extract text part: {e}")
                elif content_type == "text/html" and not body:
                    # Use HTML as fallback if no plain text
                    try:
                        html_content = part.get_content()
                        body += self._html_to_text(html_content)
                    except Exception as e:
                        logger.warning(f"Could not extract HTML part: {e}")
        else:
            # Not multipart
            content_type = msg.get_content_type()
            if content_type == "text/plain":
                body = msg.get_content()
            elif content_type == "text/html":
                body = self._html_to_text(msg.get_content())
        
        return body.strip()
    
    def _html_to_text(self, html: str) -> str:
        """Convert HTML to plain text"""
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, 'lxml')
            return soup.get_text(separator='\n', strip=True)
        except Exception as e:
            logger.warning(f"Could not parse HTML: {e}")
            # Fallback: simple tag removal
            return re.sub(r'<[^>]+>', '', html)
    
    def _extract_attachment_info(self, msg) -> List[Dict[str, str]]:
        """Extract information about attachments"""
        attachments = []
        
        if msg.is_multipart():
            for part in msg.walk():
                content_disposition = str(part.get("Content-Disposition", ""))
                
                if "attachment" in content_disposition:
                    filename = part.get_filename()
                    content_type = part.get_content_type()
                    
                    if filename:
                        attachments.append({
                            'filename': filename,
                            'content_type': content_type
                        })
        
        return attachments
    
    def _extract_dates_from_text(self, text: str) -> List[str]:
        """Extract dates from text content"""
        dates = []
        
        # Common date patterns
        patterns = [
            r'\d{1,2}/\d{1,2}/\d{4}',  # MM/DD/YYYY or DD/MM/YYYY
            r'\d{4}-\d{2}-\d{2}',       # YYYY-MM-DD
            r'\d{1,2}-\d{1,2}-\d{4}',  # MM-DD-YYYY or DD-MM-YYYY
            r'\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{1,2},? \d{4}\b',  # Month DD, YYYY
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            for match in matches:
                try:
                    # Try to parse and normalize the date
                    parsed_date = date_parser.parse(match, fuzzy=True)
                    dates.append(parsed_date.isoformat())
                except Exception:
                    # If parsing fails, just store the raw string
                    dates.append(match)
        
        # Remove duplicates while preserving order
        seen = set()
        unique_dates = []
        for date in dates:
            if date not in seen:
                seen.add(date)
                unique_dates.append(date)
        
        return unique_dates
    
    def extract_structured_content(self, content: str) -> Dict[str, List[str]]:
        """Extract structured content like phone numbers, URLs, emails"""
        result = {
            'phone_numbers': [],
            'urls': [],
            'email_addresses': [],
            'dates': []
        }
        
        # Phone numbers (US format)
        phone_pattern = r'\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b'
        result['phone_numbers'] = re.findall(phone_pattern, content)
        
        # URLs
        url_pattern = r'https?://[^\s<>"{}|\\^`\[\]]+'
        result['urls'] = re.findall(url_pattern, content)
        
        # Email addresses
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        result['email_addresses'] = re.findall(email_pattern, content)
        
        # Dates
        result['dates'] = self._extract_dates_from_text(content)
        
        return result

