# Eval Endpoint & PDF Ingestion Health Checks Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a non-streaming `POST /eval_query/` endpoint returning `answer` + retrieved `context` (with page metadata) in one `RunnablePassthrough.assign()` pass with a Baseline vs. Reranked toggle, and add pre-indexing PDF ingestion health checks to `/upload_pdf/`.

**Architecture:**
1. Add `get_eval_chain(subject, retriever)` in `server/services/llm.py` using `RunnablePassthrough.assign()`, add `RagPipeline.evaluate(..., rerank_enabled=...)` in `server/services/rag_pipeline.py`, and expose `POST /eval_query/` in `server/api/eval_query.py` (registered in `server/main.py`).
2. Add `check_pdf_health(documents)` and `UnreadablePDFError` in `server/services/pdf_loader.py`, call it in `load_and_embed_documents` before chunking/embedding, and return `health_report` (or HTTP 422 on `UnreadablePDFError`) from `/upload_pdf/`.

**Tech Stack:** Python, FastAPI, LangChain (`RunnablePassthrough.assign`), `pytest`.

**Spec:** `docs/superpowers/specs/2026-12-04-eval-endpoint-and-ingestion-health-design.md`

---

### Task 1: LCEL Eval Chain, `RagPipeline.evaluate()`, and `POST /eval_query/`

**Files:**
- Modify: `server/services/llm.py`
- Modify: `server/services/rag_pipeline.py`
- Create: `server/api/eval_query.py`
- Modify: `server/main.py`
- Test: `server/tests/test_eval_query.py`

- [ ] **Step 1: Write failing tests in `server/tests/test_eval_query.py`**
  - Test `RagPipeline.evaluate(..., rerank_enabled=False)` skips Jina reranker (Baseline) and returns `{"answer": ..., "contexts": [{"page_content": ..., "metadata": {"page": ...}}], "reranked": False}`.
  - Test `RagPipeline.evaluate(..., rerank_enabled=True)` calls Jina reranker and returns `"reranked": True`.
  - Test `POST /eval_query/` returns 200 with `{answer, contexts, reranked}`.

- [ ] **Step 2: Run pytest to verify tests fail**
  Run: `cd server; & "D:\Ai Sensei\.venv\Scripts\python.exe" -m pytest tests/test_eval_query.py -v`

- [ ] **Step 3: Implement `get_eval_chain`, `RagPipeline.evaluate()`, and `POST /eval_query/`**
  - In `server/services/llm.py`, add `get_eval_chain(subject, retriever)` using `RunnablePassthrough.assign(docs=retriever)` → `RunnablePassthrough.assign(context=lambda x: _format_docs(x["docs"]))` → `RunnablePassthrough.assign(answer=prompt | llm | StrOutputParser())`.
  - In `server/services/rag_pipeline.py`, add `evaluate(self, user_query: str, subject: str, user_id: str, rerank_enabled: bool | None = None) -> dict` reusing embed → Pinecone → optional Jina rerank, then calling `eval_chain.ainvoke(user_query)`.
  - Create `server/api/eval_query.py` with `POST /eval_query/` and register its router in `server/main.py`.

- [ ] **Step 4: Run pytest to verify Task 1 passes**
  Run: `cd server; & "D:\Ai Sensei\.venv\Scripts\python.exe" -m pytest tests/test_eval_query.py -v`

---

### Task 2: PDF Ingestion Health Checks (`check_pdf_health` + `/upload_pdf/` HTTP 422 / `health_report`)

**Files:**
- Modify: `server/services/pdf_loader.py`
- Modify: `server/services/load_vectorstore.py`
- Modify: `server/api/upload_pdf.py`
- Test: `server/tests/test_ingestion_health.py`

- [ ] **Step 1: Write failing tests in `server/tests/test_ingestion_health.py`**
  - Test `check_pdf_health` flags low-character pages (`< 50` chars) and high encoding-error ratio pages (`\ufffd` > 5%).
  - Test `check_pdf_health` raises `UnreadablePDFError` when `> 80%` of pages are flagged or total text `< 200` chars.
  - Test `upload_pdf` returns HTTP 422 on `UnreadablePDFError` and returns `200` with `health_report` when partially flagged.

- [ ] **Step 2: Run pytest to verify tests fail**
  Run: `cd server; & "D:\Ai Sensei\.venv\Scripts\python.exe" -m pytest tests/test_ingestion_health.py -v`

- [ ] **Step 3: Implement `check_pdf_health`, `UnreadablePDFError`, and `/upload_pdf/` integration**
  - Add `UnreadablePDFError(Exception)` and `check_pdf_health(documents: List[Document]) -> dict` in `server/services/pdf_loader.py`.
  - Call `check_pdf_health(documents)` in `load_and_embed_documents` before chunking/embedding and return the aggregated `health_report`.
  - In `server/api/upload_pdf.py`, catch `UnreadablePDFError` and return `JSONResponse(status_code=422, content={"message": str(e)})`; otherwise include `"health_report": health_report` in the 200 JSON response.

- [ ] **Step 4: Run pytest to verify Task 2 passes**
  Run: `cd server; & "D:\Ai Sensei\.venv\Scripts\python.exe" -m pytest tests/test_ingestion_health.py -v`
