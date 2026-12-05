"""RAG query pipeline service.

Orchestrates subject validation, chat history loading, query condensation,
embedding, vector retrieval, optional reranking, LLM streaming, and
message persistence.
"""

import asyncio
import json
import time
from typing import Any, AsyncIterator, Callable, List

from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.messages import HumanMessage
from langchain_core.retrievers import BaseRetriever
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import Field

from config.demo_samples import DEMO_NAMESPACE
from config.models import GEMINI_MODEL
from config.retrieval import BROAD_TOP_K, RERANK_ENABLED, RERANK_TOP_N, get_top_k_for_group
from config.settings import GOOGLE_API_KEY
from config.subjects import group_for_subject
from logger import logger
from services.agent_graph import build_rag_agent_graph
from services.chat_history import get_recent_messages, save_message, verify_session_access
from services.embedding_service import create_query_embedding_async
from services.guest_store import guest_store, is_guest_user
from services.llm import get_eval_chain, serialize_lean_sources
from services.pdf_loader import sanitize_filename
from services.pinecone_client import query_pinecone_async
from services.query_condense import condense_query
from services.reranker import rerank_documents, rerank_documents_with_scores


class StaticRetriever(BaseRetriever):
    """Retriever backed by a pre-fetched list of documents."""

    documents: List[Document] = Field(default_factory=list)

    def _get_relevant_documents(
        self, query: str, *, run_manager: CallbackManagerForRetrieverRun
    ) -> List[Document]:
        return self.documents


def _default_condenser_llm() -> ChatGoogleGenerativeAI:
    return ChatGoogleGenerativeAI(model=GEMINI_MODEL, api_key=GOOGLE_API_KEY)


def _documents_from_matches(matches: list[dict]) -> list[Document]:
    docs: list[Document] = []
    for match in matches:
        metadata = match.get("metadata", {}) or {}
        page_content = metadata.get("text") or ""
        if not page_content:
            continue
        docs.append(Document(page_content=page_content, metadata=metadata))
    return docs


def _merge_matches(*responses: dict) -> list[dict]:
    """Merge Pinecone query responses, deduplicate by match id, and sort by score descending."""
    merged: list[dict] = []
    seen_ids: set[str] = set()
    for response in responses:
        for match in response.get("matches", []) or []:
            match_id = match.get("id")
            if match_id is not None:
                if match_id in seen_ids:
                    continue
                seen_ids.add(match_id)
            merged.append(match)
    merged.sort(key=lambda m: float(m.get("score") or 0.0), reverse=True)
    return merged


EMPTY_SOURCES_REFUSAL = (
    "No study materials are selected. Please enable at least one document to ask a question."
)


def _expand_active_files(active_files: list[str]) -> list[str]:
    """Expand active filenames with their sanitized forms (deduplicated, order-preserving)."""
    expanded: list[str] = []
    seen: set[str] = set()
    for name in active_files:
        for candidate in (name,):
            if candidate not in seen:
                seen.add(candidate)
                expanded.append(candidate)
        try:
            sanitized = sanitize_filename(name)
        except ValueError:
            continue
        if sanitized not in seen:
            seen.add(sanitized)
            expanded.append(sanitized)
    return expanded


