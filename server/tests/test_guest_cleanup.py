"""Tests for 24-hour guest namespace cleanup and demo PDF indexing script."""

import asyncio
import time
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from config.demo_samples import DEMO_NAMESPACE
from config.models import EMBEDDING_DIMENSION
from services.guest_cleanup import cleanup_expired_guest_namespaces, run_periodic_cleanup


@pytest.mark.asyncio
async def test_cleanup_deletes_only_expired_guest_namespaces(monkeypatch):
    deleted = []
    queried_vectors = []
    now = time.time()

    class FakeIndex:
        async def describe_index_stats(self):
            return {"namespaces": {"": {}, "demo-samples": {}, "guest_old": {}, "guest_fresh": {}}}

        async def query(self, vector, top_k, include_metadata, namespace):
            queried_vectors.append(vector)
            ts = now - 90000 if namespace == "guest_old" else now - 60
            return {"matches": [{"metadata": {"uploaded_at": ts}}]}

        async def delete(self, delete_all, namespace):
            deleted.append(namespace)

    async def fake_index():
        return FakeIndex()

    monkeypatch.setattr("services.guest_cleanup.get_async_pinecone_index", fake_index)

    removed = await cleanup_expired_guest_namespaces(ttl_seconds=86400)
    assert removed == ["guest_old"]
    assert deleted == ["guest_old"]
    assert len(queried_vectors) == 2
    for vec in queried_vectors:
        assert len(vec) == EMBEDDING_DIMENSION
        assert any(v != 0.0 for v in vec)
        assert vec == [1.0] + [0.0] * (EMBEDDING_DIMENSION - 1)


@pytest.mark.asyncio
async def test_cleanup_isolates_per_namespace_errors(monkeypatch):
    queried = []
    deleted = []
    now = time.time()

    class FakeIndex:
        async def describe_index_stats(self):
            return {
                "namespaces": {
                    "guest_query_err": {},
                    "guest_delete_err": {},
                    "guest_ok_expired": {},
                    "guest_ok_fresh": {},
                }
            }

        async def query(self, vector, top_k, include_metadata, namespace):
            queried.append(namespace)
            if namespace == "guest_query_err":
                raise RuntimeError("pinecone query timeout")
            if namespace == "guest_ok_fresh":
                return {"matches": [{"metadata": {"uploaded_at": now - 60}}]}
            return {"matches": [{"metadata": {"uploaded_at": now - 90000}}]}

        async def delete(self, delete_all, namespace):
            if namespace == "guest_delete_err":
                raise RuntimeError("pinecone delete failed")
            deleted.append(namespace)

    async def fake_index():
        return FakeIndex()

    monkeypatch.setattr("services.guest_cleanup.get_async_pinecone_index", fake_index)

    removed = await cleanup_expired_guest_namespaces(ttl_seconds=86400)
    assert queried == [
        "guest_query_err",
        "guest_delete_err",
        "guest_ok_expired",
        "guest_ok_fresh",
    ]
    assert removed == ["guest_ok_expired"]
    assert deleted == ["guest_ok_expired"]


@pytest.mark.asyncio
async def test_cleanup_treats_empty_or_missing_timestamp_as_expired_and_skips_protected(monkeypatch):
    queried = []
    deleted = []
    now = time.time()

    class FakeIndex:
        async def describe_index_stats(self):
            return {
                "namespaces": {
                    "": {},
                    "demo-samples": {},
                    "guest_empty": {},
                    "guest_no_ts": {},
                    "guest_fresh": {},
                }
            }

        async def query(self, vector, top_k, include_metadata, namespace):
            queried.append(namespace)
            if namespace == "guest_empty":
                return {"matches": []}
            if namespace == "guest_no_ts":
                return {"matches": [{"metadata": {"filename": "notes.pdf"}}]}
            return {"matches": [{"metadata": {"uploaded_at": now - 60}}]}

        async def delete(self, delete_all, namespace):
            assert delete_all is True
            deleted.append(namespace)

    async def fake_index():
        return FakeIndex()

    monkeypatch.setattr("services.guest_cleanup.get_async_pinecone_index", fake_index)

    removed = await cleanup_expired_guest_namespaces(ttl_seconds=86400)
    assert removed == ["guest_empty", "guest_no_ts"]
    assert deleted == ["guest_empty", "guest_no_ts"]
    assert "" not in queried
    assert DEMO_NAMESPACE not in queried
    assert "" not in deleted
    assert DEMO_NAMESPACE not in deleted


