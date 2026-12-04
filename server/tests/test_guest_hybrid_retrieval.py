"""Tests for dual-namespace hybrid retrieval in RagPipelineService."""

import pytest

from services.guest_store import guest_store
from services.rag_pipeline import RagPipelineService


def _make_service(query_vectors, captured_docs=None, rerank_enabled=False):
    async def fake_history(session_id):
        return []

    async def fake_condense(q, h, llm):
        return q

    async def fake_embed(q):
        return [0.1, 0.2]

    async def fake_save(sid, role, content):
        pass

    async def fake_rerank(q, docs, top_n):
        return docs

    class FakeChain:
        async def astream(self, inputs):
            yield "ok"

    def build_chain(subject, retriever):
        if captured_docs is not None:
            captured_docs.extend(retriever.invoke("ignored"))
        return FakeChain()

    return RagPipelineService(
        get_history=fake_history,
        condense=fake_condense,
        condenser_llm_factory=lambda: None,
        embed_query=fake_embed,
        query_vectors=query_vectors,
        rerank=fake_rerank,
        get_chain=build_chain,
        save_message_fn=fake_save,
        rerank_enabled=rerank_enabled,
        chunk_delay=0.0,
    )


@pytest.mark.asyncio
async def test_guest_hybrid_retrieval_queries_demo_and_guest_namespaces():
    calls = []

    async def fake_query_vectors(vector, top_k, filter, namespace=""):
        calls.append((namespace, filter))
        return {
            "matches": [
                {
                    "id": f"{namespace}_1",
                    "score": 0.9,
                    "metadata": {"text": f"from {namespace}"},
                }
            ]
        }

    uid = "guest_hybrid_1"
    guest_store.record_uploaded_file(uid, "Math", "notes.pdf")

    svc = _make_service(fake_query_vectors)
    stream = await svc.prepare_stream("Explain derivatives", "Math", "gsess_1", uid)
    chunks = [c async for c in stream]

    namespaces = [ns for ns, _ in calls]
    assert "demo-samples" in namespaces
    assert uid in namespaces
    assert all(f == {"subject": "Math"} for _, f in calls)
    assert len(chunks) > 0


@pytest.mark.asyncio
async def test_guest_without_uploads_queries_only_demo_namespace():
    calls = []

    async def fake_query_vectors(vector, top_k, filter, namespace=""):
        calls.append((namespace, filter))
        return {
            "matches": [
                {
                    "id": "demo_1",
                    "score": 0.85,
                    "metadata": {"text": "demo calculus text"},
                }
            ]
        }

    uid = "guest_no_uploads_1"
    svc = _make_service(fake_query_vectors)
    stream = await svc.prepare_stream("Explain integrals", "Math", "gsess_2", uid)
    chunks = [c async for c in stream]

    assert calls == [("demo-samples", {"subject": "Math"})]
    assert len(chunks) > 0


@pytest.mark.asyncio
async def test_authenticated_user_queries_default_namespace_with_user_filter():
    calls = []

    async def fake_query_vectors(vector, top_k, filter, namespace=""):
        calls.append((namespace, filter))
        return {
            "matches": [
                {
                    "id": "user_1",
                    "score": 0.95,
                    "metadata": {"text": "user notes"},
                }
            ]
        }

    svc = _make_service(fake_query_vectors)
    stream = await svc.prepare_stream("Explain limits", "Math", "sess_1", "user_123")
    chunks = [c async for c in stream]

    assert calls == [("", {"subject": "Math", "user_id": "user_123"})]
    assert len(chunks) > 0


@pytest.mark.asyncio
async def test_guest_hybrid_merges_deduplicates_and_sorts_by_score():
    async def fake_query_vectors(vector, top_k, filter, namespace=""):
        if namespace == "demo-samples":
            return {
                "matches": [
                    {"id": "shared_1", "score": 0.7, "metadata": {"text": "shared doc"}},
                    {"id": "demo_low", "score": 0.5, "metadata": {"text": "demo low"}},
                ]
            }
        return {
            "matches": [
                {"id": "shared_1", "score": 0.7, "metadata": {"text": "shared doc"}},
                {"id": "guest_high", "score": 0.95, "metadata": {"text": "guest high"}},
            ]
        }

    uid = "guest_hybrid_merge_1"
    guest_store.record_uploaded_file(uid, "Math", "notes.pdf")

    captured_docs = []
    svc = _make_service(fake_query_vectors, captured_docs=captured_docs)
    stream = await svc.prepare_stream("Explain limits", "Math", "gsess_3", uid)
    _ = [c async for c in stream]

    assert [d.page_content for d in captured_docs] == [
        "guest high",
        "shared doc",
        "demo low",
    ]
