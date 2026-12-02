# AI Sensei Backend Tests

Comprehensive test suite for the AI Sensei FastAPI backend.

## Quick Start

### Install dependencies with uv (recommended):
```bash
# Install uv if you haven't already
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install test dependencies
cd server
uv pip install -r requirements.txt
```

### Run tests:
```bash
# Run all unit tests (excludes integration tests)
pytest -m "not integration"

# Run specific test file
pytest tests/test_chat_sessions.py -v

# Run with coverage
pytest --cov=. --cov-report=html
```

## Test Structure

```
tests/
├── conftest.py                    # Shared fixtures and configuration
├── test_auth.py                   # Authentication service tests (5 tests) ✅
├── test_chat_sessions.py          # Chat session management tests (5 tests) ✅
├── test_document_processing.py    # Document loading and embedding tests (7 tests) ✅
├── test_fastapi.py                # Basic FastAPI integration tests (1 test) ✅
├── test_health.py                 # Health check endpoint tests (3 tests) ✅
├── test_integration_api.py        # Full API integration tests (7 tests)
├── test_pinecone_client.py        # Vector database client tests (4 tests)
├── test_query_pipeline.py         # RAG query pipeline tests (6 tests)
├── test_quota.py                  # User quota management tests (3 tests)
├── test_rate_limiting.py          # Rate limiting tests (3 tests) ✅
├── test_reranker.py               # Document reranking tests (3 tests) ✅
├── test_stream.py                 # LangChain streaming tests (3 tests)
└── test_subject_validation.py     # Subject validation tests (4 tests)
```

## Running Tests

### Run all unit tests (excludes integration tests):
```bash
pytest -m "not integration"
```

### Run all tests including integration tests:
```bash
pytest
```

### Run specific test file:
```bash
pytest tests/test_health.py -v
```

### Run with coverage:
```bash
pytest --cov=. --cov-report=html
```

### Run only fast tests (exclude slow and integration):
```bash
pytest -m "not slow and not integration"
```

## Test Categories

### Unit Tests (Default)
- Fast, isolated tests
- Mock external dependencies
- Run in CI on every commit
- Examples: `test_health.py`, `test_auth.py`

### Integration Tests (`@pytest.mark.integration`)
- Require external services (Supabase, Pinecone, Google AI)
- Skipped in CI by default
- Run manually with real credentials
- Examples: `test_integration_api.py`, parts of `test_reranker.py`

### Slow Tests (`@pytest.mark.slow`)
- Long-running tests
- Can be skipped for quick validation
- Examples: Large document processing tests

## Coverage Goals

- **Target**: 80%+ overall coverage
- **Core modules**: 90%+ coverage
  - `services/auth.py`
  - `services/chat_history.py`
  - `services/quota.py`
  - `api/*.py` endpoints

## CI/CD Integration

GitHub Actions workflow (`.github/workflows/ci.yml`) runs:
1. Unit tests on Python 3.11 and 3.12
2. Frontend build validation
3. Code linting (ruff, black, isort)
4. Security checks (safety)
5. Coverage reporting

## Key Test Coverage Areas

### 1. RAG Query Pipeline (Community 0)
- `test_query_pipeline.py`
- Prompt generation
- LLM chain initialization
- Document retrieval

### 2. Chat UI State (Community 1)
- `test_chat_sessions.py`
- Session creation and listing
- Message history retrieval

### 3. Document Processing (Community 4)
- `test_document_processing.py`
- PDF loading
- Text chunking
- Embedding generation

### 4. Authentication (Community 25)
- `test_auth.py`
- Token validation
- User retrieval

### 5. API Endpoints
- `test_integration_api.py`
- Health checks
- CORS configuration
- Auth protection

## Writing New Tests

### Unit Test Template:
```python
def test_feature_name():
    """Test description."""
    # Arrange
    input_data = "test"
    
    # Act
    result = function_to_test(input_data)
    
    # Assert
    assert result == expected_value
```

### Integration Test Template:
```python
@pytest.mark.integration
@pytest.mark.skipif(
    not os.environ.get("API_KEY"),
    reason="Requires API_KEY for integration test"
)
def test_integration_feature():
    """Integration test description."""
    # Test with real external services
    pass
```

## Common Fixtures

Defined in `conftest.py`:
- `mock_supabase_client` - Mock Supabase operations
- `mock_pinecone_index` - Mock vector database
- `mock_google_llm` - Mock LLM responses
- `sample_user` - Test user data
- `sample_session` - Test session data
- `valid_auth_header` - Mock auth header

## Environment Variables for Integration Tests

Required for integration tests (not needed for unit tests):
```bash
export GOOGLE_API_KEY="your-key"
export JINA_API_KEY="your-key"
export SUPABASE_URL="your-url"
export SUPABASE_KEY="your-key"
export PINECONE_API_KEY="your-key"
```
