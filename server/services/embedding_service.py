"""
Embedding Service
Handles text embedding operations using various embedding models.
Supports both sync and async operations.
"""

import asyncio
import re
from typing import List
from datetime import datetime

from config.settings import HF_TOKEN, VOYAGE_API_KEY, GOOGLE_API_KEY
from config.models import EMBEDDING_PROVIDER, HF_EMBEDDING_MODEL, VOYAGE_MODEL, GEMINI_EMBEDDING_MODEL, EMBEDDING_DIMENSION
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
    
    provider = EMBEDDING_PROVIDER.lower()
    
    if provider == "gemini":
        from langchain_google_genai import GoogleGenerativeAIEmbeddings
        logger.info("[EMBEDDING] Initializing Gemini embedding model...")
        _embed_model = GoogleGenerativeAIEmbeddings(
            model=GEMINI_EMBEDDING_MODEL,
            google_api_key=GOOGLE_API_KEY,
            output_dimensionality=EMBEDDING_DIMENSION,
        )
        logger.info(f"[EMBEDDING] Model ready: {GEMINI_EMBEDDING_MODEL}")
    elif provider == "voyage":
        from langchain_voyageai import VoyageAIEmbeddings
        logger.info("[EMBEDDING] Initializing Voyage AI embedding model...")
        _embed_model = VoyageAIEmbeddings(
            model=VOYAGE_MODEL,
            voyage_api_key=VOYAGE_API_KEY,
        )
        logger.info(f"[EMBEDDING] Model ready: {VOYAGE_MODEL}")
    elif provider == "huggingface":
        from langchain_huggingface import HuggingFaceEndpointEmbeddings
        logger.info("[EMBEDDING] Initializing HuggingFace embedding model...")
        _embed_model = HuggingFaceEndpointEmbeddings(
            model=HF_EMBEDDING_MODEL,
            task="feature-extraction",
            huggingfacehub_api_token=HF_TOKEN,
        )
        logger.info(f"[EMBEDDING] Model ready: {HF_EMBEDDING_MODEL}")
    else:
        raise ValueError(f"Unsupported embedding provider: {EMBEDDING_PROVIDER}")
    
    return _embed_model


def _is_rate_limit_error(exc: Exception) -> bool:
    """Return True if the exception represents an HTTP 429 / RESOURCE_EXHAUSTED error."""
    if getattr(exc, "code", None) == 429:
        return True
    msg = str(exc)
    return "429" in msg or "RESOURCE_EXHAUSTED" in msg


def _parse_retry_delay(exc: Exception, default: float) -> float:
    """Extract server-suggested retry delay in seconds from a 429 error message."""
    match = re.search(
        r"retryDelay['\"]?\s*:\s*['\"]?(\d+(?:\.\d+)?)s|retry in (\d+(?:\.\d+)?)s",
        str(exc),
        re.IGNORECASE,
    )
    if match:
        seconds = float(match.group(1) or match.group(2))
        return seconds + 1.0
    return default


async def _embed_batch_with_retry(
    embed_model, batch_texts: List[str], max_retries: int = 5
) -> List[List[float]]:
    """Embed a single batch, retrying with backoff on 429 rate-limit errors."""
    for attempt in range(max_retries + 1):
        try:
            return await asyncio.to_thread(embed_model.embed_documents, batch_texts)
        except Exception as exc:
            if not _is_rate_limit_error(exc) or attempt >= max_retries:
                raise
            delay = _parse_retry_delay(exc, default=min(60.0, 15.0 * (attempt + 1)))
            logger.warning(
                f"[EMBEDDING] Rate limit hit (attempt {attempt + 1}/{max_retries}); "
                f"sleeping {delay:.1f}s before retry..."
            )
            await asyncio.sleep(delay)


async def create_embeddings_async(texts: List[str], batch_size: int = 20) -> List[List[float]]:
    """
    Create embeddings for a list of texts asynchronously with batching for rate limits.
    
    Args:
        texts: List of text strings to embed
        batch_size: Number of texts to embed per API call (default 20 for free tier)
        
    Returns:
        List of embedding vectors
    """
    embed_model = get_embedding_model()
    
    logger.info(f"[EMBEDDING] Creating embeddings for {len(texts)} texts in batches of {batch_size}...")
    logger.info(f"[EMBEDDING] ⏳ This may take several minutes for large batches...")
    
    embed_start = datetime.now()
    all_embeddings = []
    
    # Process in batches to stay under rate limits
    for i in range(0, len(texts), batch_size):
        batch_texts = texts[i:i + batch_size]
        batch_num = (i // batch_size) + 1
        total_batches = (len(texts) + batch_size - 1) // batch_size
        
        logger.info(f"[EMBEDDING] Batch {batch_num}/{total_batches}: embedding {len(batch_texts)} texts...")
        
        batch_embeddings = await _embed_batch_with_retry(embed_model, batch_texts)
        all_embeddings.extend(batch_embeddings)
        
        # Rate limit: wait 1 second between batches
        if i + batch_size < len(texts):
            await asyncio.sleep(1)
    
    embed_time = (datetime.now() - embed_start).total_seconds()
    logger.info(f"[EMBEDDING] ✅ Created {len(all_embeddings)} embeddings in {embed_time:.2f}s")
    
    return all_embeddings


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
