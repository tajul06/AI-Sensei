"""
Clear all vectors from Pinecone index before switching to Voyage AI embeddings.
Run once: python clear_pinecone.py
"""

from pinecone import Pinecone
from config.settings import PINECONE_API_KEY, PINECONE_INDEX_NAME
from logger import logger

def clear_index():
    """Delete all vectors from the Pinecone index."""
    pc = Pinecone(api_key=PINECONE_API_KEY)
    index = pc.Index(PINECONE_INDEX_NAME)
    
    logger.info(f"[CLEAR] Fetching stats for index: {PINECONE_INDEX_NAME}")
    stats = index.describe_index_stats()
    total_vectors = stats.total_vector_count
    
    if total_vectors == 0:
        logger.info("[CLEAR] Index is already empty")
        return
    
    logger.info(f"[CLEAR] Found {total_vectors} vectors. Deleting all...")
    
    # Delete all vectors in all namespaces
    index.delete(delete_all=True)
    
    logger.info("[CLEAR] ✅ All vectors deleted. Ready for Voyage AI embeddings.")

if __name__ == "__main__":
    clear_index()
