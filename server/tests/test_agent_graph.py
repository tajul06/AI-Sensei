"""Unit tests for the bounded LangGraph agent StateGraph."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest
from langchain_core.documents import Document
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage


class FakeRouterChatModel(GenericFakeChatModel):
    """Fake chat model supporting bind_tools for offline router tests."""

    disable_streaming: bool = True

    def bind_tools(self, tools: Any, **kwargs: Any) -> "FakeRouterChatModel":
        return self


def _initial_state(
    user_query: str = "What is Newton's second law?",
    subject: str = "Physics",
    user_id: str = "user-1",
    active_files: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "messages": [HumanMessage(content=user_query)],
        "user_query": user_query,
        "current_query": user_query,
        "subject": subject,
        "user_id": user_id,
        "active_files": active_files,
        "history": [],
        "retrieved_docs": [],
        "top_score": None,
        "search_ran": False,
        "retries": 0,
        "math_results": [],
    }


@pytest.mark.asyncio
async def test_direct_answer_skips_tools_and_rewrite():
    """Direct answer (no tool calls) routes START -> agent -> generate_final -> END."""
    from services.agent_graph import build_rag_agent_graph

    embed_query = AsyncMock()
    query_vectors = AsyncMock(return_value={"matches": []})
    rerank_with_scores = AsyncMock(return_value=([], None))

    router_llm = FakeRouterChatModel(
        messages=iter([AIMessage(content="Hello! How can I help you study today?")])
    )
    final_llm = GenericFakeChatModel(
        messages=iter([AIMessage(content="Hello! Ask me any physics question.")])
    )

    graph = build_rag_agent_graph(
        embed_query=embed_query,
        query_vectors=query_vectors,
        rerank_with_scores=rerank_with_scores,
        router_llm_factory=lambda: router_llm,
        final_llm_factory=lambda: final_llm,
    )

    result = await graph.ainvoke(
        _initial_state(user_query="Hi there"),
        config={"recursion_limit": 10},
    )

    embed_query.assert_awaited_once()
    query_vectors.assert_awaited_once()
    rerank_with_scores.assert_awaited_once()
    assert result["search_ran"] is False
    assert result["retries"] == 0
    assert result["messages"][-1].content == "Hello! Ask me any physics question."


@pytest.mark.asyncio
async def test_textbook_search_good_score_no_rewrite():
    """Good score (top_score >= 0.35) goes straight to generate_final without rewrite."""
    from services.agent_graph import build_rag_agent_graph

    embed_query = AsyncMock(return_value=[0.1, 0.2, 0.3])
    query_vectors = AsyncMock(
        return_value={
            "matches": [
                {
                    "id": "m1",
                    "score": 0.85,
                    "metadata": {
                        "text": "Force equals mass times acceleration (F = ma).",
                        "filename": "physics.pdf",
                        "page": 4,
                    },
                }
            ]
        }
    )
    doc = Document(
        page_content="Force equals mass times acceleration (F = ma).",
        metadata={"filename": "physics.pdf", "page": 4},
    )
    rerank_with_scores = AsyncMock(return_value=([doc], 0.82))

    router_llm = FakeRouterChatModel(
        messages=iter(
            [
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "search_textbook",
                            "args": {"query": "Newton's second law"},
                            "id": "call_1",
                            "type": "tool_call",
                        }
                    ],
                )
            ]
        )
    )
    final_llm = GenericFakeChatModel(
        messages=iter([AIMessage(content="Newton's second law states F = ma [1].")])
    )

    graph = build_rag_agent_graph(
        embed_query=embed_query,
        query_vectors=query_vectors,
        rerank_with_scores=rerank_with_scores,
        router_llm_factory=lambda: router_llm,
        final_llm_factory=lambda: final_llm,
        rerank_enabled=True,
    )

    result = await graph.ainvoke(
        _initial_state(user_query="What is Newton's second law?"),
        config={"recursion_limit": 10},
    )

    embed_query.assert_awaited_once()
    query_vectors.assert_awaited_once()
    rerank_with_scores.assert_awaited_once()
    assert result["search_ran"] is True
    assert result["top_score"] == pytest.approx(0.82)
    assert result["retries"] == 0
    assert len(result["retrieved_docs"]) == 1
    assert result["messages"][-1].content == "Newton's second law states F = ma [1]."


@pytest.mark.asyncio
async def test_low_score_triggers_single_bounded_retry():
    """Low score (< 0.35) triggers rewrite_query once, then bounds retries to 1."""
    from services.agent_graph import build_rag_agent_graph

    embed_query = AsyncMock(return_value=[0.1, 0.2, 0.3])
    query_vectors = AsyncMock(
        return_value={
            "matches": [
                {
                    "id": "m1",
                    "score": 0.4,
                    "metadata": {
                        "text": "Kinematics describes motion.",
                        "filename": "physics.pdf",
                        "page": 0,
                    },
                }
            ]
        }
    )
    doc1 = Document(
        page_content="Kinematics describes motion.",
        metadata={"filename": "physics.pdf", "page": 0},
    )
    doc2 = Document(
        page_content="Acceleration is the rate of change of velocity.",
        metadata={"filename": "physics.pdf", "page": 2},
    )
    rerank_with_scores = AsyncMock(side_effect=[([doc1], 0.20), ([doc2], 0.25)])

    # Call 1 (agent): search_textbook -> top_score=0.20 -> check_retrieval_quality -> rewrite_query
    # Call 2 (rewrite_query): returns sharper query
    # Call 3 (agent): search_textbook -> top_score=0.25 -> check_retrieval_quality -> generate_final (retries==1)
    router_llm = FakeRouterChatModel(
        messages=iter(
            [
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "search_textbook",
                            "args": {"query": "motion"},
                            "id": "call_1",
                            "type": "tool_call",
                        }
                    ],
                ),
                AIMessage(content="acceleration rate of change of velocity"),
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "search_textbook",
                            "args": {"query": "acceleration rate of change of velocity"},
                            "id": "call_2",
                            "type": "tool_call",
                        }
                    ],
                ),
            ]
        )
    )
    final_llm = GenericFakeChatModel(
        messages=iter([AIMessage(content="Acceleration is the rate of change of velocity [1].")])
    )

    graph = build_rag_agent_graph(
        embed_query=embed_query,
        query_vectors=query_vectors,
        rerank_with_scores=rerank_with_scores,
        router_llm_factory=lambda: router_llm,
        final_llm_factory=lambda: final_llm,
        rerank_enabled=True,
    )

    result = await graph.ainvoke(
        _initial_state(user_query="Explain acceleration"),
        config={"recursion_limit": 10},
    )

    assert rerank_with_scores.await_count == 2
    assert result["search_ran"] is True
    assert result["retries"] == 1
    assert result["top_score"] == pytest.approx(0.25)
    assert result["current_query"] == "acceleration rate of change of velocity"
    assert result["messages"][-1].content == "Acceleration is the rate of change of velocity [1]."


@pytest.mark.asyncio
async def test_math_tool_only_does_not_trigger_rewrite():
    """Calling evaluate_math leaves search_ran=False and skips rewrite_query."""
    from services.agent_graph import build_rag_agent_graph

    embed_query = AsyncMock()
    query_vectors = AsyncMock(return_value={"matches": []})
    rerank_with_scores = AsyncMock(return_value=([], None))

    router_llm = FakeRouterChatModel(
        messages=iter(
            [
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "evaluate_math",
                            "args": {"expression": "diff(x**3, x)"},
                            "id": "math_1",
                            "type": "tool_call",
                        }
                    ],
                )
            ]
        )
    )
    final_llm = GenericFakeChatModel(
        messages=iter([AIMessage(content="The derivative of x^3 is 3*x**2.")])
    )

    graph = build_rag_agent_graph(
        embed_query=embed_query,
        query_vectors=query_vectors,
        rerank_with_scores=rerank_with_scores,
        router_llm_factory=lambda: router_llm,
        final_llm_factory=lambda: final_llm,
    )

    result = await graph.ainvoke(
        _initial_state(user_query="What is the derivative of x^3?", subject="Math"),
        config={"recursion_limit": 10},
    )

    embed_query.assert_awaited_once()
    query_vectors.assert_awaited_once()
    rerank_with_scores.assert_awaited_once()
    assert result["search_ran"] is False
    assert result["retries"] == 0
    assert result["math_results"] == ["3*x**2"]
    assert result["messages"][-1].content == "The derivative of x^3 is 3*x**2."


@pytest.mark.asyncio
async def test_v2_stream_emits_custom_statuses_and_generate_final_metadata():
    """astream(version='v2') emits custom status events and tags final chunks with generate_final."""
    from services.agent_graph import build_rag_agent_graph

    embed_query = AsyncMock(return_value=[0.1, 0.2])
    query_vectors = AsyncMock(
        return_value={
            "matches": [
                {
                    "id": "m1",
                    "score": 0.5,
                    "metadata": {
                        "text": "Derivative rules.",
                        "filename": "calc.pdf",
                        "page": 1,
                    },
                }
            ]
        }
    )
    doc = Document(
        page_content="Derivative rules.",
        metadata={"filename": "calc.pdf", "page": 1},
    )
    rerank_with_scores = AsyncMock(side_effect=[([doc], 0.15), ([doc], 0.80)])

    router_llm = FakeRouterChatModel(
        messages=iter(
            [
                # Turn 1: agent calls both search_textbook and evaluate_math
                AIMessage(
                    content="Searching and calculating...",
                    tool_calls=[
                        {
                            "name": "search_textbook",
                            "args": {"query": "power rule"},
                            "id": "call_s1",
                            "type": "tool_call",
                        },
                        {
                            "name": "evaluate_math",
                            "args": {"expression": "diff(x**2, x)"},
                            "id": "call_m1",
                            "type": "tool_call",
                        },
                    ],
                ),
                # Turn 2: rewrite_query
                AIMessage(content="derivative power rule x squared"),
                # Turn 3: agent retries search_textbook
                AIMessage(
                    content="Retrying search...",
                    tool_calls=[
                        {
                            "name": "search_textbook",
                            "args": {"query": "derivative power rule x squared"},
                            "id": "call_s2",
                            "type": "tool_call",
                        }
                    ],
                ),
            ]
        )
    )
    final_llm = GenericFakeChatModel(
        messages=iter([AIMessage(content="The derivative is 2*x [1].")])
    )

    graph = build_rag_agent_graph(
        embed_query=embed_query,
        query_vectors=query_vectors,
        rerank_with_scores=rerank_with_scores,
        router_llm_factory=lambda: router_llm,
        final_llm_factory=lambda: final_llm,
        rerank_enabled=True,
    )

    custom_events: list[dict[str, Any]] = []
    final_chunks: list[str] = []

    async for part in graph.astream(
        _initial_state(user_query="Differentiate x^2", subject="Math"),
        stream_mode=["custom", "messages"],
        version="v2",
        config={"recursion_limit": 10},
    ):
        if part["type"] == "custom":
            custom_events.append(part["data"])
        elif part["type"] == "messages":
            chunk, metadata = part["data"]
            if metadata.get("langgraph_node") == "generate_final" and getattr(chunk, "content", None):
                final_chunks.append(chunk.content)

    assert {"status": "Searching textbook..."} in custom_events
    assert {"status": "Evaluating math..."} in custom_events
    assert {"status": "Refining query..."} in custom_events
    assert "".join(final_chunks) == "The derivative is 2*x [1]."
