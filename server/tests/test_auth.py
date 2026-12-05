"""Authentication service tests."""
import pytest
from unittest.mock import Mock, patch, MagicMock
from services.auth import get_current_user
from fastapi import HTTPException


def test_get_current_user_invalid_format():
    """Test authentication fails with invalid token format."""
    mock_request = Mock()
    mock_request.state = Mock()
    
    with pytest.raises(HTTPException) as exc_info:
        get_current_user(mock_request, "invalid_token_format")
    
    assert exc_info.value.status_code == 401
    assert "Invalid authorization header" in str(exc_info.value.detail)


def test_get_current_user_no_bearer_prefix():
    """Test authentication fails without Bearer prefix."""
    mock_request = Mock()
    mock_request.state = Mock()
    
    with pytest.raises(HTTPException) as exc_info:
        get_current_user(mock_request, "just_a_token")
    
    assert exc_info.value.status_code == 401


@patch("services.auth.jwt.decode")
@patch("services.auth._jwks_client.get_signing_key_from_jwt")
def test_get_current_user_valid_token(mock_get_key, mock_decode):
    """Test authentication succeeds with valid token."""
    mock_request = Mock()
    mock_request.state = Mock()
    
    mock_key = Mock()
    mock_key.key = "test_key"
    mock_get_key.return_value = mock_key
    
    mock_decode.return_value = {"sub": "user123"}
    
    result = get_current_user(mock_request, "Bearer valid_token")
    
    assert result == "user123"
    assert mock_request.state.user_id == "user123"


@patch("services.auth.jwt.decode")
@patch("services.auth._jwks_client.get_signing_key_from_jwt")
def test_get_current_user_expired_token(mock_get_key, mock_decode):
    """Test authentication fails with expired token."""
    mock_request = Mock()
    mock_request.state = Mock()
    
    import jwt as jwt_module
    mock_decode.side_effect = jwt_module.ExpiredSignatureError("Token expired")
    
    with pytest.raises(HTTPException) as exc_info:
        get_current_user(mock_request, "Bearer expired_token")
    
    assert exc_info.value.status_code == 401
    assert "Invalid token" in str(exc_info.value.detail)


@patch("services.auth.jwt.decode")
@patch("services.auth._jwks_client.get_signing_key_from_jwt")
def test_get_current_user_invalid_token(mock_get_key, mock_decode):
    """Test authentication fails with invalid token."""
    mock_request = Mock()
    mock_request.state = Mock()
    
    import jwt as jwt_module
    mock_decode.side_effect = jwt_module.InvalidTokenError("Invalid token")
    
    with pytest.raises(HTTPException) as exc_info:
        get_current_user(mock_request, "Bearer invalid_token")
    
    assert exc_info.value.status_code == 401


@patch("services.auth._jwks_client.get_signing_key_from_jwt")
def test_get_current_user_jwks_client_error_returns_401(mock_get_key):
    """Test JWKS fetch/lookup errors return 401 instead of 500."""
    from jwt.exceptions import PyJWKClientError

    mock_request = Mock()
    mock_request.state = Mock()
    mock_get_key.side_effect = PyJWKClientError("Unable to find a signing key")

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(mock_request, "Bearer some.rs256.token")

    assert exc_info.value.status_code == 401
