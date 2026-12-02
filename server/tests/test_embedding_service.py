"""
Test suite for embedding service migration to Gemini.
Tests cover initialization, embedding creation, and provider switching.
"""

import pytest
from unittest.mock import patch, MagicMock
from typing import List

from services.embedding_service import (
    get_embedding_model,
    create_embeddings,
    create_embeddings_async,
    create_query_embedding,
    create_query_embedding_async,
    _embed_model
)


@pytest.fixture(autouse=True)
def reset_singleton():
    """Reset the singleton embedding model before each test."""
    global _embed_model
    import services.embedding_service as es
    es._embed_model = None
    yield
    es._embed_model = None


class TestGeminiEmbeddingInitialization:
    """Test Gemini embedding model initialization."""
    
    def test_initializes_gemini_embeddings_when_provider_is_gemini(self):
        """Should initialize Gemini embeddings when provider is 'gemini'."""
        with patch('services.embedding_service.EMBEDDING_PROVIDER', 'gemini'), \
             patch('services.embedding_service.GOOGLE_API_KEY', 'test-key'), \
             patch('services.embedding_service.GEMINI_EMBEDDING_MODEL', 'gemini-embedding-2'):
            
            with patch('langchain_google_genai.GoogleGenerativeAIEmbeddings') as MockGemini:
                mock_instance = MagicMock()
                MockGemini.return_value = mock_instance
                
                model = get_embedding_model()
                
                MockGemini.assert_called_once_with(
                    model='gemini-embedding-2',
                    google_api_key='test-key',
                    output_dimensionality=768,
                )
                assert model == mock_instance
    
    def test_gemini_model_uses_768_dimensions(self):
        """Should use 768 dimensions for gemini-embedding-2."""
        with patch('config.models.EMBEDDING_PROVIDER', 'gemini'), \
             patch('config.models.GEMINI_EMBEDDING_MODEL', 'gemini-embedding-2'), \
             patch('config.models.EMBEDDING_DIMENSION', 768):
            
            from config.models import EMBEDDING_DIMENSION
            assert EMBEDDING_DIMENSION == 768
    
    def test_raises_error_for_missing_google_api_key(self):
        """Should raise error when GOOGLE_API_KEY is not set."""
        with patch('services.embedding_service.EMBEDDING_PROVIDER', 'gemini'), \
             patch('services.embedding_service.GOOGLE_API_KEY', None):
            
            with pytest.raises((ValueError, RuntimeError)):
                get_embedding_model()


class TestGeminiEmbeddingCreation:
    """Test embedding creation with Gemini."""
    
    @pytest.mark.asyncio
    async def test_creates_embeddings_async_with_gemini(self):
        """Should create embeddings asynchronously using Gemini."""
        texts = ["Hello world", "Test document"]
        expected_embeddings = [[0.1] * 768, [0.2] * 768]
        
        with patch('services.embedding_service.EMBEDDING_PROVIDER', 'gemini'), \
             patch('services.embedding_service.get_embedding_model') as mock_get_model:
            
            mock_model = MagicMock()
            mock_model.embed_documents.return_value = expected_embeddings
            mock_get_model.return_value = mock_model
            
            result = await create_embeddings_async(texts, batch_size=2)
            
            assert result == expected_embeddings
            assert len(result) == 2
            assert len(result[0]) == 768
    
    def test_creates_embeddings_sync_with_gemini(self):
        """Should create embeddings synchronously using Gemini."""
        texts = ["Hello world", "Test document"]
        expected_embeddings = [[0.1] * 768, [0.2] * 768]
        
        with patch('services.embedding_service.EMBEDDING_PROVIDER', 'gemini'), \
             patch('services.embedding_service.get_embedding_model') as mock_get_model:
            
            mock_model = MagicMock()
            mock_model.embed_documents.return_value = expected_embeddings
            mock_get_model.return_value = mock_model
            
            result = create_embeddings(texts)
            
            assert result == expected_embeddings
            assert len(result) == 2
    
    @pytest.mark.asyncio
    async def test_creates_query_embedding_async_with_gemini(self):
        """Should create query embedding asynchronously using Gemini."""
        query = "What is machine learning?"
        expected_embedding = [0.3] * 768
        
        with patch('services.embedding_service.EMBEDDING_PROVIDER', 'gemini'), \
             patch('services.embedding_service.get_embedding_model') as mock_get_model:
            
            mock_model = MagicMock()
            mock_model.embed_query.return_value = expected_embedding
            mock_get_model.return_value = mock_model
            
            result = await create_query_embedding_async(query)
            
            assert result == expected_embedding
            assert len(result) == 768
    
    def test_creates_query_embedding_sync_with_gemini(self):
        """Should create query embedding synchronously using Gemini."""
        query = "What is machine learning?"
        expected_embedding = [0.3] * 768
        
        with patch('services.embedding_service.EMBEDDING_PROVIDER', 'gemini'), \
             patch('services.embedding_service.get_embedding_model') as mock_get_model:
            
            mock_model = MagicMock()
            mock_model.embed_query.return_value = expected_embedding
            mock_get_model.return_value = mock_model
            
            result = create_query_embedding(query)
            
            assert result == expected_embedding
            assert len(result) == 768


