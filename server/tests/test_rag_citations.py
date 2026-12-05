"""Tests for streaming source citations from RagPipelineService."""
import json
import pytest
from unittest.mock import AsyncMock, Mock
from langchain_core.documents import Document

from services.rag_pipeline import RagPipelineService


@pytest.mark.asyncio
async def test_prepare_stream_emits_sources_marker_at_end():
    """prepare_stream yields __SOURCES__ JSON payload after answer chunks."""
    docs = [
        Document(
            page_content="Newton's second law states F = ma.",
            metadata={"source": "physics.pdf", "page": 3},
        )
    ]

    async def fake_astream(_query):
        yield "Force equals "
        yield "mass times acceleration."

    fake_chain = Mock()
    fake_chain.astream = fake_astream

    service = RagPipelineService(
        validate_subject=lambda _s: "science",
        verify_session=AsyncMock(),
        top_k_for_group=lambda _g: 5,
        get_history=AsyncMock(return_value=[]),
        condense=AsyncMock(return_value="What is F=ma?"),
        condenser_llm_factory=lambda: None,
        embed_query=AsyncMock(return_value=[0.1, 0.2]),
        query_vectors=AsyncMock(
            return_value={
                "matches": [
                    {
                        "metadata": {
                            "text": "Newton's second law states F = ma.",
                            "source": "physics.pdf",
                            "page": 3,
                        }
                    }
                ]
            }
        ),
        rerank_enabled=False,
        get_chain=lambda _subj, _ret: fake_chain,
        save_message_fn=AsyncMock(),
        chunk_size=100,
        chunk_delay=0,
    )

    stream = await service.prepare_stream(
        user_query="What is F=ma?",
        subject="Physics",
        session_id="sess-1",
        user_id="user-1",
    )

    chunks = [c async for c in stream]
    full = "".join(chunks)

    assert "\n__SOURCES__:" in full
    answer_part, sources_part = full.split("\n__SOURCES__:", 1)
    assert answer_part == (
        "\n__STAGE__:searching\n\n__STAGE__:reranking\n\n__STAGE__:answering\n"
        "Force equals mass times acceleration."
    )
    parsed = json.loads(sources_part)
    assert parsed == [
        {
            "index": 1,
            "filename": "physics.pdf",
            "page": 4,
            "section": None,
            "excerpt": "Newton's second law states F = ma.",
        }
    ]
