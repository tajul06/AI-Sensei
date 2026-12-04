"""Unit tests for the extracted RAG pipeline service and route delegation."""

from typing import List
from unittest.mock import AsyncMock, Mock, patch

import pytest
from fastapi.testclient import TestClient
from langchain_core.documents import Document


@pytest.mark.asyncio
async def test_prepare_stream_validates_subject_before_streaming():
    """Invalid subject raises ValueError before retrieval or LLM calls."""
    from services.rag_pipeline import RagPipelineService

    verify_session = AsyncMock()
    get_history = AsyncMock()
    embed_query = AsyncMock()
    query_vectors = AsyncMock()

    def reject_subject(subject: str) -> str:
        raise ValueError(f"Unknown subject: {subject}")

    pipeline = RagPipelineService(
        validate_subject=reject_subject,
        verify_session=verify_session,
        get_history=get_history,
        condense=AsyncMock(),
        condenser_llm_factory=Mock(),
        embed_query=embed_query,
        query_vectors=query_vectors,
        rerank=AsyncMock(),
        get_chain=Mock(),
        save_message_fn=AsyncMock(),
    )

    with pytest.raises(ValueError, match="Unknown subject"):
        await pipeline.prepare_stream(
            user_query="What is gravity?",
            subject="Astrology",
            session_id="sess-1",
            user_id="user-1",
        )

    verify_session.assert_not_awaited()
    get_history.assert_not_awaited()
    embed_query.assert_not_awaited()
    query_vectors.assert_not_awaited()


@pytest.mark.asyncio
async def test_prepare_stream_orchestrates_condense_retrieve_rerank_and_persists():
    """Happy path condenses, retrieves, reranks, streams chunks, and persists messages."""
    from services.rag_pipeline import RagPipelineService

    history = [{"role": "user", "content": "Hi"}]
    condenser_llm = object()
    saved_messages: list[tuple[str, str, str]] = []
    captured_retriever_docs: list[Document] = []

    get_history = AsyncMock(return_value=history)
    condense = AsyncMock(return_value="What is Newton's second law?")
    embed_query = AsyncMock(return_value=[0.1, 0.2, 0.3])
    query_vectors = AsyncMock(
        return_value={
            "matches": [
                {"metadata": {"text": "Force equals mass times acceleration.", "page": 1}},
                {"metadata": {"text": ""}},  # empty text should be skipped
                {"metadata": {"text": "Momentum is mass times velocity.", "page": 2}},
            ]
        }
    )
    reranked_docs = [Document(page_content="Force equals mass times acceleration.", metadata={"page": 1})]
    rerank = AsyncMock(return_value=reranked_docs)

    class FakeChain:
        async def astream(self, query: str):
            assert query == "What is Newton's second law?"
            yield "F = ma"

    def build_chain(subject: str, retriever):
        assert subject == "Physics"
        captured_retriever_docs.extend(retriever.invoke("ignored"))
        return FakeChain()

    async def save_msg(session_id: str, role: str, content: str):
        saved_messages.append((session_id, role, content))

    verify_session = AsyncMock()
    pipeline = RagPipelineService(
        validate_subject=lambda s: "stem",
        verify_session=verify_session,
        get_history=get_history,
        condense=condense,
        condenser_llm_factory=lambda: condenser_llm,
        embed_query=embed_query,
        query_vectors=query_vectors,
        rerank=rerank,
        get_chain=build_chain,
        save_message_fn=save_msg,
        rerank_enabled=True,
        rerank_top_n=1,
        broad_top_k=10,
        chunk_size=3,
        chunk_delay=0.0,
    )

    stream = await pipeline.prepare_stream(
        user_query="Explain his second law",
        subject="Physics",
        session_id="sess-42",
        user_id="user-9",
    )

    chunks = [chunk async for chunk in stream]

    assert "".join(chunks).split("\n__SOURCES__:", 1)[0] == "F = ma"
    assert chunks[:2] == ["F =", " ma"]
    assert captured_retriever_docs == reranked_docs
    verify_session.assert_awaited_once_with("sess-42", "user-9")
    get_history.assert_awaited_once_with("sess-42")
    condense.assert_awaited_once_with("Explain his second law", history, condenser_llm)
    embed_query.assert_awaited_once_with("What is Newton's second law?")
    query_vectors.assert_awaited_once_with(
        vector=[0.1, 0.2, 0.3],
        top_k=10,
        filter={"subject": "Physics", "user_id": "user-9"},
        namespace="",
    )
    rerank.assert_awaited_once()
    assert saved_messages == [
        ("sess-42", "user", "Explain his second law"),
        ("sess-42", "assistant", "F = ma"),
    ]


