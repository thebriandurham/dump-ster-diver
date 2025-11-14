import json
import os
from typing import Dict, List, Set, Optional
from pathlib import Path
from datetime import datetime
import logging
import hashlib

logger = logging.getLogger(__name__)


class StateManager:
    """Manages processing state for resume capability"""
    
    def __init__(self, state_file: Path):
        """Initialize state manager"""
        self.state_file = state_file
        self.state = self._load_state()
    
    def _load_state(self) -> Dict:
        """Load state from file"""
        if self.state_file.exists():
            try:
                with open(self.state_file, 'r') as f:
                    state = json.load(f)
                    logger.info(f"Loaded state: {len(state.get('processed_files', {}))} processed files")
                    return state
            except Exception as e:
                logger.error(f"Failed to load state file: {e}")
                return self._create_empty_state()
        else:
            logger.info("No existing state file, starting fresh")
            return self._create_empty_state()
    
    def _create_empty_state(self) -> Dict:
        """Create empty state structure"""
        return {
            'processed_files': {},  # {file_path: {status, timestamp, hash, error}}
            'processing_stats': {
                'total_files': 0,
                'completed': 0,
                'failed': 0,
                'skipped': 0,
                'start_time': None,
                'end_time': None,
                'total_duration': 0
            },
            'entity_cache': {},  # Cache for entity deduplication
            'last_update': None
        }
    
    def _save_state(self):
        """Save state to file"""
        try:
            self.state['last_update'] = datetime.utcnow().isoformat()
            
            # Create backup if state file exists
            if self.state_file.exists():
                backup_file = self.state_file.with_suffix('.json.bak')
                self.state_file.rename(backup_file)
            
            # Write new state
            with open(self.state_file, 'w') as f:
                json.dump(self.state, f, indent=2)
            
            # Remove backup on success
            backup_file = self.state_file.with_suffix('.json.bak')
            if backup_file.exists():
                backup_file.unlink()
            
            logger.debug("State saved successfully")
        except Exception as e:
            logger.error(f"Failed to save state: {e}")
            # Restore backup if it exists
            backup_file = self.state_file.with_suffix('.json.bak')
            if backup_file.exists():
                backup_file.rename(self.state_file)
    
    def get_file_hash(self, file_path: Path) -> str:
        """Calculate SHA256 hash of a file"""
        sha256_hash = hashlib.sha256()
        try:
            with open(file_path, "rb") as f:
                for byte_block in iter(lambda: f.read(4096), b""):
                    sha256_hash.update(byte_block)
            return sha256_hash.hexdigest()
        except Exception as e:
            logger.error(f"Failed to hash file {file_path}: {e}")
            return ""
    
    def is_file_processed(self, file_path: str) -> bool:
        """Check if a file has been successfully processed"""
        return (file_path in self.state['processed_files'] and 
                self.state['processed_files'][file_path]['status'] == 'completed')
    
    def should_reprocess_file(self, file_path: Path) -> bool:
        """Check if a file should be reprocessed (hash changed, previously failed, or stuck in processing)"""
        file_path_str = str(file_path)
        
        if file_path_str not in self.state['processed_files']:
            return True
        
        file_info = self.state['processed_files'][file_path_str]
        
        # Reprocess if previously failed
        if file_info['status'] == 'failed':
            return True
        
        # Reprocess if stuck in 'processing' state (interrupted processing)
        if file_info['status'] == 'processing':
            logger.info(f"File stuck in processing state, will reprocess: {file_path.name}")
            return True
        
        # Reprocess if hash changed (file was modified)
        current_hash = self.get_file_hash(file_path)
        if current_hash != file_info.get('hash', ''):
            logger.info(f"File hash changed, will reprocess: {file_path.name}")
            return True
        
        return False
    
    def mark_file_processing(self, file_path: str, file_hash: str):
        """Mark a file as currently being processed"""
        self.state['processed_files'][file_path] = {
            'status': 'processing',
            'timestamp': datetime.utcnow().isoformat(),
            'hash': file_hash,
            'error': None
        }
        self._save_state()
    
    def mark_file_completed(self, file_path: str, duration: float, entity_count: int = 0):
        """Mark a file as successfully processed"""
        if file_path in self.state['processed_files']:
            self.state['processed_files'][file_path]['status'] = 'completed'
            self.state['processed_files'][file_path]['completion_time'] = datetime.utcnow().isoformat()
            self.state['processed_files'][file_path]['duration'] = duration
            self.state['processed_files'][file_path]['entity_count'] = entity_count
            
            self.state['processing_stats']['completed'] += 1
            self.state['processing_stats']['total_duration'] += duration
            
            self._save_state()
            logger.info(f"Marked file completed: {file_path}")
    
    def mark_file_failed(self, file_path: str, error: str):
        """Mark a file as failed processing"""
        if file_path in self.state['processed_files']:
            self.state['processed_files'][file_path]['status'] = 'failed'
            self.state['processed_files'][file_path]['error'] = error
            self.state['processed_files'][file_path]['error_time'] = datetime.utcnow().isoformat()
            
            self.state['processing_stats']['failed'] += 1
            
            self._save_state()
            logger.warning(f"Marked file failed: {file_path} - {error}")
    
    def mark_file_skipped(self, file_path: str, reason: str):
        """Mark a file as skipped"""
        self.state['processed_files'][file_path] = {
            'status': 'skipped',
            'timestamp': datetime.utcnow().isoformat(),
            'reason': reason
        }
        
        self.state['processing_stats']['skipped'] += 1
        self._save_state()
    
    def get_unprocessed_files(self, all_files: List[Path]) -> List[Path]:
        """Get list of files that need processing"""
        unprocessed = []
        for file_path in all_files:
            if self.should_reprocess_file(file_path):
                unprocessed.append(file_path)
        return unprocessed
    
    def start_processing_session(self, total_files: int):
        """Mark the start of a processing session"""
        self.state['processing_stats']['total_files'] = total_files
        self.state['processing_stats']['start_time'] = datetime.utcnow().isoformat()
        self.state['processing_stats']['end_time'] = None
        self._save_state()
    
    def end_processing_session(self):
        """Mark the end of a processing session"""
        self.state['processing_stats']['end_time'] = datetime.utcnow().isoformat()
        self._save_state()
    
    def get_processing_stats(self) -> Dict:
        """Get current processing statistics"""
        stats = self.state['processing_stats'].copy()
        
        # Calculate progress percentage
        if stats['total_files'] > 0:
            processed = stats['completed'] + stats['failed'] + stats['skipped']
            stats['progress_percentage'] = (processed / stats['total_files']) * 100
        else:
            stats['progress_percentage'] = 0
        
        # Calculate average processing time
        if stats['completed'] > 0:
            stats['avg_duration'] = stats['total_duration'] / stats['completed']
            stats['average_time'] = stats['avg_duration']  # Alias for frontend compatibility
        else:
            stats['avg_duration'] = 0
            stats['average_time'] = 0
        
        # Calculate ETA
        if stats['completed'] > 0 and stats['total_files'] > 0:
            remaining = stats['total_files'] - (stats['completed'] + stats['failed'] + stats['skipped'])
            stats['eta_seconds'] = remaining * stats['avg_duration']
        else:
            stats['eta_seconds'] = 0
        
        return stats
    
    def get_failed_files(self) -> List[Dict]:
        """Get list of files that failed processing"""
        failed = []
        for file_path, info in self.state['processed_files'].items():
            if info['status'] == 'failed':
                failed.append({
                    'file_path': file_path,
                    'error': info.get('error', 'Unknown error'),
                    'timestamp': info.get('error_time', info.get('timestamp'))
                })
        return failed
    
    def reset_failed_files(self):
        """Reset failed files to allow reprocessing"""
        # Collect failed file paths first (avoid modifying dict during iteration)
        failed_paths = [
            file_path for file_path, info in self.state['processed_files'].items()
            if info['status'] == 'failed'
        ]
        
        # Now delete them
        for file_path in failed_paths:
            del self.state['processed_files'][file_path]
        
        count = len(failed_paths)
        if count > 0:
            self.state['processing_stats']['failed'] = 0
            self._save_state()
            logger.info(f"Reset {count} failed files")
        
        return count
    
    def reset_all(self):
        """Reset all state (fresh start)"""
        self.state = self._create_empty_state()
        self._save_state()
        logger.info("State reset to empty")
    
    # Entity cache for deduplication
    def cache_entity(self, name: str, entity_type: str, canonical_name: str):
        """Cache an entity name mapping for deduplication"""
        cache_key = f"{entity_type}:{name.lower()}"
        self.state['entity_cache'][cache_key] = canonical_name
    
    def get_cached_entity(self, name: str, entity_type: str) -> Optional[str]:
        """Get cached canonical name for an entity"""
        cache_key = f"{entity_type}:{name.lower()}"
        return self.state['entity_cache'].get(cache_key)
    
    def get_current_file(self) -> Optional[str]:
        """Get the file currently being processed"""
        for file_path, info in self.state['processed_files'].items():
            if info['status'] == 'processing':
                return file_path
        return None
    
    def export_state(self, output_file: Path):
        """Export state to a file"""
        try:
            with open(output_file, 'w') as f:
                json.dump(self.state, f, indent=2)
            logger.info(f"State exported to {output_file}")
        except Exception as e:
            logger.error(f"Failed to export state: {e}")

