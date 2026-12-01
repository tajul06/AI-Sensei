import os
import pytest


def test_import_langchain():
    """Test that langchain imports work."""
    from langchain_core.prompts import PromptTemplate
    from langchain_core.runnables import RunnablePassthrough
    from langchain_core.output_parsers import StrOutputParser
    
    prompt = PromptTemplate.from_template("Question: {question}\nAnswer:")
    assert prompt is not None
    assert "{question}" in prompt.template


def test_prompt_formatting():
    """Test prompt template formatting."""
    from langchain_core.prompts import PromptTemplate
    
    prompt = PromptTemplate.from_template("Question: {question}\nAnswer:")
    formatted = prompt.format(question="What is 2+2?")
    
    assert "What is 2+2?" in formatted
    assert "Question:" in formatted


@pytest.mark.skipif(
    not os.environ.get("GOOGLE_API_KEY"),
    reason="Requires GOOGLE_API_KEY for integration test"
)
@pytest.mark.integration
@pytest.mark.asyncio
async def test_stream_chain_integration():
    """Integration test with real API (skipped in CI)."""
    from langchain_google_genai import ChatGoogleGenerativeAI
    from langchain_core.prompts import PromptTemplate
    from langchain_core.runnables import RunnablePassthrough
    from langchain_core.output_parsers import StrOutputParser
    
    llm = ChatGoogleGenerativeAI(
        model="gemini-1.5-flash",
        api_key=os.environ.get("GOOGLE_API_KEY"),
        max_output_tokens=1024,
    )
    
    prompt = PromptTemplate.from_template("Question: {question}\nAnswer:")
    chain = {"question": RunnablePassthrough()} | prompt | llm | StrOutputParser()
    
    chunks = []
    async for chunk in chain.astream("What is 2+2?"):
        chunks.append(chunk)
    
    assert len(chunks) > 0
