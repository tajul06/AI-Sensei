"""
Embedding Service
Handles text embedding operations using various embedding models.
Supports both sync and async operations.
"""

import asyncio
from typing import List
from datetime import datetime

from langchain_huggingface import HuggingFaceEndpointEmbeddings

from config.settings import HF_TOKEN
from config.models import HF_EMBEDDING_MODEL
from logger import logger


# Global embedding model instance (singleton pattern)
_embed_model = None


def get_embedding_model():
    """
    Get or initialize the embedding model (singleton).
    
    Returns:
        Embedding model instance
    """
    global _embed_model
    
    if _embed_model is not None:
        return _embed_model
    
    logger.info("[EMBEDDING] Initializing HuggingFace embedding model...")
    _embed_model = HuggingFaceEndpointEmbeddings(
        model=HF_EMBEDDING_MODEL,
        task="feature-extraction",
        huggingfacehub_api_token=HF_TOKEN,
    )
    logger.info(f"[EMBEDDING] Model ready: {HF_EMBEDDING_MODEL}")
    
    return _embed_model


async def create_embeddings_async(texts: List[str]) -> List[List[float]]:
    """
    Create embeddings for a list of texts asynchronously.
    
    Args:
        texts: List of text strings to embed
        
    Returns:
        List of embedding vectors
    """
    embed_model = get_embedding_model()
    
    logger.info(f"[EMBEDDING] Creating embeddings for {len(texts)} texts...")
    logger.info(f"[EMBEDDING] ⏳ This may take several minutes for large batches...")
    
    embed_start = datetime.now()
    
    # Run the blocking call in a thread pool to avoid blocking the event loop
    embeddings = await asyncio.to_thread(embed_model.embed_documents, texts)
    
    embed_time = (datetime.now() - embed_start).total_seconds()
    logger.info(f"[EMBEDDING] ✅ Created {len(embeddings)} embeddings in {embed_time:.2f}s")
    
    return embeddings


def create_embeddings(texts: List[str]) -> List[List[float]]:
    """
    Create embeddings for a list of texts (synchronous version).
    
    Args:
        texts: List of text strings to embed
        
    Returns:
        List of embedding vectors
    """
    embed_model = get_embedding_model()
    
    logger.info(f"[EMBEDDING] Creating embeddings for {len(texts)} texts...")
    logger.info(f"[EMBEDDING] ⏳ This may take several minutes for large batches...")
    
    embed_start = datetime.now()
    embeddings = embed_model.embed_documents(texts)
    embed_time = (datetime.now() - embed_start).total_seconds()
    
    logger.info(f"[EMBEDDING] ✅ Created {len(embeddings)} embeddings in {embed_time:.2f}s")
    
    return embeddings


async def create_query_embedding_async(query: str) -> List[float]:
    """
    Create embedding for a single query text asynchronously.
    
    Args:
        query: Query text to embed
        
    Returns:
        Embedding vector
    """
    embed_model = get_embedding_model()
    
    logger.info(f"[EMBEDDING] Creating query embedding...")
    
    embed_start = datetime.now()
    
    # Run the blocking call in a thread pool
    embedding = await asyncio.to_thread(embed_model.embed_query, query)
    
    embed_time = (datetime.now() - embed_start).total_seconds()
    logger.info(f"[EMBEDDING] ✅ Query embedding created in {embed_time:.2f}s")
    
    return embedding


def create_query_embedding(query: str) -> List[float]:
    """
    Create embedding for a single query text (synchronous version).
    
    Args:
        query: Query text to embed
        
    Returns:
        Embedding vector
    """
    embed_model = get_embedding_model()
    
    logger.info(f"[EMBEDDING] Creating query embedding...")
    
    embed_start = datetime.now()
    embedding = embed_model.embed_query(query)
    embed_time = (datetime.now() - embed_start).total_seconds()
    
    logger.info(f"[EMBEDDING] ✅ Query embedding created in {embed_time:.2f}s")
    
    return embedding
