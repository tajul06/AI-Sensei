"""Bounded LangGraph StateGraph agent with NVIDIA NIM router and SymPy math tool."""

from __future__ import annotations

import asyncio
import os
from typing import Annotated, Any, Callable, Literal, TypedDict

from langchain_core.documents import Document
from langchain_core.messages import (
    AnyMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.graph.state import CompiledStateGraph

from config.demo_samples import DEMO_NAMESPACE
from config.models import GEMINI_MODEL, NVIDIA_BASE_URL, NVIDIA_ROUTER_MODEL
from config.prompts import get_prompt_for_subject
from config.retrieval import (
    BROAD_TOP_K,
    RERANK_ENABLED,
    RERANK_TOP_N,
    get_top_k_for_group,
)
from config.settings import GOOGLE_API_KEY, NVIDIA_API_KEY
from config.subjects import group_for_subject
from logger import logger
from services.agent_tools import safe_evaluate_math
from services.embedding_service import create_query_embedding_async
from services.guest_store import guest_store, is_guest_user
from services.llm import _display_page, _extract_filename, _format_docs
from services.pinecone_client import query_pinecone_async
from services.reranker import rerank_documents_with_scores

LOW_SCORE_THRESHOLD = 0.35
MAX_RETRIES = 1


class AgentState(TypedDict):
    """State carried across the bounded RAG agent graph."""

    messages: Annotated[list[AnyMessage], add_messages]
    user_query: str
    current_query: str
    subject: str
    user_id: str
    active_files: list[str] | None
    history: list[dict]
    retrieved_docs: list[Document]
    top_score: float | None
    search_ran: bool
    retries: int
    math_results: list[str]


@tool
def search_textbook(query: str) -> str:
    """Search the student's textbook and uploaded study materials for relevant excerpts."""
    return query


@tool
def evaluate_math(expression: str) -> str:
    """Safely evaluate or simplify a mathematical expression using SymPy."""
    return safe_evaluate_math(expression)


def _default_router_llm() -> ChatOpenAI:
    if not NVIDIA_API_KEY:
        raise RuntimeError(
            "Environment variable 'NVIDIA_API_KEY' is required to run the NVIDIA NIM router."
        )
    return ChatOpenAI(
        base_url=NVIDIA_BASE_URL,
        api_key=NVIDIA_API_KEY,
        model=NVIDIA_ROUTER_MODEL,
    )


def _default_final_llm() -> ChatGoogleGenerativeAI:
    base_url = (os.getenv("GEMINI_BASE_URL") or "").strip() or None
    cf_token = (os.getenv("CF_AIG_TOKEN") or "").strip() or None
    kwargs: dict[str, Any] = {
        "model": GEMINI_MODEL,
        "api_key": GOOGLE_API_KEY,
        "max_output_tokens": 1024,
    }
    if base_url:
        kwargs["base_url"] = base_url
    if cf_token:
        kwargs["additional_headers"] = {"cf-aig-authorization": f"Bearer {cf_token}"}
    return ChatGoogleGenerativeAI(**kwargs)


def check_retrieval_quality(
    state: AgentState,
) -> Literal["rewrite_query", "generate_final"]:
    """Route to query rewrite once when textbook search returns a low top score."""
    if (
        state.get("search_ran")
        and state.get("top_score") is not None
        and state["top_score"] < LOW_SCORE_THRESHOLD
        and state.get("retries", 0) < MAX_RETRIES
    ):
        return "rewrite_query"
    return "generate_final"


def _route_after_agent(state: AgentState) -> Literal["tools", "generate_final"]:
    messages = state.get("messages") or []
    if messages and getattr(messages[-1], "tool_calls", None):
        return "tools"
    return "generate_final"


def _format_history(history: list[dict]) -> str:
    lines: list[str] = []
    for msg in history:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if content:
            lines.append(f"{role}: {content}")
    return "\n".join(lines)


def _format_search_result(docs: list[Document], top_score: float | None) -> str:
    if not docs:
        return f"No matching textbook excerpts found.\n\ntop_score: {top_score}"
    # Ensure 1-based page metadata is reflected in the formatted chunks.
    lines: list[str] = [_format_docs(docs)]
    for idx, doc in enumerate(docs, start=1):
        page = _display_page((doc.metadata or {}).get("page"))
        if page is not None:
            lines.append(f"[{idx}] source={_extract_filename(doc)} page={page}")
    lines.append(f"top_score: {top_score}")
    return "\n".join(lines)


def build_rag_agent_graph(
    *,
    embed_query: Callable[[str], Any] = create_query_embedding_async,
    query_vectors: Callable[..., Any] = query_pinecone_async,
    rerank_with_scores: Callable[..., Any] = rerank_documents_with_scores,
    router_llm_factory: Callable[[], Any] = _default_router_llm,
    final_llm_factory: Callable[[], Any] = _default_final_llm,
    rerank_enabled: bool = RERANK_ENABLED,
    rerank_top_n: int = RERANK_TOP_N,
    broad_top_k: int = BROAD_TOP_K,
    top_k_for_group: Callable[[str], int] = get_top_k_for_group,
) -> CompiledStateGraph:
    """Build and compile the bounded LangGraph RAG agent."""
    tools = [search_textbook, evaluate_math]

    async def _run_textbook_search(
        query: str,
        subject: str,
        user_id: str,
        active_files: list[str] | None,
    ) -> tuple[list[Document], float | None]:
        # Lazy import avoids circular dependency when rag_pipeline imports agent_graph.
        from services.rag_pipeline import (
            _documents_from_matches,
            _expand_active_files,
            _merge_matches,
        )

        group = group_for_subject(subject)
        embedded_query = await embed_query(query)

        if is_guest_user(user_id):
            guest_filter: dict[str, Any] = {"subject": subject}
            if active_files:
                guest_filter["filename"] = {"$in": _expand_active_files(active_files)}
            queries = [
                query_vectors(
                    vector=embedded_query,
                    top_k=broad_top_k,
                    filter=guest_filter,
                    namespace=DEMO_NAMESPACE,
                )
            ]
            if guest_store.get_uploaded_files(user_id, subject):
                queries.append(
                    query_vectors(
                        vector=embedded_query,
                        top_k=broad_top_k,
                        filter=guest_filter,
                        namespace=user_id,
                    )
                )
            responses = await asyncio.gather(*queries)
            raw_matches = _merge_matches(*responses)
        else:
            pinecone_filter: dict[str, Any] = {"subject": subject, "user_id": user_id}
            if active_files:
                pinecone_filter["filename"] = {"$in": _expand_active_files(active_files)}
            results = await query_vectors(
                vector=embedded_query,
                top_k=broad_top_k,
                filter=pinecone_filter,
                namespace="",
            )
            raw_matches = results.get("matches", [])

        if not isinstance(raw_matches, list):
            raw_matches = []
        docs = _documents_from_matches(raw_matches)
        if rerank_enabled:
            return await rerank_with_scores(query, docs, top_n=rerank_top_n)

        sliced = docs[: top_k_for_group(group)]
        top_score = (
            float(raw_matches[0]["score"])
            if raw_matches and raw_matches[0].get("score") is not None
            else None
        )
        return sliced, top_score

    async def agent(state: AgentState) -> dict[str, Any]:
        router_llm = router_llm_factory().bind_tools(tools)
        system_msg = SystemMessage(
            content=(
                f"You are a routing assistant for a {state['subject']} tutor. "
                "For any subject or calculation question, ALWAYS call `search_textbook` first "
                "using the underlying concept or formula name (omit custom user numbers so retrieval "
                "matches the textbook). If the question also requires numeric or symbolic calculation, "
                "call `evaluate_math` as well. Only reply directly without tool calls for simple "
                "greetings or clarifications."
            )
        )
        history_messages = list(state.get("messages") or [])
        if not history_messages:
            history_messages = [
                HumanMessage(content=state.get("current_query") or state["user_query"])
            ]
        response = await router_llm.ainvoke([system_msg, *history_messages])
        tool_names = [tc.get("name") for tc in (getattr(response, "tool_calls", None) or [])]
        logger.info(f"[AgentGraph] router tool_calls={tool_names}")
        return {"messages": [response]}

    async def tools_node(state: AgentState) -> dict[str, Any]:
        writer = get_stream_writer()
        last_message = state["messages"][-1]
        tool_calls = getattr(last_message, "tool_calls", None) or []

        new_messages: list[ToolMessage] = []
        retrieved_docs = list(state.get("retrieved_docs") or [])
        top_score = state.get("top_score")
        search_ran = bool(state.get("search_ran", False))
        math_results = list(state.get("math_results") or [])

        for tc in tool_calls:
            name = tc.get("name")
            args = tc.get("args") or {}
            call_id = tc.get("id") or ""

            if name == "search_textbook":
                writer({"status": "Searching textbook..."})
                query = args.get("query") or state.get("current_query") or state["user_query"]
                retrieved_docs, top_score = await _run_textbook_search(
                    query=query,
                    subject=state["subject"],
                    user_id=state["user_id"],
                    active_files=state.get("active_files"),
                )
                search_ran = True
                content = _format_search_result(retrieved_docs, top_score)
                new_messages.append(
                    ToolMessage(content=content, tool_call_id=call_id, name="search_textbook")
                )
            elif name == "evaluate_math":
                writer({"status": "Evaluating math..."})
                expression = str(args.get("expression", ""))
                result = safe_evaluate_math(expression)
                math_results.append(result)
                new_messages.append(
                    ToolMessage(content=result, tool_call_id=call_id, name="evaluate_math")
                )

        return {
            "messages": new_messages,
            "retrieved_docs": retrieved_docs,
            "top_score": top_score,
            "search_ran": search_ran,
            "math_results": math_results,
        }

    async def rewrite_query(state: AgentState) -> dict[str, Any]:
        writer = get_stream_writer()
        writer({"status": "Refining query..."})

        router_llm = router_llm_factory()
        previous_query = state.get("current_query") or state["user_query"]
        prompt = [
            SystemMessage(
                content=(
                    f"Rewrite the search query for a {state['subject']} textbook so it is "
                    "more specific and likely to match relevant passages. Return only the query."
                )
            ),
            HumanMessage(
                content=(
                    f"Original question: {state['user_query']}\n"
                    f"Previous search query: {previous_query}"
                )
            ),
        ]
        response = await router_llm.ainvoke(prompt)
        refined = str(getattr(response, "content", "") or "").strip() or previous_query
        return {
            "current_query": refined,
            "retries": state.get("retries", 0) + 1,
            "messages": [
                HumanMessage(content=f"Search again with refined query: {refined}")
            ],
        }

    async def generate_final(state: AgentState) -> dict[str, Any]:
        group = group_for_subject(state["subject"])
        subject_prompt = get_prompt_for_subject(state["subject"], group)
        docs = list(state.get("retrieved_docs") or [])
        search_ran = bool(state.get("search_ran", False))
        top_score = state.get("top_score")
        if not search_ran and not docs:
            logger.info("[AgentGraph] search_textbook was skipped by router; running fallback retrieval.")
            get_stream_writer()({"status": "Searching textbook..."})
            docs, top_score = await _run_textbook_search(
                state["user_query"],
                state["subject"],
                state["user_id"],
                state.get("active_files"),
            )
            search_ran = True
        formatted_docs = _format_docs(docs) if docs else "None"
        math_results = state.get("math_results") or []
        history_text = _format_history(state.get("history") or [])

        sections = [
            subject_prompt,
            (
                "When you use information from a numbered chunk in Study Material, "
                "cite the claim inline using individual bracketed numbers like [1] or [2][4] "
                "(never group them as [2, 4], and avoid repeating the same citation twice in one sentence). "
                "Only cite chunk numbers that appear in Study Material."
            ),
            (
                "Math formatting: ALWAYS put $$ on its own line with a blank line above and below "
                "for display equations (using \\begin{aligned} ... \\end{aligned} or one $$ block per step). "
                "Never jam multiple equations onto a single inline line."
            ),
        ]
        human_parts = [f"Study Material:\n{formatted_docs}"]
        if math_results:
            human_parts.append(
                "Verified Math Results:\n" + "\n".join(f"- {res}" for res in math_results)
            )
        if history_text:
            human_parts.append(f"Conversation History:\n{history_text}")
        human_parts.append(f"Student's Question:\n{state['user_query']}")
        human_parts.append(
            "Your answer (as the tutor — don't mention \"the context\" or \"the material\" "
            "by name, and cite claims inline with [1], [2]):"
        )

        prompt_messages = [
            SystemMessage(content="\n\n".join(sections)),
            HumanMessage(content="\n\n".join(human_parts)),
        ]

        final_llm = final_llm_factory()
        response = await final_llm.ainvoke(prompt_messages)
        return {"messages": [response]}

    graph = StateGraph(AgentState)
    graph.add_node("agent", agent)
    graph.add_node("tools", tools_node)
    graph.add_node("rewrite_query", rewrite_query)
    graph.add_node("generate_final", generate_final)

    graph.add_edge(START, "agent")
    graph.add_conditional_edges(
        "agent",
        _route_after_agent,
        {"tools": "tools", "generate_final": "generate_final"},
    )
    graph.add_conditional_edges(
        "tools",
        check_retrieval_quality,
        {"rewrite_query": "rewrite_query", "generate_final": "generate_final"},
    )
    graph.add_edge("rewrite_query", "agent")
    graph.add_edge("generate_final", END)

    return graph.compile()
