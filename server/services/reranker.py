import httpx
from langchain_core.documents import Document
from config.settings import JINA_API_KEY

JINA_API_URL = "https://api.jina.ai/v1/rerank"
JINA_MODEL = "jina-reranker-v3.5"

def _select_diverse_top_n(
    ranked_docs: list[Document],
    top_n: int,
    max_per_page: int = 2,
) -> list[Document]:
    """Pick up to top_n docs while capping same-page duplicates before backfilling."""
    selected: list[Document] = []
    overflow: list[Document] = []
    page_counts: dict[object, int] = {}

    for doc in ranked_docs:
        page = (doc.metadata or {}).get("page")
        if page is not None and page_counts.get(page, 0) >= max_per_page:
            overflow.append(doc)
            continue
        selected.append(doc)
        if page is not None:
            page_counts[page] = page_counts.get(page, 0) + 1
        if len(selected) >= top_n:
            return selected

    for doc in overflow:
        selected.append(doc)
        if len(selected) >= top_n:
            break
    return selected


async def rerank_documents(
    query: str,
    docs: list[Document],
    top_n: int,
    max_per_page: int = 2,
) -> list[Document]:
    """
    Rerank documents using Jina's reranking API with per-page diversity.

    """
    if not docs:
        return docs

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                JINA_API_URL,
                headers={
                    "Authorization": f"Bearer {JINA_API_KEY}",
                    "Content-Type": "application/json",
                    },
                json={
                    "model": JINA_MODEL,
                    "query": query,
                    "documents": [doc.page_content for doc in docs],
                    "top_n": len(docs),
                },
            )
            response.raise_for_status()
            results = response.json()
    except (httpx.HTTPError ,ValueError) as e:
        print(f"Error occurred while reranking documents: {e}"  )
        return _select_diverse_top_n(docs, top_n=top_n, max_per_page=max_per_page)

    ranked_indices = [item["index"] for item in results.get("results", [])]
    ranked_docs = [docs[i] for i in ranked_indices]
    return _select_diverse_top_n(ranked_docs, top_n=top_n, max_per_page=max_per_page)
