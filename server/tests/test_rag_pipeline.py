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

    async def save_msg(session_id: str, role: str, content: str, sources=None):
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

    body = "".join(chunks).split("\n__SOURCES__:", 1)[0]
    assert body == "\n__STAGE__:searching\n\n__STAGE__:reranking\n\n__STAGE__:answering\nF = ma"
    assert chunks[3:5] == ["F =", " ma"]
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
        active_files=None,
    )


@pytest.mark.asyncio
async def test_prepare_stream_emits_stage_markers_in_order():
    """prepare_stream emits searching, reranking, answering markers before chunks and lean __SOURCES__ at end."""
    import json
    from services.rag_pipeline import RagPipelineService

    saved_calls: list[tuple] = []

    class FakeChain:
        async def astream(self, query: str):
            yield "Answer text"

    async def save_msg(session_id: str, role: str, content: str, sources=None):
        saved_calls.append((session_id, role, content, sources))

    doc = Document(
        page_content="Newton's second law states F = ma.",
        metadata={"filename": "ch1.pdf", "page": 3, "section": "Dynamics"},
    )

    pipeline = RagPipelineService(
        validate_subject=lambda s: "stem",
        verify_session=AsyncMock(),
        get_history=AsyncMock(return_value=[]),
        condense=AsyncMock(return_value="What is F=ma?"),
        condenser_llm_factory=lambda: object(),
        embed_query=AsyncMock(return_value=[0.1, 0.2]),
        query_vectors=AsyncMock(return_value={"matches": [{"metadata": {"text": doc.page_content, **doc.metadata}}]}),
        rerank=AsyncMock(return_value=[doc]),
        get_chain=lambda s, r: FakeChain(),
        save_message_fn=save_msg,
        rerank_enabled=True,
        chunk_size=20,
        chunk_delay=0.0,
    )

    stream = await pipeline.prepare_stream("What is F=ma?", "Physics", "sess-1", "user-1")
    chunks = [c async for c in stream]
    full_output = "".join(chunks)

    searching_idx = full_output.index("\n__STAGE__:searching\n")
    reranking_idx = full_output.index("\n__STAGE__:reranking\n")
    answering_idx = full_output.index("\n__STAGE__:answering\n")
    answer_idx = full_output.index("Answer text")
    sources_idx = full_output.index("\n__SOURCES__:")

    assert searching_idx < reranking_idx < answering_idx < answer_idx < sources_idx

    sources_json = full_output.split("\n__SOURCES__:", 1)[1]
    sources = json.loads(sources_json)
    assert sources == [
        {
            "index": 1,
            "filename": "ch1.pdf",
            "page": 4,
            "section": "Dynamics",
            "excerpt": "Newton's second law states F = ma.",
        }
    ]
    assert saved_calls == [
        ("sess-1", "user", "What is F=ma?", None),
        ("sess-1", "assistant", "Answer text", sources),
    ]


@pytest.mark.asyncio
async def test_prepare_stream_filters_pinecone_by_active_files():
    """Passing active_files adds filename $in filter to Pinecone query."""
    from services.rag_pipeline import RagPipelineService

    query_vectors = AsyncMock(return_value={"matches": []})

    class FakeChain:
        async def astream(self, query: str):
            yield "ok"

    pipeline = RagPipelineService(
        validate_subject=lambda s: "stem",
        verify_session=AsyncMock(),
        get_history=AsyncMock(return_value=[]),
        condense=AsyncMock(return_value="q"),
        condenser_llm_factory=lambda: object(),
        embed_query=AsyncMock(return_value=[0.1, 0.2]),
        query_vectors=query_vectors,
        rerank=AsyncMock(return_value=[]),
        get_chain=lambda s, r: FakeChain(),
        save_message_fn=AsyncMock(),
        rerank_enabled=False,
        chunk_delay=0.0,
    )

    stream = await pipeline.prepare_stream(
        "q",
        "Physics",
        "sess-1",
        "user-1",
        active_files=["ch1.pdf"],
    )
    _ = [c async for c in stream]

    query_vectors.assert_awaited_once_with(
        vector=[0.1, 0.2],
        top_k=pipeline._broad_top_k,
        filter={"subject": "Physics", "user_id": "user-1", "filename": {"$in": ["ch1.pdf"]}},
        namespace="",
    )