def _extract_text_content(content: Any) -> str:
    """Extract plain text from a LangChain message content string or part list."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "".join(parts)
    return ""


class RagPipelineService:
    """Coordinates the end-to-end RAG question-answering pipeline."""

    def __init__(
        self,
        *,
        validate_subject: Callable[[str], str] = group_for_subject,
        verify_session=verify_session_access,
        get_history=get_recent_messages,
        condense=condense_query,
        condenser_llm_factory: Callable[[], object] = _default_condenser_llm,
        embed_query=create_query_embedding_async,
        query_vectors=query_pinecone_async,
        rerank=rerank_documents,
        rerank_with_scores=rerank_documents_with_scores,
        build_rag_agent_graph=build_rag_agent_graph,
        get_chain=None,
        save_message_fn=save_message,
        rerank_enabled: bool = RERANK_ENABLED,
        rerank_top_n: int = RERANK_TOP_N,
        broad_top_k: int = BROAD_TOP_K,
        top_k_for_group: Callable[[str], int] = get_top_k_for_group,
        chunk_size: int = 3,
        chunk_delay: float = 0.01,
    ) -> None:
        self._validate_subject = validate_subject
        self._verify_session = verify_session
        self._get_history = get_history
        self._condense = condense
        self._condenser_llm_factory = condenser_llm_factory
        self._embed_query = embed_query
        self._query_vectors = query_vectors
        self._rerank = rerank
        self._rerank_with_scores = rerank_with_scores
        self._build_rag_agent_graph = build_rag_agent_graph
        self._get_chain = get_chain
        self._save_message = save_message_fn
        self._rerank_enabled = rerank_enabled
        self._rerank_top_n = rerank_top_n
        self._broad_top_k = broad_top_k
        self._top_k_for_group = top_k_for_group
        self._chunk_size = chunk_size
        self._chunk_delay = chunk_delay

    async def _stream_agent_graph(
        self,
        user_query: str,
        subject: str,
        session_id: str,
        user_id: str,
        active_files: list[str] | None,
        start: float,
    ) -> AsyncIterator[str]:
        """Run the bounded LangGraph agent and translate v2 stream events."""
        collected: list[str] = []
        retrieved_docs: list[Document] = []

        history = await self._get_history(session_id)
        graph = self._build_rag_agent_graph(
            embed_query=self._embed_query,
            query_vectors=self._query_vectors,
            rerank_with_scores=self._rerank_with_scores,
            rerank_enabled=self._rerank_enabled,
            rerank_top_n=self._rerank_top_n,
            broad_top_k=self._broad_top_k,
            top_k_for_group=self._top_k_for_group,
        )
        initial_state = {
            "messages": [HumanMessage(content=user_query)],
            "user_query": user_query,
            "current_query": user_query,
            "subject": subject,
            "user_id": user_id,
            "active_files": active_files,
            "history": history,
            "retrieved_docs": [],
            "top_score": None,
            "search_ran": False,
            "retries": 0,
            "math_results": [],
        }

        async for event in graph.astream(
            initial_state,
            stream_mode=["custom", "messages", "values"],
            version="v2",
            config={"recursion_limit": 10},
        ):
            event_type = event.get("type")
            data = event.get("data")

            if event_type == "custom":
                if isinstance(data, dict) and data.get("status"):
                    yield f"\n__STAGE__:{data['status']}\n"
            elif event_type == "messages":
                msg_chunk, metadata = data
                if (metadata or {}).get("langgraph_node") != "generate_final":
                    continue
                text = _extract_text_content(getattr(msg_chunk, "content", ""))
                if text:
                    collected.append(text)
                    yield text
            elif event_type == "values":
                if isinstance(data, dict) and "retrieved_docs" in data:
                    retrieved_docs = list(data.get("retrieved_docs") or [])

        full_response = "".join(collected)
        lean_sources = serialize_lean_sources(retrieved_docs)
        await self._save_message(session_id, "user", user_query)
        await self._save_message(session_id, "assistant", full_response, sources=lean_sources)
        if retrieved_docs:
            yield f"\n__SOURCES__:{json.dumps(lean_sources)}"
        elapsed = time.perf_counter() - start
        logger.info(
            f"[{elapsed:.2f}s] Stream complete for subject={subject}, user={user_id}: {user_query!r}"
        )

    async def _stream_legacy_chain(
        self,
        user_query: str,
        subject: str,
        group: str,
        session_id: str,
        user_id: str,
        active_files: list[str] | None,
        start: float,
    ) -> AsyncIterator[str]:
        """Legacy linear RAG chain path used when get_chain is explicitly injected."""
        collected: list[str] = []
        yield "\n__STAGE__:searching\n"
        history = await self._get_history(session_id)
        condenser_llm = self._condenser_llm_factory()
        standalone_query = await self._condense(user_query, history, condenser_llm)
        logger.info(
            f"[Diagnostic] Original query: '{user_query}' -> Standalone query: '{standalone_query}' "
        )

        embedded_query = await self._embed_query(standalone_query)
        if is_guest_user(user_id):
            guest_filter: dict = {"subject": subject}
            if active_files:
                guest_filter["filename"] = {"$in": _expand_active_files(active_files)}
            queries = [
                self._query_vectors(
                    vector=embedded_query,
                    top_k=self._broad_top_k,
                    filter=guest_filter,
                    namespace=DEMO_NAMESPACE,
                )
            ]
            if guest_store.get_uploaded_files(user_id, subject):
                queries.append(
                    self._query_vectors(
                        vector=embedded_query,
                        top_k=self._broad_top_k,
                        filter=guest_filter,
                        namespace=user_id,
                    )
                )
            responses = await asyncio.gather(*queries)
            raw_matches = _merge_matches(*responses)
        else:
            pinecone_filter: dict = {"subject": subject, "user_id": user_id}
            if active_files:
                pinecone_filter["filename"] = {"$in": _expand_active_files(active_files)}
            results = await self._query_vectors(
                vector=embedded_query,
                top_k=self._broad_top_k,
                filter=pinecone_filter,
                namespace="",
            )
            raw_matches = results.get("matches", [])
        logger.info(
            f"[Diagnostic] Pinecone returned {len(raw_matches)} matches for filter subject={subject}, user_id={user_id}"
        )
        docs = _documents_from_matches(raw_matches)
        logger.info(
            f"[Diagnostic] Constructed {len(docs)} Document objects from Pinecone matches for subject={subject}, user_id={user_id}"
        )

        yield "\n__STAGE__:reranking\n"
        if self._rerank_enabled:
            docs = await self._rerank(standalone_query, docs, top_n=self._rerank_top_n)
            logger.info(f"[Diagnostic] Reranked documents, reduced to {len(docs)} docs remained")
        else:
            docs = docs[: self._top_k_for_group(group)]

        retriever = StaticRetriever(documents=docs)
        llm_chain = self._get_chain(subject, retriever)

        yield "\n__STAGE__:answering\n"
        async for chunk in llm_chain.astream(standalone_query):
            collected.append(chunk)
            for i in range(0, len(chunk), self._chunk_size):
                yield chunk[i : i + self._chunk_size]
                if self._chunk_delay > 0:
                    await asyncio.sleep(self._chunk_delay)

        full_response = "".join(collected)
        lean_sources = serialize_lean_sources(docs)
        await self._save_message(session_id, "user", user_query)
        await self._save_message(session_id, "assistant", full_response, sources=lean_sources)
        if docs:
            yield f"\n__SOURCES__:{json.dumps(lean_sources)}"
        elapsed = time.perf_counter() - start
        logger.info(
            f"[{elapsed:.2f}s] Stream complete for subject={subject}, user={user_id}: {user_query!r}"
        )

    async def prepare_stream(
        self,
        user_query: str,
        subject: str,
        session_id: str,
        user_id: str,
        active_files: list[str] | None = None,
    ) -> AsyncIterator[str]:
        """Validate, retrieve context, build the LLM chain, and return a response stream."""
        start = time.perf_counter()
        logger.info(
            f"[{start:.2f}] Received request to process user query for subject: {subject} : {user_query}"
        )
        group = self._validate_subject(subject)
        await self._verify_session(session_id, user_id)
        logger.info(f"Query for subject={subject}, user={user_id}, session={session_id}: {user_query}")

        async def generate() -> AsyncIterator[str]:
            if active_files is not None and len(active_files) == 0:
                yield EMPTY_SOURCES_REFUSAL
                return

            try:
                stream = (
                    self._stream_agent_graph(
                        user_query, subject, session_id, user_id, active_files, start
                    )
                    if self._get_chain is None
                    else self._stream_legacy_chain(
                        user_query, subject, group, session_id, user_id, active_files, start
                    )
                )
                async for item in stream:
                    yield item
            except Exception as e:
                logger.error(f"Error during stream generation: {e}")
                yield f"\n\nAn error occurred while generating the response: {e}"

        return generate()

    async def evaluate(
        self,
        user_query: str,
        subject: str,
        user_id: str,
        rerank_enabled: bool | None = None,
    ) -> dict:
        """Run non-streaming RAG evaluation and return answer, contexts, and reranked flag."""
        group = self._validate_subject(subject)
        use_rerank = self._rerank_enabled if rerank_enabled is None else rerank_enabled

        embedded_query = await self._embed_query(user_query)
        results = await self._query_vectors(
            vector=embedded_query,
            top_k=self._broad_top_k,
            filter={"subject": subject, "user_id": user_id},
        )
        docs = _documents_from_matches(results.get("matches", []))

        if use_rerank:
            docs = await self._rerank(user_query, docs, top_n=self._rerank_top_n)
        else:
            docs = docs[: self._top_k_for_group(group)]

        retriever = StaticRetriever(documents=docs)
        eval_chain = get_eval_chain(subject, retriever)
        result = await eval_chain.ainvoke({"question": user_query})

        return {
            "answer": result["answer"],
            "contexts": [
                {"page_content": doc.page_content, "metadata": doc.metadata}
                for doc in result["docs"]
            ],
            "reranked": use_rerank,
        }
