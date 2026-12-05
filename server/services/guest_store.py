"""Ephemeral in-memory store for guest (Try Demo) sessions, files, and quotas."""

from datetime import datetime, timezone
import json
import logging
import threading
import time
import uuid

logger = logging.getLogger(__name__)

GUEST_TTL_SECONDS = 86400


def sanitize_sources(sources: list[dict] | None) -> list[dict]:
    """Return a JSON-safe list of source dicts, defaulting to [] on None or serialization error."""
    if not sources:
        return []
    try:
        serialized = json.loads(json.dumps(sources))
        return serialized if isinstance(serialized, list) else []
    except (TypeError, ValueError) as exc:
        logger.warning("Failed to serialize sources; defaulting to []: %s", exc)
        return []


def is_guest_user(user_id: str) -> bool:
    """Return True if the user_id belongs to an ephemeral guest user."""
    return isinstance(user_id, str) and user_id.startswith("guest_")


def is_guest_session(session_id: str) -> bool:
    """Return True if the session_id belongs to an ephemeral guest session."""
    return isinstance(session_id, str) and session_id.startswith("gsess_")


class GuestStore:
    """In-memory 24h TTL store for guest chat sessions, uploads, and quotas."""

    def __init__(self, ttl_seconds: float = GUEST_TTL_SECONDS) -> None:
        self.ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        self._expires_at: dict[str, float] = {}
        self._sessions: dict[str, dict] = {}
        self._user_sessions: dict[str, list[str]] = {}
        self._files: dict[str, dict] = {}
        self._user_files: dict[str, list[str]] = {}
        self._reserved_uploads: dict[str, int] = {}
        self._quotas: dict[str, int] = {}

    def _touch_user(self, user_id: str) -> None:
        self._expires_at.setdefault(user_id, time.time() + self.ttl_seconds)

    def create_session(self, user_id: str, subject: str) -> str:
        """Create an in-memory guest chat session and return its gsess_ ID."""
        session_id = f"gsess_{uuid.uuid4().hex}"
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock:
            self._touch_user(user_id)
            self._sessions[session_id] = {
                "id": session_id,
                "user_id": user_id,
                "subject": subject,
                "created_at": now_iso,
                "messages": [],
            }
            self._user_sessions.setdefault(user_id, []).append(session_id)
        return session_id

    def list_sessions(self, user_id: str) -> list[dict]:
        """List guest chat sessions for user_id, newest first."""
        with self._lock:
            session_ids = self._user_sessions.get(user_id, [])
            sessions = []
            for sid in reversed(session_ids):
                session = self._sessions.get(sid)
                if session is not None:
                    sessions.append(
                        {
                            "id": session["id"],
                            "subject": session["subject"],
                            "created_at": session["created_at"],
                        }
                    )
            return sessions

    def save_message(
        self,
        session_id: str,
        role: str,
        content: str,
        sources: list[dict] | None = None,
    ) -> None:
        """Append a message to an existing guest session."""
        now_iso = datetime.now(timezone.utc).isoformat()
        safe_sources = sanitize_sources(sources)
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return
            session["messages"].append(
                {
                    "role": role,
                    "content": content,
                    "sources": safe_sources,
                    "created_at": now_iso,
                }
            )

    def get_recent_messages(self, session_id: str, limit: int = 6) -> list[dict]:
        """Return up to `limit` most recent messages (oldest first) for a session."""
        if limit <= 0:
            return []
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return []
            return [
                {"role": m["role"], "content": m["content"]}
                for m in session["messages"][-limit:]
            ]

    def verify_session_owner(self, session_id: str, user_id: str) -> bool:
        """Return True iff session_id exists, is owned by user_id, and has not expired."""
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None or session["user_id"] != user_id:
                return False
            exp = self._expires_at.get(user_id)
            if exp is not None and exp <= time.time():
                return False
            return True

    def get_full_history(self, session_id: str, user_id: str) -> list[dict] | None:
        """Return full message history if session exists and is owned by user_id."""
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None or session["user_id"] != user_id:
                return None
            return [
                {
                    "role": m["role"],
                    "content": m["content"],
                    "sources": m.get("sources") or [],
                    "created_at": m["created_at"],
                }
                for m in session["messages"]
            ]

    def record_uploaded_file(self, user_id: str, subject: str, filename: str) -> dict:
        """Record an uploaded file for a guest user."""
        file_id = f"gfile_{uuid.uuid4().hex}"
        now_iso = datetime.now(timezone.utc).isoformat()
        record = {
            "id": file_id,
            "user_id": user_id,
            "subject": subject,
            "filename": filename,
            "uploaded_at": now_iso,
        }
        with self._lock:
            self._touch_user(user_id)
            self._files[file_id] = record
            self._user_files.setdefault(user_id, []).append(file_id)
        return dict(record)

    def get_uploaded_files(self, user_id: str, subject: str) -> list[dict]:
        """Return uploaded files for a guest user and subject, newest first."""
        with self._lock:
            file_ids = self._user_files.get(user_id, [])
            files = []
            for fid in reversed(file_ids):
                record = self._files.get(fid)
                if record is not None and record["subject"] == subject:
                    files.append(
                        {
                            "id": record["id"],
                            "filename": record["filename"],
                            "uploaded_at": record["uploaded_at"],
                        }
                    )
            return files

    def _count_uploaded_files_locked(self, user_id: str) -> int:
        return sum(
            1
            for fid in self._user_files.get(user_id, [])
            if fid in self._files
        )

    def count_uploaded_files(self, user_id: str) -> int:
        """Return total number of active uploaded files for a guest user."""
        with self._lock:
            return self._count_uploaded_files_locked(user_id)

    def reserve_upload_slots(self, user_id: str, count: int, max_files: int = 2) -> int:
        """Atomically reserve upload slots if within max_files, returning reserved count (0 if denied)."""
        if count <= 0:
            return 0
        with self._lock:
            self._touch_user(user_id)
            active = self._count_uploaded_files_locked(user_id)
            reserved = self._reserved_uploads.get(user_id, 0)
            if active + reserved + count > max_files:
                return 0
            self._reserved_uploads[user_id] = reserved + count
            return count

    def release_upload_slots(self, user_id: str, count: int) -> None:
        """Release previously reserved upload slots for a guest user."""
        if count <= 0:
            return
        with self._lock:
            current = self._reserved_uploads.get(user_id, 0)
            remaining = max(0, current - count)
            if remaining == 0:
                self._reserved_uploads.pop(user_id, None)
            else:
                self._reserved_uploads[user_id] = remaining

    def get_uploaded_file(self, user_id: str, file_id: str) -> dict | None:
        """Return metadata for an uploaded file owned by user_id without deleting it."""
        with self._lock:
            record = self._files.get(file_id)
            if record is None or record["user_id"] != user_id:
                return None
            return dict(record)

    def delete_uploaded_file(self, user_id: str, file_id: str) -> dict | None:
        """Delete an uploaded file owned by user_id and return its metadata, or None."""
        with self._lock:
            record = self._files.get(file_id)
            if record is None or record["user_id"] != user_id:
                return None
            self._files.pop(file_id)
            user_file_ids = self._user_files.get(user_id, [])
            if file_id in user_file_ids:
                user_file_ids.remove(file_id)
            return dict(record)

    def get_quota_used(self, user_id: str) -> int:
        """Return current in-memory question count for a guest user without incrementing."""
        with self._lock:
            return self._quotas.get(user_id, 0)

    def check_and_increment_quota(self, user_id: str, limit: int = 15) -> bool:
        """Check and increment in-memory question quota for a guest user."""
        with self._lock:
            self._touch_user(user_id)
            current = self._quotas.get(user_id, 0)
            if current >= limit:
                return False
            self._quotas[user_id] = current + 1
            return True

    def purge_expired(self, now: float | None = None) -> list[str]:
        """Remove all expired guest users and their associated data, returning their IDs."""
        current_time = time.time() if now is None else now
        with self._lock:
            expired_users = [
                uid for uid, exp in self._expires_at.items() if exp <= current_time
            ]
            for uid in expired_users:
                for sid in self._user_sessions.pop(uid, []):
                    self._sessions.pop(sid, None)
                for fid in self._user_files.pop(uid, []):
                    self._files.pop(fid, None)
                self._reserved_uploads.pop(uid, None)
                self._quotas.pop(uid, None)
                self._expires_at.pop(uid, None)
            return expired_users


guest_store = GuestStore()
