from fastapi import APIRouter
from pydantic import BaseModel

from services.rag_pipeline import RagPipelineService

router = APIRouter()
rag_pipeline = RagPipelineService()


class EvalQueryRequest(BaseModel):
    user_query: str
    subject: str
    user_id: str
    rerank_enabled: bool | None = None


@router.post("/eval_query/")
async def eval_query(payload: EvalQueryRequest):
    return await rag_pipeline.evaluate(
        user_query=payload.user_query,
        subject=payload.subject,
        user_id=payload.user_id,
        rerank_enabled=payload.rerank_enabled,
    )
