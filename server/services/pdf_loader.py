"""
PDF Loading and Document Processing Service
Handles PDF loading, parsing, and chunking operations.
Supports both sync and async operations.
"""

import asyncio
import os
import re
import uuid
from pathlib import Path
from typing import List, Tuple
from datetime import datetime

from pypdf import PdfReader
from langchain_core.documents import Document

from config.perser import load_with_pymupdf4llm
from config.subjects import group_for_subject
from config.chunking import get_splitter
from logger import logger


UPLOAD_DIR = "./uploaded_docs"
Path(UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
UPLOAD_CHUNK_SIZE = 1024 * 1024  # 1 MB
DEFAULT_MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_SIZE_MB", "25")) * 1024 * 1024


class UnreadablePDFError(Exception):
    """Raised when a PDF has too little extractable text or too many corrupted pages."""


def check_pdf_health(documents: List[Document]) -> dict:
    """Inspect extracted PDF pages for low character count or encoding errors."""
    flagged_pages = []
    total_text = 0

    for idx, doc in enumerate(documents):
        text = doc.page_content or ""
        stripped = text.strip()
        total_text += len(stripped)
        page = doc.metadata.get("page", idx + 1)

        if len(stripped) < 50:
            flagged_pages.append({"page": page, "reason": "low_character_count"})
        elif len(text) > 0 and (text.count("\ufffd") / len(text)) > 0.05:
            flagged_pages.append({"page": page, "reason": "high_encoding_error_ratio"})

    total_pages = len(documents)
    if total_pages == 0 or (len(flagged_pages) / total_pages) > 0.8 or total_text < 200:
        raise UnreadablePDFError(
            f"PDF appears unreadable ({len(flagged_pages)}/{total_pages} pages flagged, {total_text} chars)."
        )

    return {"total_pages": total_pages, "flagged_pages": flagged_pages}


def _stream_file_to_disk(
    src_file,
    dest_path: Path,
    chunk_size: int = UPLOAD_CHUNK_SIZE,
    max_bytes: int = DEFAULT_MAX_UPLOAD_BYTES,
) -> int:
    """Stream src_file to dest_path in bounded chunks, enforcing max_bytes."""
    total_bytes = 0
    try:
        with open(dest_path, "wb") as out:
            while True:
                chunk = src_file.read(chunk_size)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if max_bytes is not None and total_bytes > max_bytes:
                    raise ValueError(
                        f"Uploaded file '{dest_path.name}' exceeds maximum allowed size of {max_bytes} bytes"
                    )
                out.write(chunk)
    except Exception:
        if dest_path.exists():
            dest_path.unlink(missing_ok=True)
        raise
    return total_bytes


def sanitize_filename(filename: str) -> str:
    """
    Sanitize filename to prevent path traversal attacks.
    
    Security measures:
    - Remove path separators (/, \\)
    - Remove parent directory references (..)
    - Remove null bytes
    - Keep only safe characters
    - Limit length to 255 characters
    
    Args:
        filename: Original filename from upload
        
    Returns:
        Sanitized filename safe for filesystem operations
        
    Raises:
        ValueError: If filename becomes empty after sanitization
    """
    if not filename:
        raise ValueError("Filename cannot be empty")
    
    # Extract basename to prevent directory traversal (normalize Windows backslashes for POSIX)
    filename = os.path.basename(filename.replace("\\", "/"))
    
    # Remove null bytes
    filename = filename.replace('\x00', '')
    
    # Remove or replace unsafe characters, keep alphanumeric, dash, underscore, dot
    filename = re.sub(r'[^\w\s\-\.]', '_', filename)
    
    # Remove any remaining path separators
    filename = filename.replace('/', '_').replace('\\', '_')
    
    # Collapse multiple dots (prevent ../ sequences)
    filename = re.sub(r'\.{2,}', '.', filename)
    
    # Remove leading/trailing dots and spaces
    filename = filename.strip('. ')
    
    # Limit length (filesystem limit is 255, leave room for extensions)
    if len(filename) > 255:
        name, ext = os.path.splitext(filename)
        filename = name[:255-len(ext)] + ext
    
    if not filename:
        raise ValueError("Filename is invalid or empty after sanitization")
    
    return filename


async def save_uploaded_files_async(
    uploaded_files,
    max_bytes: int = DEFAULT_MAX_UPLOAD_BYTES,
) -> List[Tuple[str, str]]:
    """
    Save uploaded files to disk asynchronously with collision-resistant filenames.
    
    Generates unique filenames using pattern: {timestamp}_{uuid8}_{original_filename}
    This prevents race conditions when multiple users upload files with identical names.
    
    Args:
        uploaded_files: List of UploadFile objects
        
    Returns:
        List of (file_path, original_filename) tuples
        Note: file_path contains unique filename, original_filename preserved for logging
    """
    file_entries: List[Tuple[str, str]] = []
    
    logger.info(f"[PDF_LOADER] Saving {len(uploaded_files)} file(s) to disk...")
    for file in uploaded_files:
        if not file.filename:
            raise ValueError(
                f"Received a file with no filename. content_type={file.content_type}. "
                "Check that form-data key is set to type 'File', not 'Text'."
            )
        
        # Sanitize filename to prevent path traversal
        safe_filename = sanitize_filename(file.filename)
        logger.info(f"[PDF_LOADER] Sanitized '{file.filename}' -> '{safe_filename}'")
        
        # Generate collision-resistant unique filename
        # Format: YYYYMMDD_HHmmss_uuid8_originalname.pdf
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        unique_id = uuid.uuid4().hex[:8]
        unique_filename = f"{timestamp}_{unique_id}_{safe_filename}"
        
        save_path = Path(UPLOAD_DIR) / unique_filename
        logger.info(f"[PDF_LOADER] Unique filename: {unique_filename}")
        
        # Additional safety check: ensure resolved path is within UPLOAD_DIR
        upload_dir_resolved = Path(UPLOAD_DIR).resolve()
        save_path_resolved = save_path.resolve()
        
        if not str(save_path_resolved).startswith(str(upload_dir_resolved)):
            raise ValueError(
                f"Path traversal detected: '{file.filename}' resolves outside upload directory"
            )
        
        # Stream file content to disk in bounded chunks to avoid buffering whole PDFs in RAM
        total_bytes = await asyncio.to_thread(
            _stream_file_to_disk,
            file.file,
            save_path,
            UPLOAD_CHUNK_SIZE,
            max_bytes,
        )
        file_size_mb = total_bytes / (1024 * 1024)
        logger.info(f"[PDF_LOADER] Saved {safe_filename} ({file_size_mb:.2f} MB) -> {save_path}")
        
        file_entries.append((str(save_path), safe_filename))
    
    return file_entries


def save_uploaded_files(uploaded_files) -> List[Tuple[str, str]]:
    """
    Save uploaded files to disk (synchronous version).
    
    Args:
        uploaded_files: List of UploadFile objects
        
    Returns:
        List of (file_path, filename) tuples
    """
    file_entries: List[Tuple[str, str]] = []
    
    logger.info(f"[PDF_LOADER] Saving {len(uploaded_files)} file(s) to disk...")
    for file in uploaded_files:
        if not file.filename:
            raise ValueError(
                f"Received a file with no filename. content_type={file.content_type}. "
                "Check that form-data key is set to type 'File', not 'Text'."
            )
        
        # Sanitize filename to prevent path traversal
        safe_filename = sanitize_filename(file.filename)
        logger.info(f"[PDF_LOADER] Sanitized '{file.filename}' -> '{safe_filename}'")
        
        save_path = Path(UPLOAD_DIR) / safe_filename
        
        # Additional safety check: ensure resolved path is within UPLOAD_DIR
        upload_dir_resolved = Path(UPLOAD_DIR).resolve()
        save_path_resolved = save_path.resolve()
        
        if not str(save_path_resolved).startswith(str(upload_dir_resolved)):
            raise ValueError(
                f"Path traversal detected: '{file.filename}' resolves outside upload directory"
            )
        file_size_mb = len(file.file.read()) / (1024 * 1024)
        file.file.seek(0)  # Reset after reading size
        
        logger.info(f"[PDF_LOADER] Saving {safe_filename} ({file_size_mb:.2f} MB)...")
        with open(save_path, "wb") as f:
            f.write(file.file.read())
        
        file_entries.append((str(save_path), safe_filename))
        logger.info(f"[PDF_LOADER] Saved: {save_path}")
    
    return file_entries


def get_pdf_page_count(file_path: str) -> int:
    """Return the total number of pages in a PDF file."""
    reader = PdfReader(file_path)
    return len(reader.pages)


async def get_pdf_page_count_async(file_path: str) -> int:
    """Return the total number of pages in a PDF file asynchronously."""
    return await asyncio.to_thread(get_pdf_page_count, file_path)


def _load_with_pypdf(file_path: str, pages: list[int] | None = None) -> List[Document]:
    """Load PDF pages using pypdf directly to avoid langchain_community overhead."""
    reader = PdfReader(file_path)
    indices = pages if pages is not None else range(len(reader.pages))
    return [
        Document(
            page_content=reader.pages[idx].extract_text() or "",
            metadata={"source": file_path, "page": idx},
        )
        for idx in indices
        if 0 <= idx < len(reader.pages)
    ]


async def load_pdf_documents_async(
    file_path: str, subject: str, pages: list[int] | None = None
) -> List[Document]:
    """
    Load PDF documents asynchronously using appropriate loader based on subject group.
    
    Args:
        file_path: Path to PDF file
        subject: Subject name
        pages: Optional list of 0-based page indices to load
        
    Returns:
        List of Document objects
    """
    group = group_for_subject(subject)
    
    logger.info(f"[PDF_LOADER] Loading PDF: {Path(file_path).name} (group: {group}, pages={pages})")
    load_start = datetime.now()
    
    # Run blocking PDF loading in thread pool
    if group in ("math", "stem"):
        documents = await asyncio.to_thread(load_with_pymupdf4llm, file_path, pages)
    else:
        documents = await asyncio.to_thread(_load_with_pypdf, file_path, pages)
    
    load_time = (datetime.now() - load_start).total_seconds()
    logger.info(f"[PDF_LOADER] Loaded {len(documents)} pages in {load_time:.2f}s")
    
    return documents


def load_pdf_documents(
    file_path: str, subject: str, pages: list[int] | None = None
) -> List[Document]:
    """
    Load PDF documents using appropriate loader based on subject group (synchronous version).
    
    Args:
        file_path: Path to PDF file
        subject: Subject name
        pages: Optional list of 0-based page indices to load
        
    Returns:
        List of Document objects
    """
    group = group_for_subject(subject)
    
    logger.info(f"[PDF_LOADER] Loading PDF: {Path(file_path).name} (group: {group}, pages={pages})")
    load_start = datetime.now()
    
    if group in ("math", "stem"):
        documents = load_with_pymupdf4llm(file_path, pages)
    else:
        documents = _load_with_pypdf(file_path, pages)
    
    load_time = (datetime.now() - load_start).total_seconds()
    logger.info(f"[PDF_LOADER] Loaded {len(documents)} pages in {load_time:.2f}s")
    
    return documents


async def chunk_documents_async(documents: List[Document], subject: str) -> List[Document]:
    """
    Split documents into chunks asynchronously based on subject group.
    
    Args:
        documents: List of Document objects
        subject: Subject name
        
    Returns:
        List of chunked Document objects
    """
    group = group_for_subject(subject)
    text_splitter = get_splitter(group)
    
    logger.info(f"[PDF_LOADER] Splitting into chunks...")
    split_start = datetime.now()
    
    # Run blocking chunking operation in thread pool
    chunks = await asyncio.to_thread(text_splitter.split_documents, documents)
    
    split_time = (datetime.now() - split_start).total_seconds()
    logger.info(f"[PDF_LOADER] Created {len(chunks)} chunks in {split_time:.2f}s")
    
    return chunks


def chunk_documents(documents: List[Document], subject: str) -> List[Document]:
    """
    Split documents into chunks based on subject group (synchronous version).
    
    Args:
        documents: List of Document objects
        subject: Subject name
        
    Returns:
        List of chunked Document objects
    """
    group = group_for_subject(subject)
    text_splitter = get_splitter(group)
    
    logger.info(f"[PDF_LOADER] Splitting into chunks...")
    split_start = datetime.now()
    
    chunks = text_splitter.split_documents(documents)
    
    split_time = (datetime.now() - split_start).total_seconds()
    logger.info(f"[PDF_LOADER] Created {len(chunks)} chunks in {split_time:.2f}s")
    
    return chunks


async def cleanup_file_async(file_path: str) -> None:
    """
    Delete a file from disk asynchronously.
    
    Args:
        file_path: Path to file to delete
    """
    logger.info(f"[PDF_LOADER] Cleaning up: {file_path}")
    await asyncio.to_thread(Path(file_path).unlink, missing_ok=True)


def cleanup_file(file_path: str) -> None:
    """
    Delete a file from disk (synchronous version).
    
    Args:
        file_path: Path to file to delete
    """
    logger.info(f"[PDF_LOADER] Cleaning up: {file_path}")
    Path(file_path).unlink(missing_ok=True)
