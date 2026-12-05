"""Tests for score-preserving reranking in services.reranker."""
from unittest.mock import AsyncMock, Mock, patch

import httpx
import pytest
from langchain_core.documents import Document

from services.reranker import (
    _select_diverse_top_n,
    rerank_documents,
    rerank_documents_with_scores,
)


def _mock_async_client(post_side_effect=None, json_payload=None, json_side_effect=None):
    """Build an async context manager mock for httpx.AsyncClient."""
    response = Mock()
    response.raise_for_status = Mock()
    if json_side_effect is not None:
        response.json = Mock(side_effect=json_side_effect)
    else:
        response.json = Mock(return_value=json_payload)

    client = AsyncMock()
    if post_side_effect is not None:
        client.post = AsyncMock(side_effect=post_side_effect)
    else:
        client.post = AsyncMock(return_value=response)

    ctx = AsyncMock()
    ctx.__aenter__ = AsyncMock(return_value=client)
    ctx.__aexit__ = AsyncMock(return_value=False)
    return ctx, client


@pytest.mark.asyncio
async def test_rerank_documents_with_scores_returns_docs_and_top_score():
    docs = [
        Document(page_content="doc zero", metadata={"page": 1}),
        Document(page_content="doc one", metadata={"page": 1}),
        Document(page_content="doc two", metadata={"page": 2}),
    ]
    payload = {
        "results": [
            {"index": 2, "relevance_score": 0.91},
            {"index": 0, "relevance_score": 0.64},
            {"index": 1, "relevance_score": 0.12},
        ]
    }
    ctx, _ = _mock_async_client(json_payload=payload)

    with patch("services.reranker.httpx.AsyncClient", return_value=ctx):
        selected_docs, top_score = await rerank_documents_with_scores(
            "newton second law", docs, top_n=2, max_per_page=2
        )

    assert selected_docs == [docs[2], docs[0]]
    assert isinstance(top_score, float)
    assert top_score == pytest.approx(0.91)


@pytest.mark.asyncio
async def test_rerank_documents_with_scores_empty_docs_returns_empty_and_none():
    with patch("services.reranker.httpx.AsyncClient") as mock_client_cls:
        selected_docs, top_score = await rerank_documents_with_scores(
            "empty query", [], top_n=3
        )

    assert selected_docs == []
    assert top_score is None
    mock_client_cls.assert_not_called()


@pytest.mark.asyncio
async def test_rerank_documents_with_scores_http_error_falls_back():
    docs = [
        Document(page_content="p1 a", metadata={"page": 1}),
        Document(page_content="p1 b", metadata={"page": 1}),
        Document(page_content="p2 a", metadata={"page": 2}),
    ]
    ctx, _ = _mock_async_client(post_side_effect=httpx.HTTPError("Jina down"))

    with patch("services.reranker.httpx.AsyncClient", return_value=ctx):
        selected_docs, top_score = await rerank_documents_with_scores(
            "query", docs, top_n=2, max_per_page=1
        )

    expected = _select_diverse_top_n(docs, top_n=2, max_per_page=1)
    assert selected_docs == expected
    assert top_score is None


@pytest.mark.asyncio
async def test_rerank_documents_with_scores_value_error_falls_back():
    docs = [
        Document(page_content="p1 a", metadata={"page": 1}),
        Document(page_content="p2 a", metadata={"page": 2}),
    ]
    ctx, _ = _mock_async_client(json_side_effect=ValueError("bad json"))

    with patch("services.reranker.httpx.AsyncClient", return_value=ctx):
        selected_docs, top_score = await rerank_documents_with_scores(
            "query", docs, top_n=2, max_per_page=2
        )

    expected = _select_diverse_top_n(docs, top_n=2, max_per_page=2)
    assert selected_docs == expected
    assert top_score is None


@pytest.mark.asyncio
async def test_rerank_documents_is_backwards_compatible():
    docs = [
        Document(page_content="doc zero", metadata={"page": 1}),
        Document(page_content="doc one", metadata={"page": 2}),
    ]
    payload = {
        "results": [
            {"index": 1, "relevance_score": 0.85},
            {"index": 0, "relevance_score": 0.42},
        ]
    }
    ctx, _ = _mock_async_client(json_payload=payload)

    with patch("services.reranker.httpx.AsyncClient", return_value=ctx):
        result = await rerank_documents("query", docs, top_n=1)

    assert isinstance(result, list)
    assert result == [docs[1]]
