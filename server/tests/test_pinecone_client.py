"""Pinecone vector database client tests."""
import pytest
from unittest.mock import Mock, patch, AsyncMock
from services.pinecone_client import (
    get_pinecone_index,
    get_async_pinecone_index,
    query_pinecone_async
)


@patch("services.pinecone_client.Pinecone")
def test_get_pinecone_index_caching(mock_pinecone):
    """Test Pinecone index connection is cached."""
    mock_instance = Mock()
    mock_pinecone.return_value = mock_instance
    
    index1 = get_pinecone_index()
    index2 = get_pinecone_index()
    
    assert index1 is index2


@patch("services.pinecone_client.Pinecone")
def test_get_pinecone_index_initialization(mock_pinecone):
    """Test Pinecone index is properly initialized."""
    mock_instance = Mock()
    mock_index = Mock()
    mock_instance.Index.return_value = mock_index
    mock_pinecone.return_value = mock_instance
    
    result = get_pinecone_index()
    
    assert result is not None


@patch("services.pinecone_client.get_pinecone_index")
@patch("services.pinecone_client.PineconeAsyncio")
@pytest.mark.asyncio
async def test_get_async_pinecone_index(mock_pinecone_asyncio, mock_get_index):
    """Test async Pinecone index initialization."""
    # Mock the host URL
    mock_get_index.return_value = "https://test-index.pinecone.io"
    
    # Create mock for PineconeAsyncio instance
    mock_pc_instance = Mock()
    mock_pc_instance.__aenter__ = AsyncMock(return_value=mock_pc_instance)
    mock_pc_instance.__aexit__ = AsyncMock(return_value=None)
    mock_pinecone_asyncio.return_value = mock_pc_instance
    
    # Create mock for IndexAsyncio - returns a context manager immediately (not async)
    mock_index_ctx = Mock()
    mock_final_index = Mock()
    mock_index_ctx.__aenter__ = AsyncMock(return_value=mock_final_index)
    mock_index_ctx.__aexit__ = AsyncMock(return_value=None)
    
    # IndexAsyncio(host=...) returns the context manager immediately (sync call)
    mock_pc_instance.IndexAsyncio = Mock(return_value=mock_index_ctx)
    
    result = await get_async_pinecone_index()
    
    assert result is not None
    assert result is mock_final_index
    mock_pc_instance.IndexAsyncio.assert_called_once_with(host="https://test-index.pinecone.io")


@patch("services.pinecone_client.get_async_pinecone_index")
@pytest.mark.asyncio
async def test_query_pinecone_async_params(mock_get_index):
    """Test async Pinecone query with correct parameters."""
    mock_index_instance = AsyncMock()
    mock_index_instance.query.return_value = {"matches": []}
    mock_get_index.return_value = mock_index_instance
    
    vector = [0.1] * 768
    filter_dict = {"subject": "Physics"}
    
    result = await query_pinecone_async(vector, top_k=5, filter=filter_dict)
    
    assert result is not None
    mock_index_instance.query.assert_called_once_with(
        vector=vector,
        top_k=5,
        include_metadata=True,
        filter=filter_dict
    )
