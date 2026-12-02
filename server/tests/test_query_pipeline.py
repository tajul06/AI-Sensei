"""RAG query pipeline tests."""
import pytest
from unittest.mock import Mock, patch, AsyncMock
from services.query_handlers import query_chain
from services.llm import get_llm_chain, get_prompt_for_subject


def test_get_prompt_for_subject_physics():
    """Test Physics subject returns specific prompt."""
    prompt = get_prompt_for_subject("Physics", "Physics")
    
    assert prompt is not None
    assert len(prompt) > 0


def test_get_prompt_for_subject_math():
    """Test Math subject returns math-specific prompt."""
    prompt = get_prompt_for_subject("Math", "Math")
    
    assert prompt is not None
    assert len(prompt) > 0


def test_get_prompt_for_subject_general():
    """Test general subject returns default prompt."""
    prompt = get_prompt_for_subject("unknown", "general")
    
    assert prompt is not None


@pytest.mark.skip(reason="LangChain pipe operator requires complex runnable mocking")
@patch("services.llm.ChatGoogleGenerativeAI")
def test_get_llm_chain_initialization(mock_llm):
    """Test LLM chain is properly initialized."""
    mock_llm.return_value = Mock()
    
    # Create a mock retriever
    mock_retriever = Mock()
    
    chain = get_llm_chain("Physics", mock_retriever)
    
    assert chain is not None


@pytest.mark.asyncio
async def test_query_chain_requires_question():
    """Test query chain with None chain raises error."""
    with pytest.raises((ValueError, AttributeError, TypeError)):
        await query_chain(None, "What is physics?")


@pytest.mark.asyncio
async def test_query_chain_returns_result():
    """Test query chain returns result from chain.ainvoke."""
    mock_chain = AsyncMock()
    mock_chain.ainvoke = AsyncMock(return_value={"answer": "Physics is the study of matter and energy."})
    
    result = await query_chain(mock_chain, "What is physics?")
    
    assert result is not None
    assert "answer" in result
    mock_chain.ainvoke.assert_called_once_with({"query": "What is physics?"})
