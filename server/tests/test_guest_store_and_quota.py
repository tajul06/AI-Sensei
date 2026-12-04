import time
import pytest
from services.guest_store import GuestStore, is_guest_user, is_guest_session
from services.quota import GUEST_QUESTION_LIMIT, check_and_increment_quota, get_quota_status


def test_guest_helpers():
    assert is_guest_user("guest_123") is True
    assert is_guest_user("user-uuid") is False
    assert is_guest_user("") is False
    assert is_guest_session("gsess_123") is True
    assert is_guest_session("sess-uuid") is False
    assert is_guest_session("") is False


def test_guest_store_session_and_messages():
    store = GuestStore(ttl_seconds=3600)
    sid = store.create_session("guest_1", "Math")
    assert sid.startswith("gsess_")
    sessions = store.list_sessions("guest_1")
    assert len(sessions) == 1
    assert sessions[0]["id"] == sid
    assert sessions[0]["subject"] == "Math"
    assert "created_at" in sessions[0]

    store.save_message(sid, "user", "What is a derivative?")
    store.save_message(sid, "assistant", "Rate of change.")
    recent = store.get_recent_messages(sid, limit=6)
    assert len(recent) == 2
    assert recent == [
        {"role": "user", "content": "What is a derivative?"},
        {"role": "assistant", "content": "Rate of change."},
    ]
    assert store.get_recent_messages(sid, limit=1) == [
        {"role": "assistant", "content": "Rate of change."},
    ]
    assert store.get_recent_messages(sid, limit=0) == []

    assert store.get_full_history(sid, "guest_2") is None
    assert store.get_full_history("gsess_missing", "guest_1") is None
    assert store.verify_session_owner(sid, "guest_1") is True
    assert store.verify_session_owner(sid, "guest_2") is False
    assert store.verify_session_owner("gsess_missing", "guest_1") is False

    # Expired session fails verify_session_owner even before purge_expired runs
    store._expires_at["guest_1"] = time.time() - 1
    assert store.verify_session_owner(sid, "guest_1") is False
    history = store.get_full_history(sid, "guest_1")
    assert history is not None
    assert len(history) == 2
    assert history[0]["role"] == "user"
    assert history[0]["content"] == "What is a derivative?"
    assert "created_at" in history[0]


def test_guest_store_uploaded_files():
    store = GuestStore(ttl_seconds=3600)
    rec1 = store.record_uploaded_file("guest_files", "Math", "calc.pdf")
    rec2 = store.record_uploaded_file("guest_files", "Physics", "mech.pdf")

    assert rec1["filename"] == "calc.pdf"
    assert rec1["subject"] == "Math"
    assert "id" in rec1
    assert "uploaded_at" in rec1

    assert store.count_uploaded_files("guest_files") == 2
    math_files = store.get_uploaded_files("guest_files", "Math")
    assert len(math_files) == 1
    assert math_files[0]["filename"] == "calc.pdf"
    assert set(math_files[0].keys()) == {"id", "filename", "uploaded_at"}

    # Cannot delete another user's file
    assert store.delete_uploaded_file("guest_other", rec1["id"]) is None
    assert store.count_uploaded_files("guest_files") == 2

    # Owner can delete and receives record dict
    deleted = store.delete_uploaded_file("guest_files", rec1["id"])
    assert deleted is not None
    assert deleted["subject"] == "Math"
    assert deleted["filename"] == "calc.pdf"
    assert store.count_uploaded_files("guest_files") == 1
    assert store.get_uploaded_files("guest_files", "Math") == []


def test_guest_store_purge_expired():
    store = GuestStore(ttl_seconds=10)
    sid = store.create_session("guest_old", "Math")
    store.save_message(sid, "user", "hi")
    store.record_uploaded_file("guest_old", "Math", "notes.pdf")
    assert store.check_and_increment_quota("guest_old", limit=15) is True

    sid_fresh = store.create_session("guest_fresh", "Math")
    # Not expired yet at current time
    assert store.purge_expired(now=time.time()) == []

    purged = store.purge_expired(now=time.time() + 20)
    assert "guest_old" in purged
    assert "guest_fresh" in purged
    assert store.list_sessions("guest_old") == []
    assert store.get_recent_messages(sid) == []
    assert store.get_full_history(sid, "guest_old") is None
    assert store.count_uploaded_files("guest_old") == 0
    assert store.list_sessions("guest_fresh") == []
    assert store.get_recent_messages(sid_fresh) == []


@pytest.mark.asyncio
async def test_guest_quota_enforces_15_without_supabase(monkeypatch):
    assert GUEST_QUESTION_LIMIT == 15

    async def fail_supabase():
        raise AssertionError("Supabase must not be called for guest users")

    monkeypatch.setattr("services.quota._get_supabase", fail_supabase)
    uid = "guest_quota_test"
    for _ in range(15):
        assert await check_and_increment_quota(uid) is True
    assert await check_and_increment_quota(uid) is False


@pytest.mark.asyncio
async def test_guest_get_quota_status(monkeypatch):
    async def fail_supabase():
        raise AssertionError("Supabase must not be called for guest users")

    monkeypatch.setattr("services.quota._get_supabase", fail_supabase)
    uid = "guest_quota_status_test"

    assert await get_quota_status(uid) == {
        "used": 0,
        "limit": GUEST_QUESTION_LIMIT,
        "is_guest": True,
    }
    assert await check_and_increment_quota(uid) is True
    assert await get_quota_status(uid) == {
        "used": 1,
        "limit": GUEST_QUESTION_LIMIT,
        "is_guest": True,
    }
    # Second read does not increment usage
    assert await get_quota_status(uid) == {
        "used": 1,
        "limit": GUEST_QUESTION_LIMIT,
        "is_guest": True,
    }


def test_guest_store_get_quota_used():
    store = GuestStore(ttl_seconds=3600)
    assert store.get_quota_used("guest_u") == 0
    assert store.check_and_increment_quota("guest_u", limit=15) is True
    assert store.get_quota_used("guest_u") == 1
