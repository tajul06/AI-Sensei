from fastapi import APIRouter, Request

from services.auth import create_guest_token
from services.limiter import limiter

router = APIRouter()


@router.post("/auth/guest")
@limiter.limit("5/hour")
async def issue_guest_token(request: Request):
    """Issue a temporary guest JWT for Try Demo mode."""
    return create_guest_token()
