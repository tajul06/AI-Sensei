import time
from typing import List

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import JSONResponse

from config.subjects import group_for_subject
from logger import logger
from services.auth import get_current_user
from services.guest_store import guest_store, is_guest_user
from services.load_vectorstore import load_and_embed_documents
from services.pdf_loader import UnreadablePDFError

GUEST_MAX_FILES = 2
GUEST_MAX_BYTES = 5 * 1024 * 1024
GUEST_MAX_PAGES = 20

router = APIRouter()


async def _exceeds_max_bytes(upload_file: UploadFile, max_bytes: int) -> bool:
    """Return True if an uploaded file exceeds max_bytes without losing stream position."""
    if upload_file.size is not None:
        return upload_file.size > max_bytes

    total = 0
    while True:
        chunk = await upload_file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            await upload_file.seek(0)
            return True
    await upload_file.seek(0)
    return False


@router.post("/upload_pdf/")
async def upload_pdf(
    files: List[UploadFile] = File(...),
    subject: str = Form(...),
    user_id: str = Depends(get_current_user),
):
    try:
        group_for_subject(subject)  # Validate subject
        logger.info(f"Received request to upload PDF files for subject: {subject}, user_id: {user_id} .")
        if is_guest_user(user_id):
            if not files:
                return JSONResponse(
                    status_code=400,
                    content={"message": "No files provided."},
                )
            reserved = guest_store.reserve_upload_slots(
                user_id, len(files), max_files=GUEST_MAX_FILES
            )
            if reserved == 0:
                return JSONResponse(
                    status_code=400,
                    content={"message": "Guest sessions are limited to 2 uploaded files."},
                )
            try:
                for uploaded in files:
                    if await _exceeds_max_bytes(uploaded, GUEST_MAX_BYTES):
                        return JSONResponse(
                            status_code=413,
                            content={"message": "Guest uploads are limited to 5 MB per file."},
                        )
                health_report = await load_and_embed_documents(
                    files,
                    subject,
                    user_id,
                    namespace=user_id,
                    max_pages=GUEST_MAX_PAGES,
                    extra_metadata={"uploaded_at": int(time.time())},
                )
            finally:
                guest_store.release_upload_slots(user_id, reserved)
        else:
            health_report = await load_and_embed_documents(files, subject, user_id)
        logger.info("PDF files processed and embedded successfully.")
        return JSONResponse(
            content={
                "message": "Files uploaded and processed successfully.",
                "health_report": health_report,
            }
        )
    except UnreadablePDFError as upe:
        logger.warning(f"Unreadable PDF uploaded by user_id={user_id}: {str(upe)}")
        return JSONResponse(status_code=422, content={"message": str(upe)})
    except ValueError as ve:
        logger.warning(f"Invalid subject provided: {subject}. Error: {str(ve)}")
        return JSONResponse(status_code=400, content={"message": str(ve)})
    except Exception as e:
        logger.exception(f"Error in upload_pdf: {str(e)}")
        return JSONResponse(status_code=500, content={"message": "Internal Server Error", "error": str(e)})