@pytest.mark.asyncio
async def test_cleanup_calls_guest_store_purge_expired(monkeypatch):
    purge_calls = []

    class FakeIndex:
        async def describe_index_stats(self):
            return {"namespaces": {}}

    async def fake_index():
        return FakeIndex()

    monkeypatch.setattr("services.guest_cleanup.get_async_pinecone_index", fake_index)
    monkeypatch.setattr(
        "services.guest_cleanup.guest_store.purge_expired",
        lambda: purge_calls.append(True) or [],
    )

    removed = await cleanup_expired_guest_namespaces()
    assert removed == []
    assert purge_calls == [True]


@pytest.mark.asyncio
async def test_run_periodic_cleanup_logs_errors_and_continues(monkeypatch):
    calls = 0

    async def fake_cleanup(ttl_seconds=86400):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("transient failure")
        return []

    sleep_calls = 0

    async def fake_sleep(seconds):
        nonlocal sleep_calls
        sleep_calls += 1
        if sleep_calls >= 2:
            raise asyncio.CancelledError

    monkeypatch.setattr("services.guest_cleanup.cleanup_expired_guest_namespaces", fake_cleanup)
    monkeypatch.setattr("services.guest_cleanup.asyncio.sleep", fake_sleep)

    with pytest.raises(asyncio.CancelledError):
        await run_periodic_cleanup(interval_seconds=10)

    assert calls == 2
    assert sleep_calls == 2


@pytest.mark.asyncio
async def test_index_demo_pdfs_imports_and_processes_sample_pdfs(tmp_path, monkeypatch):
    from scripts import index_demo_pdfs

    expected = [
        ("World_History_Volume_1-WEB-001.pdf", "History"),
        ("calculus-volume-1_-_WEB chap 3.1& 3.2-001.pdf", "Math"),
        ("chemistry-2e_-_WEB-001.pdf", "Chemistry"),
    ]
    assert index_demo_pdfs.DEMO_PDFS == expected

    for filename, _ in expected:
        (tmp_path / filename).write_bytes(b"%PDF-1.4\nsample")

    recorded_calls = []

    async def fake_load_and_embed(files, subject, user_id, namespace="", record_file=True, **kwargs):
        assert len(files) == 1
        upload = files[0]
        content = await upload.read()
        assert content == b"%PDF-1.4\nsample"
        await upload.seek(0)
        assert upload.file.read() == b"%PDF-1.4\nsample"
        await upload.seek(0)
        recorded_calls.append((upload.filename, subject, user_id, namespace, record_file))
        return {"total_pages": 1, "flagged_pages": []}

    monkeypatch.setattr(index_demo_pdfs, "load_and_embed_documents", fake_load_and_embed)
    monkeypatch.setattr(index_demo_pdfs, "PDF_DIR", Path(tmp_path))

    await index_demo_pdfs.index_demo_pdfs()

    assert recorded_calls == [
        ("World_History_Volume_1-WEB-001.pdf", "History", DEMO_NAMESPACE, DEMO_NAMESPACE, False),
        ("calculus-volume-1_-_WEB chap 3.1& 3.2-001.pdf", "Math", DEMO_NAMESPACE, DEMO_NAMESPACE, False),
        ("chemistry-2e_-_WEB-001.pdf", "Chemistry", DEMO_NAMESPACE, DEMO_NAMESPACE, False),
    ]


def test_app_lifespan_starts_and_cancels_periodic_cleanup(monkeypatch):
    from fastapi.testclient import TestClient
    import main

    started = asyncio.Event()
    cancelled = False

    async def fake_periodic_cleanup():
        nonlocal cancelled
        started.set()
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            cancelled = True
            raise

    monkeypatch.setattr(main, "run_periodic_cleanup", fake_periodic_cleanup)

    with TestClient(main.app):
        assert started.is_set()

    assert cancelled is True

