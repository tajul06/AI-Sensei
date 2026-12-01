
import time
import asyncio
from pathlib import Path
from datetime import datetime

from tqdm.auto import tqdm 
from pinecone import Pinecone, ServerlessSpec

from config.settings import PINECONE_API_KEY, PINECONE_INDEX_NAME
from config.models import EMBEDDING_DIMENSION
from config.subjects import group_for_subject
from services.uploaded_files import record_uploaded_file
from services.pdf_loader import (
    save_uploaded_files_async,
    load_pdf_documents_async,
    chunk_documents_async,
    cleanup_file_async
)
from services.embedding_service import create_embeddings_async
from logger import logger


PINECONE_ENV = "us-east-1"



#initialize pinecone instance
_pc = None
_index = None

def get_pinecone_index():
    global _pc, _index
    if _index is not None:
        return _index

    _pc = Pinecone(api_key=PINECONE_API_KEY)
    spec = ServerlessSpec(cloud="aws", region=PINECONE_ENV)
    existing_indexes = [i["name"] for i in _pc.list_indexes()]

    if PINECONE_INDEX_NAME not in existing_indexes:
        _pc.create_index(
            name=PINECONE_INDEX_NAME,
            dimension=EMBEDDING_DIMENSION,
            metric="cosine",
            spec=spec
        )
        while not _pc.describe_index(PINECONE_INDEX_NAME).status["ready"]:
            time.sleep(5)

    _index = _pc.Index(PINECONE_INDEX_NAME)
    return _index

#load, split and embed documents (async)
async def load_and_embed_documents(uploaded_files, subject: str, user_id: str):
    start_time = datetime.now()
    logger.info(f"[UPLOAD START] user={user_id}, subject={subject}, files={len(uploaded_files)}")
    
    group = group_for_subject(subject)
    logger.info(f"[UPLOAD] Subject group: {group}")
    
    logger.info("[UPLOAD] Initializing Pinecone index...")
    index = get_pinecone_index()
    logger.info("[UPLOAD] Pinecone index ready")
    
    # Save uploaded files to disk asynchronously
    file_entries = await save_uploaded_files_async(uploaded_files)

    # Process each file
    logger.info(f"[UPLOAD] Processing {len(file_entries)} file(s)...")
    for idx, (file_path, filename) in enumerate(file_entries, 1):
        try:
            file_start = datetime.now()
            logger.info(f"[UPLOAD] [{idx}/{len(file_entries)}] Processing: {filename}")
            
            # Load and chunk PDF asynchronously
            documents = await load_pdf_documents_async(file_path, subject)
            chunks = await chunk_documents_async(documents, subject)

            # Prepare metadata and IDs
            texts = [chunk.page_content for chunk in chunks]
            metadata = []
            for chunk in chunks:
                chunk_metadata = dict(chunk.metadata)
                chunk_metadata["text"] = chunk.page_content
                chunk_metadata["subject"] = subject
                chunk_metadata["group"] = group
                chunk_metadata["user_id"] = user_id
                metadata.append(chunk_metadata)
            ids = [f"{user_id}_{Path(file_path).stem}_{i}" for i in range(len(chunks))]

            # Create embeddings asynchronously
            embeddings = await create_embeddings_async(texts)

            # Upsert embeddings to Pinecone in batches of 100
            logger.info(f"[UPLOAD] Uploading {len(embeddings)} embeddings to Pinecone in batches of 100...")
            upsert_start = datetime.now()
            with tqdm(total=len(embeddings), desc="Uploading embeddings") as progress_bar:
                for i in range(0, len(embeddings), 100):
                    batch_num = (i // 100) + 1
                    total_batches = (len(embeddings) + 99) // 100
                    logger.info(f"[UPLOAD] Batch {batch_num}/{total_batches}: uploading vectors {i}-{i+100}...")
                    
                    batch_embeddings = embeddings[i:i + 100]
                    batch_ids = ids[i:i + 100]
                    batch_metadata = metadata[i:i + 100]

                    index.upsert(vectors=list(zip(batch_ids, batch_embeddings, batch_metadata)))
                    progress_bar.update(len(batch_embeddings))
            
            upsert_time = (datetime.now() - upsert_start).total_seconds()
            logger.info(f"[UPLOAD] ✅ Uploaded to Pinecone in {upsert_time:.2f}s")

            # Record file in database
            logger.info(f"[UPLOAD] Recording file in database...")
            await record_uploaded_file(user_id, subject, filename)
            
            file_total = (datetime.now() - file_start).total_seconds()
            logger.info(f"[UPLOAD] ✅ Completed {filename} in {file_total:.2f}s total")
        except Exception as e:
            logger.error(f"[UPLOAD] ❌ Error processing {filename}: {str(e)}", exc_info=True)
            raise
        finally:
            # Clean up the uploaded file after processing asynchronously
            await cleanup_file_async(file_path)
    
    total_time = (datetime.now() - start_time).total_seconds()
    logger.info(f"[UPLOAD COMPLETE] ✅ All files processed in {total_time:.2f}s")