@pytest.mark.asyncio
async def test_prepare_stream_empty_active_files_yields_refusal_without_saving():
    """Empty active_files=[] yields refusal text without querying Pinecone or saving messages."""
    from services.rag_pipeline import RagPipelineService

    query_vectors = AsyncMock()
    save_msg = AsyncMock()

    pipeline = RagPipelineService(
        validate_subject=lambda s: "stem",
        verify_session=AsyncMock(),
        get_history=AsyncMock(),
        condense=AsyncMock(),
        condenser_llm_factory=Mock(),
        embed_query=AsyncMock(),
        query_vectors=query_vectors,
        rerank=AsyncMock(),
        get_chain=Mock(),
        save_message_fn=save_msg,
    )

    stream = await pipeline.prepare_stream(
        "What is gravity?",
        "Physics",
        "sess-1",
        "user-1",
        active_files=[],
    )
    output = "".join([c async for c in stream])

    assert len(output.strip()) > 0
    assert "__STAGE__:" not in output
    query_vectors.assert_not_awaited()
    save_msg.assert_not_awaited()


def test_ask_endpoint_empty_active_files_skips_quota_and_invalid_json_returns_400():
    """POST /ask/ skips quota on active_files='[]' and returns 400 on invalid JSON."""
    from main import app
    from services.auth import get_current_user

    quota_mock = AsyncMock(return_value=True)
    mock_pipeline = Mock()
    mock_pipeline.prepare_stream = AsyncMock()

    app.dependency_overrides[get_current_user] = lambda: "user-123"
    try:
        with (
            patch("api.user_qs.check_and_increment_quota", new=quota_mock),
            patch("api.user_qs.rag_pipeline", mock_pipeline),
        ):
            client = TestClient(app)

            empty_resp = client.post(
                "/ask/",
                data={
                    "user_query": "What is inertia?",
                    "subject": "Physics",
                    "session_id": "sess-99",
                    "active_files": "[]",
                },
            )
            assert empty_resp.status_code == 200
            assert len(empty_resp.text.strip()) > 0
            quota_mock.assert_not_awaited()
            mock_pipeline.prepare_stream.assert_not_awaited()

            bad_resp = client.post(
                "/ask/",
                data={
                    "user_query": "What is inertia?",
                    "subject": "Physics",
                    "session_id": "sess-99",
                    "active_files": "not-json",
                },
            )
            assert bad_resp.status_code == 400
            quota_mock.assert_not_awaited()
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_prepare_stream_expands_active_files_with_sanitized_ampersand():
    """active_files expands raw and sanitized filenames so Demo Math '&' matches '_' in Pinecone."""
    from services.rag_pipeline import RagPipelineService

    query_vectors = AsyncMock(return_value={"matches": []})

    class FakeChain:
        async def astream(self, _q):
            yield "ok"

    pipeline = RagPipelineService(
        validate_subject=lambda _s: "stem",
        verify_session=AsyncMock(),
        get_history=AsyncMock(return_value=[]),
        condense=AsyncMock(return_value="q"),
        condenser_llm_factory=lambda: None,
        embed_query=AsyncMock(return_value=[0.1, 0.2]),
        query_vectors=query_vectors,
        rerank=AsyncMock(),
        get_chain=lambda _s, _r: FakeChain(),
        save_message_fn=AsyncMock(),
        rerank_enabled=False,
        chunk_delay=0.0,
    )

    raw_name = "calculus-volume-1_-_WEB chap 3.1& 3.2-001.pdf"
    sanitized_name = "calculus-volume-1_-_WEB chap 3.1_ 3.2-001.pdf"

    stream = await pipeline.prepare_stream(
        "Explain limits",
        "Math",
        "gsess_1",
        "guest_demo_1",
        active_files=[raw_name],
    )
    _ = [c async for c in stream]

    query_vectors.assert_awaited_once_with(
        vector=[0.1, 0.2],
        top_k=pipeline._broad_top_k,
        filter={"subject": "Math", "filename": {"$in": [raw_name, sanitized_name]}},
        namespace="demo-samples",
    )


