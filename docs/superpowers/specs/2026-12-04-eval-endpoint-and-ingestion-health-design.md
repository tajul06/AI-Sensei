# Eval Endpoint & PDF Ingestion Health Checks Design

## Intent & Why
1. **Eval Endpoint & Toggle:** Enable automated `eval/` benchmarking of the live RAG pipeline by returning retrieved chunks + page metadata alongside the answer in one LCEL pass, with a Baseline (Vector Search only) vs. Reranked (Vector Search + Jina Reranker) toggle.
2. **Ingestion Health Checks:** Catch scanned/unreadable PDFs and encoding issues before indexing into Pinecone, rejecting mostly unreadable uploads and surfacing page-level warnings for partial issues.

## Goals & Non-Goals
- **Goals:**
  - Use `RunnablePassthrough.assign()` in the LCEL chain so `ainvoke()` returns `{"answer": ..., "context": [...]}` in one pass.
  - Add `RagPipeline.evaluate(user_query, subject, user_id, rerank_enabled=...)` and `POST /eval_query/` (non-streaming, skips chat history/DB saving).
  - Add `check_pdf_health(documents)` before indexing: reject with HTTP 422 if >80% of pages are flagged (low-character or high encoding-error ratio) or total extracted text < 200 chars; otherwise index and return `health_report` in `/upload_pdf/` JSON response.
- **Non-Goals:**
  - Changing the streaming `/user_qs/` chat response format.
  - Running OCR on scanned PDFs during upload.

## Approaches Considered
1. **Extend `RagPipeline` + pre-index health check in `load_and_embed_documents` (Chosen):** Reuses the exact production retrieval/rerank path for `POST /eval_query/` and checks extracted `Document`s before chunking/embedding.
   - *Tradeoff:* Keeps streaming chat untouched and avoids duplicating retrieval/rerank logic.
2. **Standalone eval script/service:** Duplicates Pinecone + Jina logic outside `RagPipeline` and risks drifting from production.

## Design
- **Part 1 (Eval Endpoint & LCEL):**
  - Update `get_llm_chain` (or add `get_eval_chain`) using `RunnablePassthrough.assign()` to return `{"answer": ..., "context": [{"page_content": ..., "metadata": ...}, ...]}`.
  - Add `RagPipeline.evaluate(...)` accepting `rerank_enabled: bool | None = None` (defaulting to `self._rerank_enabled`).
  - Add `POST /eval_query/` route in `server/api/` returning `{answer, contexts, reranked}`.
- **Part 2 (Ingestion Health Checks):**
  - Add a pure `check_pdf_health(documents)` helper flagging pages with low character count (e.g. `< 50` chars) or high encoding-error ratio (e.g. `\ufffd` / replacement chars > 5%).
  - Raise a custom `UnreadablePDFError` (mapped to HTTP 422 in `upload_pdf.py`) if >80% of pages are flagged or total text < 200 chars.
  - Otherwise, return `health_report` (`total_pages`, `flagged_pages`: `[{page, reason}]`) in `/upload_pdf/`'s 200 JSON response.
