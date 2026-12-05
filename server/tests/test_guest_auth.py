"""Tests for guest JWT authentication and POST /auth/guest endpoint."""

from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import jwt
import pytest
from fastapi.testclient import TestClient

from main import app
from services.auth import GUEST_JWT_SECRET, create_guest_token, get_current_user
from services.limiter import limiter


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    """Reset in-memory rate limiter between tests."""
    limiter.reset()
    yield
    limiter.reset()


def test_create_and_verify_guest_token():
    client = TestClient(app)
    res = client.post("/auth/guest")
    assert res.status_code == 200
    data = res.json()
    assert data["user_id"].startswith("guest_")
    assert "access_token" in data
    assert "expires_at" in data

    # Verify the issued token authenticates via get_current_user
    mock_request = Mock()
    mock_request.state = Mock()
    verified_user_id = get_current_user(
        mock_request, f"Bearer {data['access_token']}"
    )
    assert verified_user_id == data["user_id"]
    assert mock_request.state.user_id == data["user_id"]


def test_create_guest_token_claims_and_expiry():
    token_data = create_guest_token(ttl_hours=24)
    assert token_data["user_id"].startswith("guest_")
    payload = jwt.decode(
        token_data["access_token"],
        GUEST_JWT_SECRET,
        algorithms=["HS256"],
    )
    assert payload["sub"] == token_data["user_id"]
    assert payload["role"] == "guest"
    assert "iat" in payload
    assert "exp" in payload
    parsed_exp = datetime.fromisoformat(token_data["expires_at"])
    assert parsed_exp.tzinfo is not None


def test_reject_tampered_or_invalid_guest_jwt():
    client = TestClient(app)
    bad_role = jwt.encode(
        {"sub": "guest_123", "role": "authenticated"},
        GUEST_JWT_SECRET,
        algorithm="HS256",
    )
    res = client.get("/chat_sessions/", headers={"Authorization": f"Bearer {bad_role}"})
    assert res.status_code == 401

    bad_sub = jwt.encode(
        {"sub": "not_a_guest", "role": "guest"},
        GUEST_JWT_SECRET,
        algorithm="HS256",
    )
    res2 = client.get("/chat_sessions/", headers={"Authorization": f"Bearer {bad_sub}"})
    assert res2.status_code == 401


def test_reject_wrong_secret_and_expired_guest_jwt():
    client = TestClient(app)
    wrong_secret = jwt.encode(
        {"sub": "guest_123", "role": "guest"},
        "wrong-secret-key-for-testing-only-32b",
        algorithm="HS256",
    )
    res = client.get(
        "/chat_sessions/", headers={"Authorization": f"Bearer {wrong_secret}"}
    )
    assert res.status_code == 401

    expired = jwt.encode(
        {
            "sub": "guest_123",
            "role": "guest",
            "exp": datetime.now(timezone.utc) - timedelta(minutes=5),
        },
        GUEST_JWT_SECRET,
        algorithm="HS256",
    )
    res2 = client.get(
        "/chat_sessions/", headers={"Authorization": f"Bearer {expired}"}
    )
    assert res2.status_code == 401


def test_reject_guest_jwt_missing_exp_or_sub():
    client = TestClient(app)
    missing_exp = jwt.encode(
        {"sub": "guest_123", "role": "guest"},
        GUEST_JWT_SECRET,
        algorithm="HS256",
    )
    res_no_exp = client.get(
        "/chat_sessions/", headers={"Authorization": f"Bearer {missing_exp}"}
    )
    assert res_no_exp.status_code == 401

    missing_sub = jwt.encode(
        {
            "role": "guest",
            "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        },
        GUEST_JWT_SECRET,
        algorithm="HS256",
    )
    res_no_sub = client.get(
        "/chat_sessions/", headers={"Authorization": f"Bearer {missing_sub}"}
    )
    assert res_no_sub.status_code == 401


def test_post_auth_guest_rate_limit():
    client = TestClient(app)
    for _ in range(5):
        res = client.post("/auth/guest")
        assert res.status_code == 200

    res_limited = client.post("/auth/guest")
    assert res_limited.status_code == 429
