"""Pytest configuration and shared fixtures."""
import os

# Provide safe dummy defaults for CI environments where server/.env is absent.
for _env_var, _default_val in (
    ("PINECONE_API_KEY", "test-pinecone-key"),
    ("PINECONE_INDEX_NAME", "test-index"),
    ("GOOGLE_API_KEY", "test-google-key"),
    ("HF_TOKEN", "test-hf-token"),
    ("SUPABASE_URL", "https://example.supabase.co"),
    ("SUPABASE_SECRET_KEY", "test-supabase-secret"),
    ("JINA_API_KEY", "test-jina-key"),
    ("VOYAGE_API_KEY", "test-voyage-key"),
):
    os.environ.setdefault(_env_var, _default_val)

import pytest
from unittest.mock import Mock, AsyncMock, patch


@pytest.fixture
def mock_supabase_client():
    """Mock Supabase client for testing."""
    with patch("services.auth.supabase") as mock:
        mock_response = Mock()
        mock_response.data = []
        mock.table.return_value.select.return_value.eq.return_value.execute.return_value = mock_response
        yield mock


@pytest.fixture
def mock_pinecone_index():
    """Mock Pinecone index for testing."""
    with patch("services.pinecone_client.get_pinecone_index") as mock:
        mock_index = Mock()
        mock_index.query.return_value = {"matches": []}
        mock.return_value = mock_index
        yield mock


@pytest.fixture
def mock_google_llm():
    """Mock Google Generative AI LLM."""
    with patch("services.llm.ChatGoogleGenerativeAI") as mock:
        mock_llm = AsyncMock()
        mock_llm.astream.return_value = iter(["response chunk"])
        mock.return_value = mock_llm
        yield mock


@pytest.fixture
def sample_user():
    """Sample user data for testing."""
    return {
        "id": "test_user_123",
        "email": "test@example.com",
        "created_at": "2026-01-01T00:00:00Z"
    }


@pytest.fixture
def sample_session():
    """Sample session data for testing."""
    return {
        "id": "test_session_123",
        "user_id": "test_user_123",
        "subject": "diabetes",
        "created_at": "2026-01-01T00:00:00Z"
    }


@pytest.fixture
def sample_message():
    """Sample message data for testing."""
    return {
        "id": "test_message_123",
        "session_id": "test_session_123",
        "role": "user",
        "content": "What is diabetes?",
        "created_at": "2026-01-01T00:00:00Z"
    }


@pytest.fixture
def valid_auth_header():
    """Valid authentication header for testing."""
    return "Bearer mock_valid_token_12345"


@pytest.fixture
def mock_pdf_content():
    """Mock PDF content for testing."""
    return [
        Mock(page_content="Diabetes is a chronic condition.", metadata={"page": 1}),
        Mock(page_content="Type 1 and Type 2 are main types.", metadata={"page": 2})
    ]


@pytest.fixture(autouse=True)
def reset_caches():
    """Reset any module-level caches between tests."""
    yield
    # Add cache clearing logic here if needed
