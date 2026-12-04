import os
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from langchain_core.documents import Document

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))


@pytest.mark.asyncio
async def test_rag_pipeline_evaluate_baseline_skips_reranker():
    from services.rag_pipeline import RagPipelineService

    docs = [
        Document(page_content="Photosynthesis uses sunlight.", metadata={"page": 1}),
        Document(page_content="Chlorophyll absorbs light.", metadata={"page": 2}),
    ]
    mock_rerank = AsyncMock()
    pipeline = RagPipelineService(
        rerank_enabled=True,
        embed_query=AsyncMock(return_value=[0.1, 0.2]),
        query_vectors=AsyncMock(return_value={"matches": [{"metadata": {"text": d.page_content, **d.metadata}} for d in docs]}),
        rerank=mock_rerank,
    )

    mock_eval_chain = MagicMock()
    mock_eval_chain.ainvoke = AsyncMock(
        return_value={
            "answer": "Plants use sunlight.",
            "docs": docs,
            "context": "Photosynthesis uses sunlight.",
        }
    )

    with patch("services.rag_pipeline.get_eval_chain", return_value=mock_eval_chain):
        result = await pipeline.evaluate(
            user_query="What is photosynthesis?",
            subject="Biology",
            user_id="user_1",
            rerank_enabled=False,
        )

    mock_rerank.assert_not_awaited()
    assert result["answer"] == "Plants use sunlight."
    assert result["reranked"] is False
    assert len(result["contexts"]) == 2
    assert result["contexts"][0] == {
        "page_content": "Photosynthesis uses sunlight.",
        "metadata": {"page": 1},
    }


@pytest.mark.asyncio
async def test_rag_pipeline_evaluate_reranked_calls_reranker():
    from services.rag_pipeline import RagPipelineService

    docs = [
        Document(page_content="Chunk A", metadata={"page": 1}),
        Document(page_content="Chunk B", metadata={"page": 2}),
    ]
    reranked_docs = [Document(page_content="Chunk B", metadata={"page": 2})]
    mock_rerank = AsyncMock(return_value=reranked_docs)
    pipeline = RagPipelineService(
        rerank_enabled=False,
        embed_query=AsyncMock(return_value=[0.1, 0.2]),
        query_vectors=AsyncMock(return_value={"matches": [{"metadata": {"text": d.page_content, **d.metadata}} for d in docs]}),
        rerank=mock_rerank,
    )

    mock_eval_chain = MagicMock()
    mock_eval_chain.ainvoke = AsyncMock(
        return_value={
            "answer": "Answer from B.",
            "docs": reranked_docs,
            "context": "Chunk B",
        }
    )

    with patch("services.rag_pipeline.get_eval_chain", return_value=mock_eval_chain):
        result = await pipeline.evaluate(
            user_query="Explain B",
            subject="Biology",
            user_id="user_1",
            rerank_enabled=True,
        )

    mock_rerank.assert_awaited_once()
    assert result["answer"] == "Answer from B."
    assert result["reranked"] is True
    assert result["contexts"] == [{"page_content": "Chunk B", "metadata": {"page": 2}}]


def test_eval_query_endpoint_returns_200():
    from main import app

    mock_result = {
        "answer": "Test answer",
        "contexts": [{"page_content": "Some context", "metadata": {"page": 3}}],
        "reranked": False,
    }

    with patch("api.eval_query.rag_pipeline.evaluate", new=AsyncMock(return_value=mock_result)):
        client = TestClient(app)
        response = client.post(
            "/eval_query/",
            json={
                "user_query": "What is this?",
                "subject": "Physics",
                "user_id": "u1",
                "rerank_enabled": False,
            },
        )

    assert response.status_code == 200
    assert response.json() == mock_result
