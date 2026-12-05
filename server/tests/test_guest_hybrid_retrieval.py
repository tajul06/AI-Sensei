"""Tests for dual-namespace hybrid retrieval and session ownership in RagPipelineService."""

from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from main import app
from services.auth import create_guest_token
from services.chat_history import verify_session_access
from services.guest_store import guest_store
from services.limiter import limiter
from services.rag_pipeline import RagPipelineService


def _make_service(
    query_vectors,
    captured_docs=None,
    rerank_enabled=False,
    verify_session=verify_session_access,
):
    async def fake_history(session_id):
        return []

    async def fake_condense(q, h, llm):
        return q

    async def fake_embed(q):
        return [0.1, 0.2]

    async def fake_save(sid, role, content, sources=None):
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
        verify_session=verify_session,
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
    sid = guest_store.create_session(uid, "Math")
    guest_store.record_uploaded_file(uid, "Math", "notes.pdf")

    svc = _make_service(fake_query_vectors)
    stream = await svc.prepare_stream("Explain derivatives", "Math", sid, uid)
    chunks = [c async for c in stream]

    namespaces = [ns for ns, _ in calls]
    assert "demo-samples" in namespaces
    assert uid in namespaces
    assert all(f == {"subject": "Math"} for _, f in calls)
    assert len(chunks) > 0
    full_stream = "".join(chunks)
    assert "An error occurred" not in full_stream
    assert "\n__SOURCES__:" in full_stream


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
    sid = guest_store.create_session(uid, "Math")
    svc = _make_service(fake_query_vectors)
    stream = await svc.prepare_stream("Explain integrals", "Math", sid, uid)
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

    svc = _make_service(fake_query_vectors, verify_session=AsyncMock())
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
    sid = guest_store.create_session(uid, "Math")
    guest_store.record_uploaded_file(uid, "Math", "notes.pdf")

    captured_docs = []
    svc = _make_service(fake_query_vectors, captured_docs=captured_docs)
    stream = await svc.prepare_stream("Explain limits", "Math", sid, uid)
    _ = [c async for c in stream]

    assert [d.page_content for d in captured_docs] == [
        "guest high",
        "shared doc",
        "demo low",
    ]


@pytest.mark.asyncio
async def test_guest_session_ownership_and_boundary_rejected_without_supabase(monkeypatch):
    async def fail_supabase():
        raise AssertionError("Supabase must not be called for guest session checks")

    monkeypatch.setattr("services.chat_history._get_supabase", fail_supabase)

    guest_a = create_guest_token()
    guest_b = create_guest_token()
    sid_a = guest_store.create_session(guest_a["user_id"], "Math")

    svc = _make_service(AsyncMock())

    # Guest passing a non-gsess_ UUID raises PermissionError
    with pytest.raises(PermissionError):
        await svc.prepare_stream(
            "Explain limits",
            "Math",
            "550e8400-e29b-41d4-a716-446655440000",
            guest_b["user_id"],
        )

    # Guest passing another guest's gsess_ ID raises PermissionError
    with pytest.raises(PermissionError):
        await svc.prepare_stream("Explain limits", "Math", sid_a, guest_b["user_id"])

    # Authenticated user passing a gsess_ ID raises PermissionError without touching Supabase
    with pytest.raises(PermissionError):
        await svc.prepare_stream("Explain limits", "Math", sid_a, "auth-user-123")

    # POST /ask/ returns HTTP 403 for both guest cross-session and non-gsess_ UUID
    limiter.reset()
    try:
        client = TestClient(app)
        res_uuid = client.post(
            "/ask/",
            headers={"Authorization": f"Bearer {guest_b['access_token']}"},
            data={
                "user_query": "Explain limits",
                "subject": "Math",
                "session_id": "550e8400-e29b-41d4-a716-446655440000",
            },
        )
        assert res_uuid.status_code == 403

        res_other_guest = client.post(
            "/ask/",
            headers={"Authorization": f"Bearer {guest_b['access_token']}"},
            data={
                "user_query": "Explain limits",
                "subject": "Math",
                "session_id": sid_a,
            },
        )
        assert res_other_guest.status_code == 403
    finally:
        limiter.reset()