@pytest.mark.asyncio
async def test_prepare_stream_slices_top_k_when_rerank_disabled():
    """When rerank_enabled is False, reranker is skipped and docs are sliced by group top_k."""
    from services.rag_pipeline import RagPipelineService

    rerank = AsyncMock()
    captured_docs: list[Document] = []

    query_vectors = AsyncMock(
        return_value={
            "matches": [
                {"metadata": {"text": "Doc 1"}},
                {"metadata": {"text": "Doc 2"}},
                {"metadata": {"text": "Doc 3"}},
            ]
        }
    )

    class FakeChain:
        async def astream(self, query: str):
            yield "ok"

    def build_chain(subject: str, retriever):
        captured_docs.extend(retriever.invoke("q"))
        return FakeChain()

    pipeline = RagPipelineService(
        validate_subject=lambda s: "math",
        verify_session=AsyncMock(),
        get_history=AsyncMock(return_value=[]),
        condense=AsyncMock(return_value="q"),
        condenser_llm_factory=lambda: object(),
        embed_query=AsyncMock(return_value=[0.5]),
        query_vectors=query_vectors,
        rerank=rerank,
        get_chain=build_chain,
        save_message_fn=AsyncMock(),
        rerank_enabled=False,
        top_k_for_group=lambda g: 2 if g == "math" else 5,
        chunk_delay=0.0,
    )

    stream = await pipeline.prepare_stream("q", "Math", "sess-1", "user-1")
    _ = [c async for c in stream]

    rerank.assert_not_awaited()
    assert [d.page_content for d in captured_docs] == ["Doc 1", "Doc 2"]


@pytest.mark.asyncio
async def test_prepare_stream_yields_error_and_skips_save_on_stream_failure():
    """Stream errors yield an error message and do not persist partial messages."""
    from services.rag_pipeline import RagPipelineService

    save_msg = AsyncMock()

    class FailingChain:
        async def astream(self, query: str):
            yield "partial"
            raise RuntimeError("LLM connection dropped")

    pipeline = RagPipelineService(
        validate_subject=lambda s: "stem",
        verify_session=AsyncMock(),
        get_history=AsyncMock(return_value=[]),
        condense=AsyncMock(return_value="q"),
        condenser_llm_factory=lambda: object(),
        embed_query=AsyncMock(return_value=[0.1]),
        query_vectors=AsyncMock(return_value={"matches": []}),
        rerank=AsyncMock(return_value=[]),
        get_chain=lambda s, r: FailingChain(),
        save_message_fn=save_msg,
        chunk_size=10,
        chunk_delay=0.0,
    )

    stream = await pipeline.prepare_stream("q", "Physics", "sess-1", "user-1")
    output = "".join([c async for c in stream])

    assert "partial" in output
    assert "An error occurred while generating the response: LLM connection dropped" in output
    save_msg.assert_not_awaited()


def test_ask_question_route_delegates_to_rag_pipeline():
    """POST /ask/ checks quota and delegates orchestration to RagPipelineService."""
    from main import app
    from services.auth import get_current_user

    async def fake_stream():
        yield "Hello "
        yield "student"

    mock_pipeline = Mock()
    mock_pipeline.prepare_stream = AsyncMock(return_value=fake_stream())

    app.dependency_overrides[get_current_user] = lambda: "user-123"
    try:
        with (
            patch("api.user_qs.check_and_increment_quota", new=AsyncMock(return_value=True)),
            patch("api.user_qs.rag_pipeline", mock_pipeline),
        ):
            client = TestClient(app)
            response = client.post(
                "/ask/",
                data={
                    "user_query": "What is inertia?",
                    "subject": "Physics",
                    "session_id": "sess-99",
                },
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.text == "Hello student"
    mock_pipeline.prepare_stream.assert_awaited_once_with(
        user_query="What is inertia?",
        subject="Physics",
        session_id="sess-99",
        user_id="user-123",
    )
