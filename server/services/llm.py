from langchain_core.documents import Document
from langchain_core.prompts import PromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.runnables import RunnablePassthrough
from langchain_core.output_parsers import StrOutputParser
from config.settings import GOOGLE_API_KEY
from config.models import GEMINI_MODEL
from config.prompts import get_prompt_for_subject
from config.subjects import group_for_subject




def _build_llm_and_prompt(subject: str):
    group = group_for_subject(subject)
    llm = ChatGoogleGenerativeAI(
        model=GEMINI_MODEL,
        api_key=GOOGLE_API_KEY,
        max_output_tokens=1024,
    )
    subject_prompt = get_prompt_for_subject(subject, group)
    prompt_template = PromptTemplate(
        input_variables=["context", "question"],
        template=subject_prompt + """

        When you use information from a numbered chunk in Study Material, cite the claim inline using its bracketed number like [1] or [2]. Only cite chunk numbers that appear in Study Material.

        Study Material:
        {context}
        Student's Question:
        {question}
        
        Your answer (as the tutor — don't mention "the context" or "the material" by name, and cite claims inline with [1], [2]):
        """
    )
    return llm, prompt_template


def _extract_filename(doc: Document) -> str:
    metadata = doc.metadata or {}
    return metadata.get("filename") or metadata.get("source") or "Unknown"


def _display_page(page):
    """Convert 0-based PyPDF integer page index to 1-based display page number."""
    if isinstance(page, bool):
        return None
    if isinstance(page, int):
        return page + 1
    if isinstance(page, float) and page.is_integer():
        return int(page) + 1
    return page


def _format_docs(docs: list[Document]) -> str:
    formatted = []
    for idx, doc in enumerate(docs, start=1):
        metadata = doc.metadata or {}
        filename = _extract_filename(doc)
        page = _display_page(metadata.get("page"))
        if page is not None:
            header = f"[{idx}] {filename} (p. {page})"
        else:
            header = f"[{idx}] {filename}"
        formatted.append(f"{header}: {doc.page_content}")
    return "\n\n".join(formatted)


def serialize_lean_sources(docs: list[Document]) -> list[dict]:
    """Serialize retrieved Documents into lean citation dicts with 350-char excerpts."""
    sources = []
    for idx, doc in enumerate(docs, start=1):
        metadata = doc.metadata or {}
        sources.append(
            {
                "index": idx,
                "filename": _extract_filename(doc),
                "page": _display_page(metadata.get("page")),
                "section": metadata.get("section"),
                "excerpt": (doc.page_content or "")[:350],
            }
        )
    return sources


def get_llm_chain(subject: str, retriever):
    llm, prompt_template = _build_llm_and_prompt(subject)
    chain = (
        {"context": retriever | _format_docs, "question": RunnablePassthrough()}
        | prompt_template
        | llm
        | StrOutputParser()
    )
    return chain


def get_eval_chain(subject: str, retriever):
    llm, prompt_template = _build_llm_and_prompt(subject)
    chain = (
        RunnablePassthrough.assign(docs=lambda x: retriever.invoke(x["question"]))
        | RunnablePassthrough.assign(context=lambda x: _format_docs(x["docs"]))
        | RunnablePassthrough.assign(answer=prompt_template | llm | StrOutputParser())
    )
    return chain