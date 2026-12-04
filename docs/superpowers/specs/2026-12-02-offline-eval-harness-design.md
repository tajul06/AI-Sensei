# Offline Evaluation & Benchmark Harness Design

**Date:** 2026-12-02  
**Project:** AI Sensei  
**Status:** Draft (Pending Builder Check & User Approval)

---

## 1. Intent & Why

AI Sensei is preparing to deploy to **Azure (free tier)** while keeping its existing AI and data stack (Google Gemini, Pinecone, Hugging Face embeddings, Jina reranker, and Supabase). Before and after deploying—and as prompts, chunking, or models evolve—we need an **offline benchmark suite** to catch regressions in:

1. **RAG quality** (retrieval relevance and answer accuracy/faithfulness).
2. **Model response time** (time-to-first-token and total generation latency, plus stage-by-stage breakdown).
3. **PDF parsing & chunking time** (`server/services/pdf_loader.py` performance on real textbooks/OCR PDFs).
4. **Future agentic tasks** (upcoming calculator, quiz-making, and web search tools).

---

## 2. Goals, Non-Goals, and Anti-Goals

### Goals
- Run **100% offline/on-demand** from the local CLI against a curated golden dataset and the existing `test pdf/` files.
- Measure **PDF ingestion speed** (`load_pdf_documents_async`, `chunk_documents_async`) without mutating production Pinecone namespaces or Supabase tables by default.
- Measure **RAG pipeline latency** (condensation, embedding, Pinecone query, reranking, TTFT, total stream time) and **RAG quality** (retrieval + answer faithfulness/relevancy).
- Produce **comparable local reports** (JSON + Markdown summary) so before/after runs (e.g., local vs. Azure free-tier deployment, or model/prompt changes) can be diffed easily.
- Provide an **extensible evaluator interface** for upcoming agentic tools (calculator, quiz maker, web search).

### Non-Goals
- Live production telemetry, OpenTelemetry/Application Insights dashboards, or real-time user-traffic monitoring.
- Evaluating Azure OpenAI or Azure AI Search (Azure is used strictly for free-tier hosting/deployment).
- Automated CI gating on every PR (can be added later once baselines are established).

### Anti-Goals
- **Zero new paid SaaS or cloud dependencies:** Must not require Azure AI Foundry, Azure OpenAI, or LangSmith keys.
- **No production data pollution:** Offline eval runs must never write synthetic eval messages to production Supabase chat history or overwrite user Pinecone vectors.
- **No artificial streaming skew:** Latency measurements must not include `RagPipelineService`'s artificial `chunk_delay` sleep.

---

## 3. Constraints

- **Budget:** Completely free tier. LLM-as-judge evaluations (if enabled) must use the existing `GOOGLE_API_KEY` (Gemini free tier) and respect rate limits, with an option to run **fast/deterministic-only** checks without LLM calls.
- **Existing Architecture:** Must build on `server/services/pdf_loader.py` and `server/services/rag_pipeline.py` (`RagPipelineService`), leveraging its existing dependency-injection constructor rather than duplicating pipeline logic.
- **Test Corpus:** `test pdf/` currently contains `phy1.pdf`, `phy1-ocr.pdf`, `phy2.pdf`, and `physics.pdf` (Subject: `Physics`).

---

## 4. Approaches Considered

1. **Azure AI Evaluation SDK (`azure-ai-evaluation`) + Local Timing Harness**
   - *Pros:* Built-in RAG and agentic evaluators; integrates with Azure AI Foundry.
   - *Cons:* Built-in LLM judges expect Azure OpenAI / OpenAI endpoints and push toward Azure AI Foundry—unnecessary overhead and cost when Azure is only for free-tier app hosting.
2. **Cloud-Agnostic Local Python Eval Harness (`ragas` / custom Gemini judge + CLI runner)** *(Selected)*
   - *Pros:* Completely free, vendor-neutral, uses existing `GOOGLE_API_KEY`, cleanly wraps `RagPipelineService` and `pdf_loader.py`, and produces portable JSON/Markdown reports.
   - *Cons:* Agentic tool-call evaluators must be implemented as lightweight custom assertions/evaluators rather than imported from an Azure SDK.
3. **LangSmith Datasets & Evaluators**
   - *Pros:* Native LangChain LCEL integration.
   - *Cons:* Adds another external SaaS dependency and moves away from a self-contained offline benchmark.

**Decision:** **Approach 2** was selected because Azure is only for free-tier deployment and the eval suite must run locally with zero extra paid services.

---

## 5. Architecture & Design

