"""Rate limiting tests."""
import pytest
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)


def test_rate_limiter_configured():
    """Test rate limiter is configured in app."""
    assert hasattr(app.state, "limiter")
    assert app.state.limiter is not None


def test_rate_limit_key_function():
    """Test rate limit key function exists."""
    from main import get_user_key
    from unittest.mock import Mock
    
    mock_request = Mock()
    mock_request.state.user_id = "user123"
    
    key = get_user_key(mock_request)
    assert key == "user123"


def test_rate_limit_key_fallback():
    """Test rate limit key falls back to IP."""
    from main import get_user_key
    from unittest.mock import Mock
    
    mock_request = Mock()
    mock_request.state.user_id = None
    mock_request.client.host = "127.0.0.1"
    
    key = get_user_key(mock_request)
    assert key is not None
