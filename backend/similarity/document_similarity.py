import numpy as np
from pathlib import Path
from typing import List, Dict, Tuple, Any
import logging
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity
import pickle

logger = logging.getLogger(__name__)


class DocumentSimilarity:
    """Calculate document similarity using embeddings"""
    
    def __init__(self, model_name: str = 'all-MiniLM-L6-v2', cache_dir: str = '/app/cache'):
        """Initialize document similarity calculator"""
        try:
            self.model = SentenceTransformer(model_name, cache_folder=cache_dir)
            logger.info(f"Loaded embedding model: {model_name}")
        except Exception as e:
            logger.error(f"Failed to load embedding model: {e}")
            raise
        
        # Cache for embeddings
        self.embedding_cache = {}
    
    def compute_embedding(self, text: str) -> np.ndarray:
        """Compute embedding for a text document"""
        if not text or len(text.strip()) < 10:
            logger.warning("Text too short for embedding")
            return np.zeros(384)  # Default embedding size for MiniLM
        
        try:
            # Truncate very long texts
            max_length = 8000
            if len(text) > max_length:
                text = text[:max_length]
            
            embedding = self.model.encode(text, convert_to_numpy=True)
            return embedding
        
        except Exception as e:
            logger.error(f"Error computing embedding: {e}")
            return np.zeros(384)
    
    def compute_batch_embeddings(self, texts: List[str], 
                                 batch_size: int = 32) -> List[np.ndarray]:
        """Compute embeddings for multiple documents"""
        if not texts:
            return []
        
        try:
            # Filter out very short texts
            valid_texts = []
            valid_indices = []
            for i, text in enumerate(texts):
                if text and len(text.strip()) >= 10:
                    valid_texts.append(text[:8000])  # Truncate
                    valid_indices.append(i)
            
            if not valid_texts:
                logger.warning("No valid texts for embedding")
                return [np.zeros(384) for _ in texts]
            
            # Compute embeddings in batches
            embeddings = self.model.encode(
                valid_texts,
                batch_size=batch_size,
                show_progress_bar=False,
                convert_to_numpy=True
            )
            
            # Fill in results (including zeros for invalid texts)
            result = []
            valid_idx = 0
            for i in range(len(texts)):
                if i in valid_indices:
                    result.append(embeddings[valid_idx])
                    valid_idx += 1
                else:
                    result.append(np.zeros(384))
            
            return result
        
        except Exception as e:
            logger.error(f"Error computing batch embeddings: {e}")
            return [np.zeros(384) for _ in texts]
    
    def calculate_similarity(self, embedding1: np.ndarray, 
                           embedding2: np.ndarray) -> float:
        """Calculate cosine similarity between two embeddings"""
        try:
            # Reshape for sklearn
            emb1 = embedding1.reshape(1, -1)
            emb2 = embedding2.reshape(1, -1)
            
            similarity = cosine_similarity(emb1, emb2)[0][0]
            return float(similarity)
        
        except Exception as e:
            logger.error(f"Error calculating similarity: {e}")
            return 0.0
    
    def find_similar_documents(self, query_embedding: np.ndarray,
                              document_embeddings: List[Tuple[str, np.ndarray]],
                              threshold: float = 0.7,
                              top_k: int = 10) -> List[Tuple[str, float]]:
        """Find documents similar to query embedding"""
        similarities = []
        
        for doc_id, doc_embedding in document_embeddings:
            similarity = self.calculate_similarity(query_embedding, doc_embedding)
            if similarity >= threshold:
                similarities.append((doc_id, similarity))
        
        # Sort by similarity (descending)
        similarities.sort(key=lambda x: x[1], reverse=True)
        
        return similarities[:top_k]
    
    def compute_similarity_matrix(self, embeddings: List[np.ndarray]) -> np.ndarray:
        """Compute pairwise similarity matrix for all embeddings"""
        try:
            embeddings_array = np.array(embeddings)
            similarity_matrix = cosine_similarity(embeddings_array)
            return similarity_matrix
        
        except Exception as e:
            logger.error(f"Error computing similarity matrix: {e}")
            return np.zeros((len(embeddings), len(embeddings)))
    
    def find_all_similar_pairs(self, document_embeddings: List[Tuple[str, np.ndarray]],
                              threshold: float = 0.7) -> List[Tuple[str, str, float]]:
        """Find all pairs of similar documents"""
        similar_pairs = []
        n = len(document_embeddings)
        
        for i in range(n):
            doc1_id, emb1 = document_embeddings[i]
            
            for j in range(i + 1, n):
                doc2_id, emb2 = document_embeddings[j]
                
                similarity = self.calculate_similarity(emb1, emb2)
                
                if similarity >= threshold:
                    similar_pairs.append((doc1_id, doc2_id, similarity))
        
        # Sort by similarity (descending)
        similar_pairs.sort(key=lambda x: x[2], reverse=True)
        
        logger.info(f"Found {len(similar_pairs)} similar document pairs")
        return similar_pairs
    
    def cache_embedding(self, doc_id: str, embedding: np.ndarray):
        """Cache an embedding for later use"""
        self.embedding_cache[doc_id] = embedding
    
    def get_cached_embedding(self, doc_id: str) -> np.ndarray:
        """Get cached embedding"""
        return self.embedding_cache.get(doc_id)
    
    def save_embeddings(self, file_path: Path, 
                       embeddings: Dict[str, np.ndarray]):
        """Save embeddings to disk"""
        try:
            with open(file_path, 'wb') as f:
                pickle.dump(embeddings, f)
            logger.info(f"Saved {len(embeddings)} embeddings to {file_path}")
        except Exception as e:
            logger.error(f"Error saving embeddings: {e}")
    
    def load_embeddings(self, file_path: Path) -> Dict[str, np.ndarray]:
        """Load embeddings from disk"""
        try:
            with open(file_path, 'rb') as f:
                embeddings = pickle.load(f)
            logger.info(f"Loaded {len(embeddings)} embeddings from {file_path}")
            return embeddings
        except Exception as e:
            logger.error(f"Error loading embeddings: {e}")
            return {}
    
    def extract_key_content(self, text: str, max_length: int = 1000) -> str:
        """Extract key content from document for embedding"""
        # For long documents, focus on beginning and any important sections
        if len(text) <= max_length:
            return text
        
        # Take beginning
        beginning = text[:max_length // 2]
        
        # Try to find important sections (e.g., after "Summary:", "Conclusion:", etc.)
        important_markers = ['summary:', 'conclusion:', 'key points:', 'findings:']
        for marker in important_markers:
            idx = text.lower().find(marker)
            if idx != -1:
                end_idx = min(idx + max_length // 2, len(text))
                important_section = text[idx:end_idx]
                return beginning + "\n" + important_section
        
        # Fallback: take beginning and end
        ending = text[-(max_length // 2):]
        return beginning + "\n...\n" + ending
    
    def cluster_documents(self, embeddings: List[np.ndarray],
                         n_clusters: int = 5) -> List[int]:
        """Cluster documents based on embeddings"""
        try:
            from sklearn.cluster import KMeans
            
            embeddings_array = np.array(embeddings)
            
            # Adjust n_clusters if we have fewer documents
            n_clusters = min(n_clusters, len(embeddings))
            
            kmeans = KMeans(n_clusters=n_clusters, random_state=42)
            labels = kmeans.fit_predict(embeddings_array)
            
            logger.info(f"Clustered documents into {n_clusters} groups")
            return labels.tolist()
        
        except Exception as e:
            logger.error(f"Error clustering documents: {e}")
            return [0] * len(embeddings)
    
    def semantic_search(self, query: str, 
                       document_embeddings: List[Tuple[str, np.ndarray]],
                       top_k: int = 10) -> List[Tuple[str, float]]:
        """Perform semantic search using query text"""
        # Compute query embedding
        query_embedding = self.compute_embedding(query)
        
        # Find similar documents
        results = self.find_similar_documents(
            query_embedding,
            document_embeddings,
            threshold=0.0,  # No threshold, just get top_k
            top_k=top_k
        )
        
        return results

