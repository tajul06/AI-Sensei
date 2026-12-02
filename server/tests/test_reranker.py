import os
import pytest
import httpx


JINA_RERANK_URL = "https://api.jina.ai/v1/rerank"
JINA_RERANK_MODEL = "jina-reranker-v3.5"

QUERY = "what is diabetes"
DOCUMENTS = [
    "Diabetes is a chronic condition that affects how your body turns food into energy.",
    "The French Revolution began in 1789 and reshaped European politics.",
    "Symptoms of diabetes include increased thirst, frequent urination, and fatigue.",
]


def test_httpx_import():
    """Test that httpx is available."""
    assert httpx is not None


def test_documents_structure():
    """Test that test data is properly structured."""
    assert len(DOCUMENTS) == 3
    assert QUERY == "what is diabetes"
    assert JINA_RERANK_MODEL == "jina-reranker-v3.5"


@pytest.mark.skipif(
    not os.environ.get("JINA_API_KEY"),
    reason="Requires JINA_API_KEY for integration test"
)
@pytest.mark.integration
@pytest.mark.asyncio
async def test_jina_rerank_integration():
    """Integration test with real Jina API (skipped in CI)."""
    jina_api_key = os.environ.get("JINA_API_KEY")
    
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            JINA_RERANK_URL,
            headers={
                "Authorization": f"Bearer {jina_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": JINA_RERANK_MODEL,
                "query": QUERY,
                "documents": DOCUMENTS,
                "top_n": len(DOCUMENTS),
            },
        )
    
    assert response.status_code == 200
    result = response.json()
    assert "results" in result
    assert len(result["results"]) > 0