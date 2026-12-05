from datetime import datetime, timedelta, timezone
import uuid

import jwt
from jwt import PyJWKClient
from fastapi import Header, HTTPException, Request

from config.settings import GUEST_JWT_SECRET, SUPABASE_URL
from services.guest_store import is_guest_user

_jwks_client = PyJWKClient(f"{SUPABASE_URL}/auth/v1/.well-known/jwks.json")


def create_guest_token(ttl_hours: int = 24) -> dict:
    """Issue a signed HS256 JWT for an ephemeral guest user."""
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(hours=ttl_hours)
    user_id = f"guest_{uuid.uuid4()}"
    payload = {
        "sub": user_id,
        "role": "guest",
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, GUEST_JWT_SECRET, algorithm="HS256")
    return {
        "access_token": token,
        "user_id": user_id,
        "expires_at": expires_at.isoformat(),
    }


def get_current_user(request: Request, authorization: str = Header(...)) -> str:
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Invalid authorization header")

    token = authorization.removeprefix("Bearer ")

    try:
        header = jwt.get_unverified_header(token)
    except jwt.InvalidTokenError:
        header = {}

    if header.get("alg") == "HS256":
        try:
            payload = jwt.decode(
                token,
                GUEST_JWT_SECRET,
                algorithms=["HS256"],
                options={"require": ["exp", "sub"]},
            )
        except jwt.InvalidTokenError as e:
            raise HTTPException(status_code=401, detail=f"Invalid token: {str(e)}")

        user_id = payload.get("sub", "")
        if payload.get("role") != "guest" or not is_guest_user(user_id):
            raise HTTPException(status_code=401, detail="Invalid guest token")

        request.state.user_id = user_id
        return user_id

    try:
        signing_key = _jwks_client.get_signing_key_from_jwt(token)
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["ES256", "RS256"],
            audience="authenticated",
        )
    except jwt.PyJWTError as e:
        raise HTTPException(status_code=401, detail=f"Invalid token: {str(e)}")
    user_id = payload.get("sub")
    request.state.user_id = user_id  # Store user_id in request state for later use
    return user_id