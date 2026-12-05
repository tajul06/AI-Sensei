"""Tests for Pinecone namespace support and guest upload caps."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_core.documents import Document

from main import app
from services import load_vectorstore
from services.auth import create_guest_token
from services.guest_store import GuestStore, guest_store
from services.pinecone_client import query_pinecone_async


def test_guest_upload_rejects_oversized_file():
    guest = create_guest_token()
    client = TestClient(app)
    big_bytes = b"%PDF-1.4\n" + b"0" * (5 * 1024 * 1024 + 10)
    res = client.post(
        "/upload_pdf/",
        headers={"Authorization": f"Bearer {guest['access_token']}"},
        data={"subject": "Math"},
        files={"files": ("big.pdf", BytesIO(big_bytes), "application/pdf")},
    )
    assert res.status_code == 413


def test_guest_upload_rejects_more_than_2_files():
    guest = create_guest_token()
    uid = guest["user_id"]
    guest_store.record_uploaded_file(uid, "Math", "a.pdf")
    guest_store.record_uploaded_file(uid, "Math", "b.pdf")
    client = TestClient(app)
    res = client.post(
        "/upload_pdf/",
        headers={"Authorization": f"Bearer {guest['access_token']}"},
        data={"subject": "Math"},
        files={"files": ("c.pdf", BytesIO(b"%PDF-1.4\n"), "application/pdf")},
    )
    assert res.status_code == 400


def test_guest_upload_rejects_more_than_20_pages(tmp_path, monkeypatch):
    guest = create_guest_token()
    fake_pdf = tmp_path / "long.pdf"
    fake_pdf.write_bytes(b"%PDF-1.4\n")

    pinecone_spy = Mock(side_effect=AssertionError("Pinecone must not be initialized"))
    embed_spy = AsyncMock()
    record_spy = AsyncMock()
    cleanup_spy = AsyncMock()

    monkeypatch.setattr(load_vectorstore, "get_pinecone_index", pinecone_spy)
    monkeypatch.setattr(
        load_vectorstore,
        "save_uploaded_files_async",
        AsyncMock(return_value=[(str(fake_pdf), "long.pdf")]),
    )
    monkeypatch.setattr(
        load_vectorstore,
        "get_pdf_page_count_async",
        AsyncMock(return_value=21),
    )
    monkeypatch.setattr(load_vectorstore, "create_embeddings_async", embed_spy)
    monkeypatch.setattr(load_vectorstore, "record_uploaded_file", record_spy)
    monkeypatch.setattr(load_vectorstore, "cleanup_file_async", cleanup_spy)

    client = TestClient(app)
    res = client.post(
        "/upload_pdf/",
        headers={"Authorization": f"Bearer {guest['access_token']}"},
        data={"subject": "Math"},
        files={"files": ("long.pdf", BytesIO(b"%PDF-1.4\n"), "application/pdf")},
    )
    assert res.status_code == 400
    assert "20" in res.json()["message"]
    embed_spy.assert_not_awaited()
    record_spy.assert_not_awaited()
    cleanup_spy.assert_awaited_once_with(str(fake_pdf))


def test_guest_upload_passes_namespace_max_pages_and_extra_metadata():
    guest = create_guest_token()
    uid = guest["user_id"]
    mock_loader = AsyncMock(return_value={"total_pages": 2, "flagged_pages": []})

    with patch("api.upload_pdf.load_and_embed_documents", new=mock_loader):
        client = TestClient(app)
        res = client.post(
            "/upload_pdf/",
            headers={"Authorization": f"Bearer {guest['access_token']}"},
            data={"subject": "Math"},
            files={"files": ("notes.pdf", BytesIO(b"%PDF-1.4\nhello"), "application/pdf")},
        )

    assert res.status_code == 200
    mock_loader.assert_awaited_once()
    kwargs = mock_loader.call_args.kwargs
    assert kwargs["namespace"] == uid
    assert kwargs["max_pages"] == 20
    assert isinstance(kwargs["extra_metadata"], dict)
    assert isinstance(kwargs["extra_metadata"]["uploaded_at"], int)


@pytest.mark.asyncio
async def test_load_and_embed_documents_namespace_metadata_and_record_file(
    tmp_path, monkeypatch
):
    fake_pdf = tmp_path / "sample.pdf"
    fake_pdf.write_bytes(b"%PDF-1.4\n")

    upsert_calls = []

    class _FakeIndex:
        def upsert(self, **kwargs):
            upsert_calls.append(kwargs)

    record_spy = AsyncMock()

    monkeypatch.setattr(load_vectorstore, "get_pinecone_index", lambda: _FakeIndex())
    monkeypatch.setattr(
        load_vectorstore,
        "save_uploaded_files_async",
        AsyncMock(return_value=[(str(fake_pdf), "sample.pdf")]),
    )
    monkeypatch.setattr(
        load_vectorstore, "get_pdf_page_count_async", AsyncMock(return_value=1)
    )
    monkeypatch.setattr(
        load_vectorstore,
        "load_pdf_documents_async",
        AsyncMock(
            return_value=[
                Document(page_content="A" * 250, metadata={"page": 0}),
            ]
        ),
    )
    monkeypatch.setattr(
        load_vectorstore,
        "chunk_documents_async",
        AsyncMock(
            return_value=[
                Document(page_content="chunk text", metadata={"page": 0}),
            ]
        ),
    )
    monkeypatch.setattr(
        load_vectorstore,
        "create_embeddings_async",
        AsyncMock(return_value=[[0.1, 0.2]]),
    )
    monkeypatch.setattr(load_vectorstore, "record_uploaded_file", record_spy)
    monkeypatch.setattr(load_vectorstore, "cleanup_file_async", AsyncMock())

    upload = SimpleNamespace(
        filename="sample.pdf",
        content_type="application/pdf",
        file=BytesIO(b"pdf"),
    )

    await load_vectorstore.load_and_embed_documents(
        [upload],
        "Math",
        "guest_ns_test",
        namespace="demo-samples",
        extra_metadata={"uploaded_at": 1700000000},
        record_file=False,
    )

    assert len(upsert_calls) == 1
    assert upsert_calls[0]["namespace"] == "demo-samples"
    _vec_id, _vec, meta = upsert_calls[0]["vectors"][0]
    assert meta["uploaded_at"] == 1700000000
    assert meta["subject"] == "Math"
    assert meta["user_id"] == "guest_ns_test"
    record_spy.assert_not_awaited()


@pytest.mark.asyncio
async def test_query_pinecone_async_forwards_namespace():
    mock_index = AsyncMock()
    mock_index.query.return_value = {"matches": []}

    with patch(
        "services.pinecone_client.get_async_pinecone_index",
        new=AsyncMock(return_value=mock_index),
    ):
        vector = [0.1, 0.2]
        filter_dict = {"subject": "Math"}
        result = await query_pinecone_async(
            vector, top_k=5, filter=filter_dict, namespace="guest_123"
        )

    assert result == {"matches": []}
    mock_index.query.assert_awaited_once_with(
        vector=vector,
        top_k=5,
        include_metadata=True,
        filter=filter_dict,
        namespace="guest_123",
    )


def test_guest_store_atomic_upload_slot_reservation_and_concurrency():
    store = GuestStore()
    uid = "guest_reserve_test"

    assert store.reserve_upload_slots(uid, 1, max_files=2) == 1
    assert store.reserve_upload_slots(uid, 1, max_files=2) == 1
    assert store.reserve_upload_slots(uid, 1, max_files=2) == 0

    store.release_upload_slots(uid, 1)
    assert store.reserve_upload_slots(uid, 1, max_files=2) == 1
    store.release_upload_slots(uid, 2)

    uid_race = "guest_race_test"
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(
            pool.map(lambda _: store.reserve_upload_slots(uid_race, 1, max_files=2), range(12))
        )
    assert sum(results) == 2
    assert results.count(1) == 2
    assert results.count(0) == 10


@pytest.mark.asyncio
async def test_guest_concurrent_upload_requests_enforce_max_2_files():
    guest = create_guest_token()
    uid = guest["user_id"]
    entered = asyncio.Event()
    release = asyncio.Event()
    in_flight = 0

    async def slow_loader(files, subject, user_id, **kwargs):
        nonlocal in_flight
        in_flight += 1
        if in_flight >= 2:
            entered.set()
        await release.wait()
        guest_store.record_uploaded_file(user_id, subject, files[0].filename)
        return {"total_pages": 1, "flagged_pages": []}

    with patch("api.upload_pdf.load_and_embed_documents", new=slow_loader):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            headers = {"Authorization": f"Bearer {guest['access_token']}"}
            task1 = asyncio.create_task(
                client.post(
                    "/upload_pdf/",
                    headers=headers,
                    data={"subject": "Math"},
                    files={"files": ("f1.pdf", BytesIO(b"%PDF-1.4\n"), "application/pdf")},
                )
            )
            task2 = asyncio.create_task(
                client.post(
                    "/upload_pdf/",
                    headers=headers,
                    data={"subject": "Math"},
                    files={"files": ("f2.pdf", BytesIO(b"%PDF-1.4\n"), "application/pdf")},
                )
            )
            try:
                await asyncio.wait_for(entered.wait(), timeout=2.0)
                res3 = await client.post(
                    "/upload_pdf/",
                    headers=headers,
                    data={"subject": "Math"},
                    files={"files": ("f3.pdf", BytesIO(b"%PDF-1.4\n"), "application/pdf")},
                )
                assert res3.status_code == 400
            finally:
                release.set()

            res1, res2 = await asyncio.gather(task1, task2)
            assert res1.status_code == 200
            assert res2.status_code == 200

    assert guest_store.count_uploaded_files(uid) == 2
    assert guest_store._reserved_uploads.get(uid, 0) == 0


def test_guest_upload_releases_reserved_slot_on_oversize_or_failure():
    guest = create_guest_token()
    uid = guest["user_id"]
    client = TestClient(app)
    headers = {"Authorization": f"Bearer {guest['access_token']}"}

    big_bytes = b"%PDF-1.4\n" + b"0" * (5 * 1024 * 1024 + 10)
    res_413 = client.post(
        "/upload_pdf/",
        headers=headers,
        data={"subject": "Math"},
        files={"files": ("big.pdf", BytesIO(big_bytes), "application/pdf")},
    )
    assert res_413.status_code == 413
    assert guest_store._reserved_uploads.get(uid, 0) == 0

    with patch(
        "api.upload_pdf.load_and_embed_documents",
        new=AsyncMock(side_effect=RuntimeError("boom")),
    ):
        res_500 = client.post(
            "/upload_pdf/",
            headers=headers,
            data={"subject": "Math"},
            files={"files": ("bad.pdf", BytesIO(b"%PDF-1.4\n"), "application/pdf")},
        )
    assert res_500.status_code == 500
    assert guest_store._reserved_uploads.get(uid, 0) == 0

    with patch(
        "api.upload_pdf.load_and_embed_documents",
        new=AsyncMock(return_value={"total_pages": 1, "flagged_pages": []}),
    ):
        res_ok = client.post(
            "/upload_pdf/",
            headers=headers,
            data={"subject": "Math"},
            files={"files": ("ok.pdf", BytesIO(b"%PDF-1.4\n"), "application/pdf")},
        )
    assert res_ok.status_code == 200
