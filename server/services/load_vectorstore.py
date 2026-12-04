
import gc
import time
import asyncio
from pathlib import Path
from datetime import datetime

from pinecone import Pinecone, ServerlessSpec

from config.settings import PINECONE_API_KEY, PINECONE_INDEX_NAME
from config.models import EMBEDDING_DIMENSION
from config.subjects import group_for_subject
from services.uploaded_files import record_uploaded_file
from services.pdf_loader import (
    save_uploaded_files_async,
    get_pdf_page_count_async,
    load_pdf_documents_async,
    chunk_documents_async,
    cleanup_file_async,
    check_pdf_health,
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

# Serialize PDF ingestion to bound peak RAM on low-memory instances (e.g. Render 512MB)
_ingestion_semaphore = asyncio.Semaphore(1)


#load, split and embed documents (async)
async def load_and_embed_documents(
    uploaded_files,
    subject: str,
    user_id: str,
    batch_size: int = 100,
    page_batch_size: int = 10,
    namespace: str = "",
    extra_metadata: dict | None = None,
    max_pages: int | None = None,
    record_file: bool = True,
):
    async with _ingestion_semaphore:
        return await _load_and_embed_documents_impl(
            uploaded_files,
            subject,
            user_id,
            batch_size=batch_size,
            page_batch_size=page_batch_size,
            namespace=namespace,
            extra_metadata=extra_metadata,
            max_pages=max_pages,
            record_file=record_file,
        )


async def _load_and_embed_documents_impl(
    uploaded_files,
    subject: str,
    user_id: str,
    batch_size: int = 100,
    page_batch_size: int = 10,
    namespace: str = "",
    extra_metadata: dict | None = None,
    max_pages: int | None = None,
    record_file: bool = True,
):
    start_time = datetime.now()
    logger.info(f"[UPLOAD START] user={user_id}, subject={subject}, files={len(uploaded_files)}")
    total_pages_all = 0
    all_flagged_pages = []
    
    group = group_for_subject(subject)
    logger.info(f"[UPLOAD] Subject group: {group}")
    
    # Save uploaded files to disk asynchronously
    file_entries = await save_uploaded_files_async(uploaded_files)

    page_counts: dict[str, int] = {}
    if max_pages is not None:
        try:
            for file_path, _ in file_entries:
                total_pages = await get_pdf_page_count_async(file_path)
                if total_pages > max_pages:
                    raise ValueError(
                        f"PDF exceeds maximum of {max_pages} pages for guest uploads."
                    )
                page_counts[file_path] = total_pages
        except Exception:
            for file_path, _ in file_entries:
                await cleanup_file_async(file_path)
            raise

    logger.info("[UPLOAD] Initializing Pinecone index...")
    index = get_pinecone_index()
    logger.info("[UPLOAD] Pinecone index ready")

    # Process each file
    logger.info(f"[UPLOAD] Processing {len(file_entries)} file(s)...")
    for idx, (file_path, filename) in enumerate(file_entries, 1):
        documents = None
        chunks = None
        try:
            file_start = datetime.now()
            logger.info(f"[UPLOAD] [{idx}/{len(file_entries)}] Processing: {filename}")

            total_pages = page_counts.get(file_path)
            if total_pages is None:
                total_pages = await get_pdf_page_count_async(file_path)
            stem = Path(file_path).stem
            chunk_offset = 0
            upsert_start = datetime.now()

            for page_start in range(0, total_pages, page_batch_size):
                page_indices = list(range(page_start, min(page_start + page_batch_size, total_pages)))
                documents = await load_pdf_documents_async(file_path, subject, pages=page_indices)
                batch_health = check_pdf_health(documents)
                total_pages_all += batch_health["total_pages"]
                all_flagged_pages.extend(batch_health["flagged_pages"])
                chunks = await chunk_documents_async(documents, subject)
                del documents
                documents = None

                total_chunks = len(chunks)
                total_batches = (total_chunks + batch_size - 1) // batch_size if total_chunks else 0

                logger.info(
                    f"[UPLOAD] Pages {page_indices[0]}-{page_indices[-1]}: "
                    f"embedding & uploading {total_chunks} chunks in batches of {batch_size}..."
                )
                for i in range(0, total_chunks, batch_size):
                    batch_num = (i // batch_size) + 1
                    batch_chunks = chunks[i:i + batch_size]
                    batch_texts = [chunk.page_content for chunk in batch_chunks]
                    batch_metadata = []
                    for chunk in batch_chunks:
                        chunk_metadata = dict(chunk.metadata)
                        chunk_metadata["text"] = chunk.page_content
                        chunk_metadata["subject"] = subject
                        chunk_metadata["group"] = group
                        chunk_metadata["user_id"] = user_id
                        chunk_metadata["filename"] = filename
                        if extra_metadata:
                            chunk_metadata.update(extra_metadata)
                        batch_metadata.append(chunk_metadata)
                    batch_ids = [
                        f"{user_id}_{stem}_{chunk_offset + j}"
                        for j in range(i, i + len(batch_chunks))
                    ]

                    logger.info(
                        f"[UPLOAD] Batch {batch_num}/{total_batches}: embedding & uploading vectors "
                        f"{chunk_offset + i}-{chunk_offset + i + len(batch_chunks)}..."
                    )
                    batch_embeddings = await create_embeddings_async(batch_texts)
                    upsert_kwargs = {
                        "vectors": list(zip(batch_ids, batch_embeddings, batch_metadata)),
                    }
                    if namespace:
                        upsert_kwargs["namespace"] = namespace
                    index.upsert(**upsert_kwargs)

                    del batch_chunks, batch_texts, batch_metadata, batch_ids, batch_embeddings

                chunk_offset += total_chunks
                del chunks
                chunks = None
                gc.collect()

            upsert_time = (datetime.now() - upsert_start).total_seconds()
            logger.info(f"[UPLOAD] ✅ Uploaded {chunk_offset} chunks to Pinecone in {upsert_time:.2f}s")

            if record_file:
                # Record file in database
                logger.info(f"[UPLOAD] Recording file in database...")
                await record_uploaded_file(user_id, subject, filename)
            
            file_total = (datetime.now() - file_start).total_seconds()
            logger.info(f"[UPLOAD] ✅ Completed {filename} in {file_total:.2f}s total")
        except Exception as e:
            logger.error(f"[UPLOAD] ❌ Error processing {filename}: {str(e)}", exc_info=True)
            raise
        finally:
            del documents, chunks
            gc.collect()
            # Clean up the uploaded file after processing asynchronously
            await cleanup_file_async(file_path)
    
    total_time = (datetime.now() - start_time).total_seconds()
    logger.info(f"[UPLOAD COMPLETE] ✅ All files processed in {total_time:.2f}s")
    return {"total_pages": total_pages_all, "flagged_pages": all_flagged_pages}