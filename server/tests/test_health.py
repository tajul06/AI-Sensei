"""Health check endpoint tests."""
import pytest
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)


def test_health_endpoint_returns_200():
    """Test health check returns 200 status."""
    response = client.get("/health")
    assert response.status_code == 200


def test_health_endpoint_response_format():
    """Test health check response has correct format."""
    response = client.get("/health")
    data = response.json()
    
    assert "status" in data
    assert data["status"] == "ok"


def test_health_endpoint_no_auth_required():
    """Test health check works without authentication."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