@pytest.mark.asyncio
async def test_prepare_stream_langgraph_v2_streams_custom_stages_and_filters_generate_final_only():
    """LangGraph v2 stream emits custom stages, filters to generate_final, persists, and emits __SOURCES__."""
    import json
    from langchain_core.messages import AIMessageChunk
    from services.rag_pipeline import RagPipelineService

    doc = Document(
        page_content="Newton's second law states F = ma.",
        metadata={"filename": "physics.pdf", "page": 3, "section": "Dynamics"},
    )
    saved_calls: list[tuple] = []

    class FakeGraph:
        async def astream(self, initial_state, *, stream_mode, version, config):
            yield {"type": "messages", "data": (AIMessageChunk(content="router thought"), {"langgraph_node": "agent"})}
            yield {"type": "custom", "data": {"status": "Searching textbook..."}}
            yield {"type": "messages", "data": (AIMessageChunk(content="refined query"), {"langgraph_node": "rewrite_query"})}
            yield {"type": "custom", "data": {"status": "Refining query..."}}
            yield {"type": "custom", "data": {"status": "Evaluating math..."}}
            yield {"type": "messages", "data": (AIMessageChunk(content="Final "), {"langgraph_node": "generate_final"})}
            yield {
                "type": "messages",
                "data": (
                    AIMessageChunk(content=[{"type": "text", "text": "answer."}]),
                    {"langgraph_node": "generate_final"},
                ),
            }
            yield {"type": "values", "data": {"retrieved_docs": [doc]}}

    async def save_msg(session_id: str, role: str, content: str, sources=None):
        saved_calls.append((session_id, role, content, sources))

    pipeline = RagPipelineService(
        validate_subject=lambda _s: "stem",
        verify_session=AsyncMock(),
        get_history=AsyncMock(return_value=[{"role": "user", "content": "Hi"}]),
        build_rag_agent_graph=lambda **_kwargs: FakeGraph(),
        save_message_fn=save_msg,
    )

    stream = await pipeline.prepare_stream("What is F=ma?", "Physics", "sess-1", "user-1")
    full_output = "".join([c async for c in stream])

    assert "\n__STAGE__:Searching textbook...\n" in full_output
    assert "\n__STAGE__:Refining query...\n" in full_output
    assert "\n__STAGE__:Evaluating math...\n" in full_output
    assert "router thought" not in full_output
    assert "refined query" not in full_output

    body, sources_json = full_output.split("\n__SOURCES__:", 1)
    assert body.endswith("Final answer.")
    sources = json.loads(sources_json)
    assert sources == [
        {
            "index": 1,
            "filename": "physics.pdf",
            "page": 4,
            "section": "Dynamics",
            "excerpt": "Newton's second law states F = ma.",
        }
    ]
    assert saved_calls == [
        ("sess-1", "user", "What is F=ma?", None),
        ("sess-1", "assistant", "Final answer.", sources),
    ]


@pytest.mark.asyncio
async def test_prepare_stream_langgraph_passes_v2_stream_mode_and_recursion_limit():
    """prepare_stream calls graph.astream with version='v2', custom+messages stream_mode, and recursion_limit=10."""
    from langchain_core.messages import AIMessageChunk
    from services.rag_pipeline import RagPipelineService

    captured: dict = {}

    class FakeGraph:
        async def astream(self, initial_state, **kwargs):
            captured["initial_state"] = initial_state
            captured["kwargs"] = kwargs
            yield {"type": "messages", "data": (AIMessageChunk(content="Hello!"), {"langgraph_node": "generate_final"})}
            yield {"type": "values", "data": {"retrieved_docs": []}}

    pipeline = RagPipelineService(
        validate_subject=lambda _s: "stem",
        verify_session=AsyncMock(),
        get_history=AsyncMock(return_value=[]),
        build_rag_agent_graph=lambda **_kwargs: FakeGraph(),
        save_message_fn=AsyncMock(),
    )

    stream = await pipeline.prepare_stream("Hi", "Physics", "sess-1", "user-1")
    output = "".join([c async for c in stream])

    assert output == "Hello!"
    assert "\n__SOURCES__:" not in output
    assert captured["kwargs"]["version"] == "v2"
    assert "custom" in captured["kwargs"]["stream_mode"]
    assert "messages" in captured["kwargs"]["stream_mode"]
    assert captured["kwargs"]["config"] == {"recursion_limit": 10}
    assert captured["initial_state"]["user_query"] == "Hi"
    assert captured["initial_state"]["subject"] == "Physics"
    assert captured["initial_state"]["user_id"] == "user-1"


@pytest.mark.asyncio
async def test_prepare_stream_langgraph_empty_active_files_skips_graph_and_save():
    """Empty active_files=[] yields EMPTY_SOURCES_REFUSAL without building/invoking the graph or saving."""
    from services.rag_pipeline import EMPTY_SOURCES_REFUSAL, RagPipelineService

    build_graph = Mock()
    save_msg = AsyncMock()

    pipeline = RagPipelineService(
        validate_subject=lambda _s: "stem",
        verify_session=AsyncMock(),
        get_history=AsyncMock(),
        build_rag_agent_graph=build_graph,
        save_message_fn=save_msg,
    )

    stream = await pipeline.prepare_stream(
        "What is gravity?",
        "Physics",
        "sess-1",
        "user-1",
        active_files=[],
    )
    output = "".join([c async for c in stream])

    assert output == EMPTY_SOURCES_REFUSAL
    build_graph.assert_not_called()
    save_msg.assert_not_awaited()
