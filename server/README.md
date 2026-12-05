# AI Sensei — Backend (`server/`)

FastAPI backend powering AI Sensei's bounded LangGraph RAG agent, PDF ingestion, Supabase auth/history, and Pinecone vector search.

## Architecture

- **Bounded LangGraph Agent (`services/agent_graph.py`)**:
  - `START -> agent -> tools -> check_retrieval_quality -> (rewrite_query -> agent | generate_final) -> END`
  - Enforces `recursion_limit=10`.
  - **NVIDIA NIM (`langchain-openai`)** powers `agent` (tool router) and `rewrite_query`.
  - **Google Gemini (`GEMINI_MODEL`)** powers `generate_final` with inline `[1]`/`[2]` citations and display math (`$$...$$`).
- **Tools (`services/agent_graph.py`, `services/agent_tools.py`)**:
  - `search_textbook`: embeds query (`gemini-embedding-2`), queries Pinecone (with guest demo + user namespace merge and `active_files` filtering), and reranks with Jina (`rerank_documents_with_scores`).
  - `evaluate_math`: safe local SymPy `parse_expr` evaluator (no `eval()`/`exec()`).
- **Streaming (`services/rag_pipeline.py`)**:
  - `RagPipelineService.prepare_stream` runs `astream(..., stream_mode=["custom", "messages", "values"], version="v2")`, emitting `__STAGE__:` status markers and filtering `"messages"` to `langgraph_node == "generate_final"`.

## Local Setup

```bash
cd server
cp .env.example .env   # fill in your API keys
..\.venv\Scripts\python.exe -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

## Testing

```bash
$env:PYTHONPATH="server"
.\.venv\Scripts\python.exe -m pytest server/tests -m "not integration" -v
```

## Docker & Azure Container Apps

Multi-stage [Dockerfile](Dockerfile) (`python:3.14-slim`, non-root `appuser`, `uvicorn main:app --host 0.0.0.0 --port 8000`) with [.dockerignore](.dockerignore) excluding `.venv` and `eval/`.
Images are built and pushed with SHA tags to `ghcr.io` via [../.github/workflows/docker-ghcr.yml](../.github/workflows/docker-ghcr.yml).