### Directory Layout *(Proposed Call)*
Create `server/evals/` as a self-contained module:
- `server/evals/datasets/` — Golden Q&A JSONL files (starting with `physics_golden.jsonl` based on `test pdf/`).
- `server/evals/evaluators/` — Modular scoring functions:
  - `pdf_metrics.py`: Wall time, pages/sec, chunk count, empty-page/character-yield checks.
  - `latency_metrics.py`: Stage timings (condense, embed, retrieve, rerank, TTFT, total generation).
  - `rag_metrics.py`: Deterministic checks (keyword/fact hit, non-empty answer, citation/source presence) + optional LLM-as-judge via Gemini (faithfulness, answer relevance, context relevance).
  - `agent_metrics.py`: Base protocol/interface for future agentic tasks (`expected_tool`, `expected_args_subset`, `output_validator`).
- `server/evals/runners/` — Execution runners for `pdf` and `rag` suites.
- `server/evals/reports/` — Generated timestamped JSON + Markdown reports (gitignored).
- `server/evals/run.py` — CLI entry point (`python -m evals.run`).

### 1. PDF Parsing Benchmark
- Runs `load_pdf_documents_async` and `chunk_documents_async` from `server/services/pdf_loader.py` against `test pdf/` (all files or `--pdf <name>`).
- Records per-file: file size (MB), page count, parse duration (s), chunk duration (s), total chunks produced, average chunk length, and pages with zero extracted text (critical for comparing `phy1.pdf` vs. `phy1-ocr.pdf`).

### 2. RAG Pipeline Benchmark (Latency & Quality)
- Instantiates `RagPipelineService` with dependency injection:
  - `get_history`: returns controlled fixture history (empty for single-turn, or scripted turns for multi-turn condensation tests).
  - `save_message_fn`: no-op async stub so Supabase is untouched.
  - `chunk_delay=0.0`: disables artificial streaming sleep so TTFT and total stream time reflect real model/pipeline latency.
- Wraps injected callables (`condense`, `embed_query`, `query_vectors`, `rerank`, `get_chain`) with lightweight timing decorators/wrappers to capture exact stage durations without modifying production `RagPipelineService` behavior.
- **Retrieval mode *(Proposed Call)*:** Supports evaluating against a pre-indexed eval Pinecone namespace/user_id (e.g., `eval_runner`) OR an in-memory local/mocked vector store built from `test pdf/` chunks for fully offline runs without hitting Pinecone.
- **Quality scoring:**
  - *Fast mode (`--no-judge`):* Deterministic retrieval recall (expected source/keywords in retrieved chunks) + answer keyword/regex checks + latency metrics.
  - *Full mode (default):* Adds Gemini-based LLM-as-judge scoring for faithfulness (grounded in retrieved context) and answer correctness/relevancy, with configurable rate-limit pacing for Gemini free tier.

### 3. Starter Golden Dataset
- `server/evals/datasets/physics_golden.jsonl` with ~10–15 starter questions covering `test pdf/` (`phy1.pdf`, `phy2.pdf`, `physics.pdf`, `phy1-ocr.pdf`), including:
  - Direct factual lookup
  - Multi-hop / formula explanation (LaTeX/math rendering check)
  - Follow-up question with chat history (tests `condense_query`)
  - Out-of-context / unanswerable question (tests hallucination resistance)

### 4. Agentic Task Extensibility
- Define a lightweight `AgentEvalCase` schema and `evaluate_agent_case(...)` stub in `agent_metrics.py` supporting:
  - `tool_selection_accuracy` (did the agent invoke `calculator`, `quiz_maker`, or `web_search` when expected?)
  - `argument_validity` (schema/parameter match)
  - `final_output_check` (deterministic or LLM-judged)
- Leaves concrete agent runner wiring for when the agentic feature is implemented.

### 5. Reporting & Comparison
- Outputs a concise terminal summary table plus:
  - `server/evals/reports/eval_<timestamp>.json` (full per-case metrics, timings, retrieved contexts, and answers)
  - `server/evals/reports/eval_<timestamp>.md` (human-readable summary)
- Supports `--compare <report_a.json> <report_b.json>` to print deltas in parse time, TTFT, total latency, and quality scores.

---

## 6. What's Left to the Builder

- Choosing whether `rag_metrics.py` uses `ragas` (configured with `ChatGoogleGenerativeAI`) or direct structured-output Gemini judge prompts (whichever is lighter and cleaner with Python 3.14 / current `server/requirements.txt`).
- Exact CLI argument parsing (`argparse` or `click`/`typer`) and terminal table formatting.
- Unit tests for the evaluators, timing wrappers, and report comparator using mocked LLM/retriever responses.
