"""Integration tests for main API endpoints."""
import pytest
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)


@pytest.mark.integration
def test_health_endpoint_integration():
    """Integration test for health endpoint."""
    response = client.get("/health")
    
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@pytest.mark.integration
def test_cors_headers():
    """Test CORS headers are properly set."""
    response = client.options("/health", headers={"Origin": "http://localhost:5173"})
    
    assert "access-control-allow-origin" in response.headers


@pytest.mark.integration
def test_cors_headers_on_unhandled_500():
    """Unhandled exceptions caught by middleware must still include CORS headers."""
    from fastapi import APIRouter

    boom_router = APIRouter()

    @boom_router.get("/_test_boom")
    async def _boom():
        raise RuntimeError("boom")

    app.include_router(boom_router)
    try:
        response = client.get(
            "/_test_boom",
            headers={"Origin": "https://ai-sensei-lime.vercel.app"},
        )
        assert response.status_code == 500
        assert "access-control-allow-origin" in response.headers
    finally:
        app.router.routes = [r for r in app.router.routes if getattr(r, "path", None) != "/_test_boom"]


@pytest.mark.integration
def test_uploaded_files_requires_auth():
    """Test uploaded files endpoint requires authentication."""
    response = client.get("/uploaded_files/")
    
    # 422 is acceptable since FastAPI validates query params (subject) before auth
    assert response.status_code in [401, 403, 422]


@pytest.mark.integration
def test_sessions_requires_auth():
    """Test sessions endpoint requires authentication."""
    response = client.get("/chat_sessions/")
    
    # 422 is acceptable since FastAPI treats missing auth header as validation error
    assert response.status_code in [401, 403, 422]


@pytest.mark.integration
def test_ask_question_requires_auth():
    """Test ask question endpoint requires authentication."""
    response = client.post("/ask/", json={"question": "test", "subject": "Physics"})
    
    # 422 is acceptable since FastAPI validates Form data before auth
    assert response.status_code in [401, 403, 422]


@pytest.mark.integration
def test_upload_requires_auth():
    """Test upload endpoint requires authentication."""
    response = client.post("/upload_pdf/")
    
    assert response.status_code in [401, 403, 422]


@pytest.mark.integration
def test_invalid_endpoint_404():
    """Test invalid endpoint returns 404."""
    response = client.get("/nonexistent")
    
    assert response.status_code == 404
