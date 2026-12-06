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
├── conftest.py                         # Shared fixtures and configuration
├── test_agent_graph.py                 # Bounded LangGraph agent & routing tests
├── test_auth.py                        # Authentication service tests
├── test_chat_sessions.py               # Chat session management tests
├── test_concurrent_upload_collision.py # Concurrent PDF upload locking tests
├── test_document_processing.py         # Document loading and chunking tests
├── test_embedding_service.py           # Gemini embedding service tests
├── test_eval_query.py                  # Eval query endpoint tests
├── test_evaluate_math.py               # SymPy math tool safety & evaluation tests
├── test_fastapi.py                     # Basic FastAPI integration tests
├── test_guest_auth.py                  # Guest JWT issuance & verification tests
├── test_guest_cleanup.py               # Guest namespace cleanup tests
├── test_guest_hybrid_retrieval.py      # Guest demo + user namespace retrieval tests
├── test_guest_persistence.py           # Guest session/message persistence tests
├── test_guest_store_and_quota.py       # Guest in-memory store & quota tests
├── test_guest_upload_caps.py           # Guest PDF upload cap tests
├── test_health.py                      # Health check endpoint tests
├── test_ingestion_health.py            # Ingestion health & vision routing tests
├── test_integration_api.py             # Full API integration tests
├── test_memory_optimization.py         # Memory optimization & batching tests
├── test_path_traversal_security.py     # Filename sanitization & path traversal tests
├── test_pinecone_client.py             # Vector database client tests
├── test_query_pipeline.py              # RAG query pipeline tests
├── test_quota.py                       # User quota management tests
├── test_rag_citations.py               # Citation formatting & source emission tests
├── test_rag_pipeline.py                # RagPipelineService streaming tests
├── test_rate_limiting.py               # Rate limiting tests
├── test_reranker.py                    # Document reranking tests
├── test_reranker_scores.py             # Score-preserving reranker tests
├── test_security_standalone.py         # Standalone security validation tests
├── test_stream.py                      # LangChain streaming tests
├── test_subject_validation.py          # Subject validation tests
└── test_uploaded_files.py              # Uploaded files list/delete endpoint tests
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
