"""Tests for guest routing in chat_history, uploaded_files, and demo samples."""

from unittest.mock import AsyncMock, Mock

import pytest
from fastapi.testclient import TestClient

from main import app
from services.auth import create_guest_token
from services.chat_history import (
    create_session,
    get_full_history,
    get_recent_messages,
    list_user_sessions,
    save_message,
)
from services.uploaded_files import (
    delete_uploaded_file,
    get_uploaded_files,
    record_uploaded_file,
)


@pytest.mark.asyncio
async def test_guest_chat_history_uses_guest_store(monkeypatch):
    async def fail_supabase():
        raise AssertionError("Supabase must not be called for guest")

    monkeypatch.setattr("services.chat_history._get_supabase", fail_supabase)
    sid = await create_session("guest_abc", "Math")
    assert sid.startswith("gsess_")
    await save_message(sid, "user", "hi")
    await save_message(sid, "assistant", "hello")
    sessions = await list_user_sessions("guest_abc")
    assert len(sessions) == 1
    recent = await get_recent_messages(sid, limit=6)
    assert len(recent) == 2
    assert recent[0]["content"] == "hi"
    assert recent[1]["content"] == "hello"
    history = await get_full_history(sid, "guest_abc")
    assert len(history) == 2

    with pytest.raises(PermissionError):
        await get_full_history(sid, "guest_other")


@pytest.mark.asyncio
async def test_guest_lists_demo_samples_and_cannot_delete_them(monkeypatch):
    async def fail_supabase():
        raise AssertionError("Supabase must not be called for guest")

    monkeypatch.setattr("services.uploaded_files._get_supabase", fail_supabase)
    files = await get_uploaded_files("guest_abc", "Math")
    assert any(f["id"].startswith("demo_") and f.get("readonly") is True for f in files)
    demo_id = files[0]["id"]
    token = create_guest_token()["access_token"]
    client = TestClient(app)
    res = client.delete(
        f"/uploaded_files/{demo_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_demo_sample_files_cover_math_chemistry_history():
    from config.demo_samples import DEMO_NAMESPACE, DEMO_SAMPLE_FILES

    assert DEMO_NAMESPACE == "demo-samples"
    assert set(DEMO_SAMPLE_FILES.keys()) == {"Math", "Chemistry", "History"}
    assert DEMO_SAMPLE_FILES["Math"][0]["id"] == "demo_math"
    assert (
        DEMO_SAMPLE_FILES["Math"][0]["filename"]
        == "calculus-volume-1_-_WEB chap 3.1& 3.2-001.pdf"
    )
    assert DEMO_SAMPLE_FILES["Chemistry"][0]["id"] == "demo_chemistry"
    assert DEMO_SAMPLE_FILES["Chemistry"][0]["filename"] == "chemistry-2e_-_WEB-001.pdf"
    assert DEMO_SAMPLE_FILES["History"][0]["id"] == "demo_history"
    assert (
        DEMO_SAMPLE_FILES["History"][0]["filename"]
        == "World_History_Volume_1-WEB-001.pdf"
    )
    for subject_files in DEMO_SAMPLE_FILES.values():
        assert subject_files[0]["readonly"] is True
        assert "uploaded_at" in subject_files[0]


@pytest.mark.asyncio
async def test_guest_upload_list_and_delete_file_uses_guest_store_and_namespace(
    monkeypatch,
):
    async def fail_supabase():
        raise AssertionError("Supabase must not be called for guest")

    mock_index = Mock()
    mock_index.delete = AsyncMock()
    monkeypatch.setattr("services.uploaded_files._get_supabase", fail_supabase)
    monkeypatch.setattr(
        "services.uploaded_files.get_async_pinecone_index",
        AsyncMock(return_value=mock_index),
    )

    guest_id = "guest_upload_delete_test"
    record = await record_uploaded_file(guest_id, "Math", "my_notes.pdf")
    assert record["id"].startswith("gfile_")

    files = await get_uploaded_files(guest_id, "Math")
    assert files[0]["id"] == "demo_math"
    assert any(f["id"] == record["id"] and f["filename"] == "my_notes.pdf" for f in files)

    deleted = await delete_uploaded_file(guest_id, record["id"])
    assert deleted is True
    mock_index.delete.assert_awaited_once_with(
        filter={"user_id": guest_id, "subject": "Math", "filename": "my_notes.pdf"},
        namespace=guest_id,
    )

    # Deleting again or deleting missing file returns False without calling Pinecone
    mock_index.delete.reset_mock()
    assert await delete_uploaded_file(guest_id, record["id"]) is False
    mock_index.delete.assert_not_called()


@pytest.mark.asyncio
async def test_guest_delete_keeps_file_in_guest_store_when_pinecone_fails(monkeypatch):
    mock_index = Mock()
    mock_index.delete = AsyncMock(side_effect=RuntimeError("pinecone down"))
    monkeypatch.setattr(
        "services.uploaded_files.get_async_pinecone_index",
        AsyncMock(return_value=mock_index),
    )

    guest_id = "guest_delete_failure_test"
    record = await record_uploaded_file(guest_id, "Math", "important.pdf")

    with pytest.raises(RuntimeError, match="pinecone down"):
        await delete_uploaded_file(guest_id, record["id"])

    files = await get_uploaded_files(guest_id, "Math")
    assert any(f["id"] == record["id"] for f in files)