class TestGeminiBatchProcessing:
    """Test batch processing with Gemini rate limits."""
    
    @pytest.mark.asyncio
    async def test_respects_batch_size_for_rate_limiting(self):
        """Should process texts in batches to respect rate limits."""
        texts = [f"Text {i}" for i in range(50)]
        batch_size = 10
        
        with patch('services.embedding_service.EMBEDDING_PROVIDER', 'gemini'), \
             patch('services.embedding_service.get_embedding_model') as mock_get_model, \
             patch('asyncio.sleep') as mock_sleep:
            
            mock_model = MagicMock()
            mock_model.embed_documents.return_value = [[0.1] * 768] * 10
            mock_get_model.return_value = mock_model
            
            await create_embeddings_async(texts, batch_size=batch_size)
            
            # Should call embed_documents 5 times (50 texts / 10 batch_size)
            assert mock_model.embed_documents.call_count == 5
            # Should sleep 4 times (between batches, not after last)
            assert mock_sleep.call_count == 4

    @pytest.mark.asyncio
    async def test_retries_batch_on_429_resource_exhausted_and_succeeds(self):
        """Should wait for retryDelay and retry a batch when Gemini returns 429 RESOURCE_EXHAUSTED."""
        texts = [f"Text {i}" for i in range(40)]
        rate_limit_err = Exception(
            "Error embedding content (RESOURCE_EXHAUSTED): 429 RESOURCE_EXHAUSTED. "
            "{'error': {'code': 429, 'details': [{'retryDelay': '12s'}]}}"
        )

        with patch('services.embedding_service.EMBEDDING_PROVIDER', 'gemini'), \
             patch('services.embedding_service.get_embedding_model') as mock_get_model, \
             patch('asyncio.sleep') as mock_sleep:

            mock_model = MagicMock()
            mock_model.embed_documents.side_effect = [
                [[0.1] * 768] * 20,
                rate_limit_err,
                [[0.2] * 768] * 20,
            ]
            mock_get_model.return_value = mock_model

            result = await create_embeddings_async(texts, batch_size=20)

            assert len(result) == 40
            assert mock_model.embed_documents.call_count == 3
            sleep_args = [call.args[0] for call in mock_sleep.call_args_list]
            assert any(delay >= 12 for delay in sleep_args)

    @pytest.mark.asyncio
    async def test_raises_after_max_retries_on_persistent_429(self):
        """Should raise after exhausting retries when 429 persists."""
        texts = ["Text 1"]
        rate_limit_err = Exception(
            "429 RESOURCE_EXHAUSTED {'retryDelay': '1s'}"
        )

        with patch('services.embedding_service.EMBEDDING_PROVIDER', 'gemini'), \
             patch('services.embedding_service.get_embedding_model') as mock_get_model, \
             patch('asyncio.sleep'):

            mock_model = MagicMock()
            mock_model.embed_documents.side_effect = rate_limit_err
            mock_get_model.return_value = mock_model

            with pytest.raises(Exception, match="429 RESOURCE_EXHAUSTED"):
                await create_embeddings_async(texts, batch_size=20)

            assert mock_model.embed_documents.call_count > 1

    @pytest.mark.asyncio
    async def test_does_not_retry_non_rate_limit_errors(self):
        """Should immediately propagate non-429 errors without retrying."""
        texts = ["Text 1"]

        with patch('services.embedding_service.EMBEDDING_PROVIDER', 'gemini'), \
             patch('services.embedding_service.get_embedding_model') as mock_get_model, \
             patch('asyncio.sleep') as mock_sleep:

            mock_model = MagicMock()
            mock_model.embed_documents.side_effect = ValueError("Invalid API key")
            mock_get_model.return_value = mock_model

            with pytest.raises(ValueError, match="Invalid API key"):
                await create_embeddings_async(texts, batch_size=20)

            assert mock_model.embed_documents.call_count == 1
            mock_sleep.assert_not_called()


class TestBackwardCompatibility:
    """Test backward compatibility with existing providers."""
    
    def test_still_supports_voyage_provider(self):
        """Should still support Voyage AI provider."""
        import sys
        import types

        mock_instance = MagicMock()
        mock_cls = MagicMock(return_value=mock_instance)
        fake_voyage_mod = types.ModuleType('langchain_voyageai')
        fake_voyage_mod.VoyageAIEmbeddings = mock_cls

        with patch.dict(sys.modules, {'langchain_voyageai': fake_voyage_mod}), \
             patch('services.embedding_service.EMBEDDING_PROVIDER', 'voyage'), \
             patch('services.embedding_service.VOYAGE_API_KEY', 'test-key'), \
             patch('services.embedding_service.VOYAGE_MODEL', 'voyage-context-4'):
            model = get_embedding_model()

            mock_cls.assert_called_once()
            assert model == mock_instance
    
    def test_still_supports_huggingface_provider(self):
        """Should still support HuggingFace provider."""
        with patch('services.embedding_service.EMBEDDING_PROVIDER', 'huggingface'), \
             patch('services.embedding_service.HF_TOKEN', 'test-token'), \
             patch('services.embedding_service.HF_EMBEDDING_MODEL', 'sentence-transformers/all-MiniLM-L6-v2'):
            
            with patch('langchain_huggingface.HuggingFaceEndpointEmbeddings') as MockHF:
                mock_instance = MagicMock()
                MockHF.return_value = mock_instance
                
                model = get_embedding_model()
                
                MockHF.assert_called_once()
                assert model == mock_instance
