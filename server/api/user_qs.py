import json

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from langchain_google_genai.chat_models import ChatGoogleGenerativeAIError

from logger import logger
from services.auth import get_current_user
from services.limiter import limiter
from services.quota import check_and_increment_quota, get_quota_status
from services.rag_pipeline import EMPTY_SOURCES_REFUSAL, RagPipelineService

router = APIRouter()
rag_pipeline = RagPipelineService()


@router.get("/quota/")
async def read_quota_status(user_id: str = Depends(get_current_user)):
    """Return the current user's read-only quota status."""
    return await get_quota_status(user_id)


@router.post("/ask/")
@limiter.limit("10/minute")
async def ask_question(
    request: Request,
    user_query: str = Form(...),
    subject: str = Form(...),
    session_id: str = Form(...),
    active_files: str | None = Form(None),
    user_id: str = Depends(get_current_user),
):
    parsed_active_files: list[str] | None = None
    if active_files is not None:
        try:
            decoded = json.loads(active_files)
        except json.JSONDecodeError:
            return JSONResponse(status_code=400, content={"message": "active_files must be valid JSON"})
        if not isinstance(decoded, list) or not all(isinstance(item, str) for item in decoded):
            return JSONResponse(
                status_code=400,
                content={"message": "active_files must be a JSON array of strings"},
            )
        parsed_active_files = decoded

    if parsed_active_files == []:
        async def refusal_stream():
            yield EMPTY_SOURCES_REFUSAL

        return StreamingResponse(refusal_stream(), media_type="text/plain")

    if not await check_and_increment_quota(user_id):
        raise HTTPException(status_code=429, detail="Quota exceeded. Please try again later.")

    try:
        stream = await rag_pipeline.prepare_stream(
            user_query=user_query,
            subject=subject,
            session_id=session_id,
            user_id=user_id,
            active_files=parsed_active_files,
        )
        return StreamingResponse(stream, media_type="text/plain")
    except PermissionError as pe:
        logger.warning(f"Access denied for user={user_id}, session={session_id}: {str(pe)}")
        return JSONResponse(status_code=403, content={"message": str(pe)})
    except ChatGoogleGenerativeAIError as ce:
        if "RESOURCE_EXHAUSTED" in str(ce):
            return JSONResponse(
                status_code=503,
                content={"message": "High demand right now. Please try again shortly."},
            )
        logger.exception(f"Google Generative AI Error: {str(ce)}")
        return JSONResponse(status_code=500, content={"message": "AI Model Error", "error": str(ce)})
    except ValueError as ve:
        logger.warning(f"Invalid subject provided: {subject}. Error: {str(ve)}")
        return JSONResponse(status_code=400, content={"message": str(ve)})
    except Exception as e:
        logger.exception(f"Error in ask_question: {str(e)}")
        return JSONResponse(
            status_code=500,
            content={"message": "Internal Server Error", "error": str(e)},
        )