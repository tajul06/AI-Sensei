<p align="center">
  <img src="client/logo/AI%20Sensei%20banner.png" alt="AI Sensei Banner" width="100%" />
</p>

<h1 align="center">
  <img src="client/logo/AI%20Sensei%20%20Logo.png" alt="AI Sensei Logo" width="36" valign="middle" />
  AI Sensei
</h1>
<p align="center">
  <strong>AI-powered study assistant and RAG application for authenticated PDF-based questions and streamed answers.</strong>
  <br />
  <em>React · FastAPI · LangGraph · Pinecone · NVIDIA NIM · Google Gemini · Supabase</em>
</p>

<p align="center">
  <a href="#quick-start"><img src="https://img.shields.io/badge/Quick_Start-4CAF50?style=for-the-badge" alt="Quick Start" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=for-the-badge" alt="License" /></a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/TypeScript-007ACC?style=flat&logo=typescript&logoColor=white" alt="TypeScript" />
  <img src="https://img.shields.io/badge/Python_3.14-3776AB?style=flat&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/React_19-20232A?style=flat&logo=react&logoColor=61DAFB" alt="React" />
  <img src="https://img.shields.io/badge/FastAPI-009688?style=flat&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/LangChain-1C3C3C?style=flat&logo=langchain&logoColor=white" alt="LangChain" />
  <img src="https://img.shields.io/badge/Supabase-3ECF8E?style=flat&logo=supabase&logoColor=white" alt="Supabase" />
</p>

---

## Demo Preview

> **Try Demo (Guest Mode):** Launch instant guest sessions pre-loaded with demo textbooks for **Math**, **Chemistry**, and **History**—no account required. Watch the quiet monospace status line (`Searching textbook...` → `Evaluating math...`) fold away as KaTeX display math (`$$...$$`) and clickable vermilion PDF page citations stream in.

- **Backend docs:** [server/README.md](server/README.md)
- **Frontend docs:** [client/README.md](client/README.md)

---

## Features

| Feature | Description |
|---|---|
| **PDF Question Answering** | Upload subject PDFs, parse with PyMuPDF4LLM / PyPDF (routing math-heavy and diagram pages to Gemini Vision at 150 DPI), chunk with LangChain, and ask questions scoped to user and subject. |
| **Streaming Responses** | Stream answers from the async FastAPI backend directly to the React interface with source emission. |
| **Bounded LangGraph Agent** | Orchestrate `search_textbook` (Pinecone + Jina Reranker) and safe local SymPy `evaluate_math` via a bounded `StateGraph` (`recursion_limit=10`), using NVIDIA NIM for routing/query-rewriting and Google Gemini for final synthesis. |
| **Retrieval & Reranking** | Retrieve candidate document chunks from Pinecone and rerank them with Jina AI prior to answer generation. |
| **Session History** | Persist and retrieve conversation history per subject session backed by Supabase. |
| **Supabase Authentication** | Secure API endpoints with JWT verification (`get_current_user`) supporting email/password and Google OAuth, plus quota checks. |
| **Math & Markdown Rendering** | Render LaTeX mathematical notation, tables, and formatted study notes with KaTeX (`remark-math`, `rehype-katex`) and Markdown. |
| **Security** | Path traversal protection via `sanitize_filename()` and strict file validation. |

<p align="center">
  <img width="100%" alt="AI Sensei Landing & Live Citation Preview" src="client/logo/landingPlight.png" />
  <img src="client/logo/rag_preview.webp" alt="AI Sensei Subject Hub & PDF Upload Demo" width="760" />
</p>

---

## Architecture

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px'}}}%%
graph LR
    A[Client<br/>React 19 + Vite] -->|Supabase session| B[Supabase<br/>Auth & History]
    A -->|Bearer API requests| C[FastAPI<br/>Backend API]
    C --> D[LangGraph<br/>Bounded StateGraph]
    D --> E[(Pinecone<br/>Vector Index)]
    D --> F[Gemini<br/>Embeddings]
    D --> G[Jina AI<br/>Reranker]
    D --> I[NVIDIA NIM<br/>Router & Rewrite]
    D --> J[SymPy<br/>Math Evaluator]
    D --> H[Google Gemini<br/>Final Synthesis]

    classDef client fill:#3B82F6,stroke:#2563EB,color:#fff,stroke-width:2px
    classDef service fill:#10B981,stroke:#059669,color:#fff,stroke-width:2px
    classDef data fill:#8B5CF6,stroke:#7C3AED,color:#fff,stroke-width:2px
    classDef external fill:#F43F5E,stroke:#E11D48,color:#fff,stroke-width:2px
    classDef auth fill:#F97316,stroke:#EA580C,color:#fff,stroke-width:2px

    class A client
    class C,D service
    class B auth
    class E data
    class F,G,H,I external
    class J service
```

### Key Components

- **LangGraph Agent & Tools (`server/services/agent_graph.py`, `server/services/agent_tools.py`)**: Bounded `StateGraph` (`recursion_limit=10`) with NVIDIA NIM routing/query-rewriting, `search_textbook` (Pinecone + score-preserving Jina Reranker), safe local SymPy `evaluate_math`, and Gemini `generate_final`.
- **RAG Pipeline (`server/services/rag_pipeline.py`)**: `RagPipelineService` streams LangGraph `v2` custom status events and `generate_final` tokens, persists history, and emits lean `__SOURCES__`.
- **Container & CI/CD (`server/Dockerfile`, `.github/workflows/docker-ghcr.yml`)**: Multi-stage `python:3.14-slim` image running `uvicorn` on port `8000`, built and pushed with SHA tags to `ghcr.io` for Azure Container Apps.
- **Vector Store & Ingestion (`server/services/load_vectorstore.py`, `server/services/pdf_loader.py`, `server/config/perser.py`)**: Async PDF loading (`load_with_pymupdf4llm`) with Gemini Vision transcription at 150 DPI for math-heavy/diagram pages, chunking, batched embedding (`create_embeddings_async`), and Pinecone upsertion with serialized concurrent ingestion.
- **Chat & Auth (`server/services/chat_history.py`, `server/services/chat_sessions.py`)**: Supabase-backed session and message persistence with JWT user authentication (`get_current_user`) and quota checks (`check_and_increment_quota`).
- **Evaluation (`eval/`)**: Offline evaluation and benchmark harness (`run_eval.py`, `eval_query.py`) for RAG pipeline latency and quality.
- **Knowledge Graph (`graphify-out/`)**: Project knowledge graph generated by `graphify` (`1,188` nodes, `1,976` edges, `81` communities).

---

## Quick Start

### Prerequisites

- **Python**: `3.14` (see `.python-version`)
- **Node.js**: `20+` and `npm`
- **External Services**: Credentials for Supabase, Pinecone, Google Gemini, and Jina AI (plus optional NVIDIA NIM for query routing/rewriting)

### 1. Backend Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r server/requirements.txt
```

### 2. Configuration

Create `server/.env` (see [server/.env.example](server/.env.example)):

```dotenv
PINECONE_API_KEY=your-pinecone-api-key
PINECONE_INDEX_NAME=your-pinecone-index
GOOGLE_API_KEY=your-google-api-key
JINA_API_KEY=your-jina-api-key
SUPABASE_URL=https://your-project-ref.supabase.co
SUPABASE_SECRET_KEY=your-supabase-secret-key

# Optional: NVIDIA NIM router & query rewriter
NVIDIA_API_KEY=your-nvidia-nim-api-key
NVIDIA_BASE_URL=https://integrate.api.nvidia.com/v1
NVIDIA_MODEL=nvidia/nemotron-3.5-lightning-30b-a3b

# Optional: Guest JWT secret (defaults to SUPABASE_SECRET_KEY)
GUEST_JWT_SECRET=
```

Copy `client/.env.example` to `client/.env` (or create `client/.env`):

```dotenv
VITE_SUPABASE_URL=https://your-project-ref.supabase.co
VITE_SUPABASE_ANON_KEY=your-supabase-anon-key
VITE_API_BASE_URL=http://localhost:8000
```

### 3. Run Locally

Start the backend from `server/`:

```powershell
cd server
uvicorn main:app --reload
```

Start the client in a separate terminal:

```powershell
cd client
npm install
npm run dev
```

- **Web Interface**: `http://localhost:5173`
- **API**: `http://localhost:8000`
- **Swagger UI**: `http://localhost:8000/docs`
- **ReDoc**: `http://localhost:8000/redoc`

---

## API Reference

All application endpoints except `GET /health` and `POST /auth/guest` require `Authorization: Bearer <token>` (Supabase user JWT or guest JWT).

| Method | Path | Description | Auth |
|---|---|---|---|
| `GET`, `HEAD` | `/health` | API health check. | Public |
| `POST` | `/auth/guest` | Issue a temporary guest JWT for Try Demo mode (5/hour). | Public |
| `POST` | `/upload_pdf/` | Upload, chunk, and index subject PDFs. | Bearer |
| `POST` | `/ask/` | Condense question, retrieve, rerank, and stream answer. | Bearer |
| `GET` | `/uploaded_files/` | List uploaded files for a subject. | Bearer |
| `DELETE` | `/uploaded_files/{file_id}` | Delete an uploaded file record and its vectors. | Bearer |
| `POST` | `/eval_query/` | Run an evaluation query against the RAG pipeline. | Bearer |
| `POST` | `/chat_sessions/` | Create a new subject session. | Bearer |
| `GET` | `/chat_sessions/` | List all user chat sessions. | Bearer |
| `GET` | `/chat_sessions/{session_id}/history` | Fetch message history for a session. | Bearer |

Supported subjects: `Physics`, `Chemistry`, `Biology`, `Math`, `Bangla`, `English`, `History`, `Geography`, `Philosophy`, `Literature`, `Social Science`, and `Religion`.

---

## Evaluation & Benchmarks

Run the offline RAG evaluation and benchmark scripts in `eval/` (`run_eval.py`, `eval_query.py`) to measure retrieval quality and pipeline latency.

### Benchmark Results (`eval/eval_results.csv`, n = 38)

| Mode | Hit@5 | MRR | Faithfulness | Refusal Accuracy | Avg Latency |
|---|---|---|---|---|---|
| `baseline` | 0.562 | 0.297 | 0.974 | 0.974 | 5.63s |
| `reranked` | 0.625 | 0.297 | 0.974 | 0.974 | 6.44s |

---

## Configuration Reference

### Backend (`server/.env`)

| Variable | Description | Requirement |
|---|---|---|
| `PINECONE_API_KEY` | Pinecone API key | Required |
| `PINECONE_INDEX_NAME` | Pinecone vector index name | Required |
| `GOOGLE_API_KEY` | Google Gemini API key (generation, vision, embeddings) | Required |
| `JINA_API_KEY` | Jina AI reranking API key | Required |
| `SUPABASE_URL` | Supabase project endpoint | Required |
| `SUPABASE_SECRET_KEY` | Supabase service secret key | Required |
| `NVIDIA_API_KEY` | NVIDIA NIM API key for router/query-rewriting | Optional |
| `NVIDIA_BASE_URL` | NVIDIA NIM OpenAI-compatible base URL | Optional (default: `https://integrate.api.nvidia.com/v1`) |
| `NVIDIA_MODEL` | NVIDIA NIM model identifier | Optional (default: `meta/llama-3.3-70b-instruct`) |
| `GUEST_JWT_SECRET` | Secret used to sign/verify guest JWTs | Optional (defaults to `SUPABASE_SECRET_KEY`) |
| `GEMINI_BASE_URL` | Custom Gemini base URL (e.g., Cloudflare AI Gateway) | Optional |
| `CF_AIG_TOKEN` | Cloudflare AI Gateway auth token | Optional |
| `MAX_UPLOAD_SIZE_MB` | Maximum PDF upload size in MB | Optional (default: `25`) |

### Frontend (`client/.env`)

| Variable | Description | Default |
|---|---|---|
| `VITE_SUPABASE_URL` | Supabase project URL | Required |
| `VITE_SUPABASE_ANON_KEY` | Supabase anonymous public key | Required |
| `VITE_API_BASE_URL` | FastAPI backend base URL | `http://localhost:8000` |

---

## Tech Stack

| Layer | Technologies |
|---|---|
| **Client** | React 19, TypeScript, Vite, React Router, Supabase JS, Lucide React |
| **Client Rendering** | React Markdown, remark-gfm, remark-math, rehype-katex, KaTeX |
| **Backend** | Python 3.14, FastAPI, Uvicorn, Pydantic, SlowAPI |
| **AI & Orchestration** | LangGraph, LangChain (Core, Community, Classic, Splitters), Google Gemini (`langchain-google-genai`), NVIDIA NIM (`langchain-openai`), Jina AI, SymPy |
| **Vector & Storage** | Pinecone (Vector Index), Supabase (PostgreSQL Auth & Chat History) |
| **Document Processing** | PyMuPDF4LLM (`pymupdf4llm`), PyPDFLoader, RecursiveCharacterTextSplitter |

---

## Project Structure

```text
Ai Sensei/
├── client/                    # React 19 + TypeScript + Vite frontend
│   ├── src/
│   │   ├── components/        # Chat, upload, session, and notification UI
│   │   ├── contexts/          # Supabase authentication context
│   │   ├── lib/               # API, constants, and Supabase clients
│   │   └── pages/             # Authentication and chat pages
│   ├── public/                # Static client assets
│   ├── package.json           # npm scripts and dependencies
│   └── vercel.json            # SPA rewrite configuration
├── server/                    # FastAPI application, RAG pipeline, and pytest suite
│   ├── api/                   # HTTP route handlers
│   ├── config/                # Models, prompts, subjects, and retrieval settings
│   ├── middlewares/           # Exception middleware
│   ├── services/              # Auth, LLM, vector, quota, and history services
│   ├── tests/                 # Server pytest suite
│   ├── main.py                # FastAPI application entry point
│   └── requirements.txt       # Python dependencies
├── eval/                      # Offline evaluation & benchmark harness
├── docs/                      # Design specs and architecture documentation
├── graphify-out/              # Knowledge graph & architecture report
├── .github/                   # CI/CD workflows
├── pyproject.toml             # Root Python project metadata
├── LICENSE                    # MIT License
└── README.md                  # Project documentation
```

---

## Testing & Linting

### Backend

```powershell
$env:PYTHONPATH="server"
pytest server/tests -m "not integration"
```

### Frontend

```powershell
cd client
npm test
npm run lint
npm run build
npm run preview
```

---

## Deployment

### Frontend (Vercel)

The client is configured for Vercel deployment with `client/vercel.json`:
- **Root Directory**: `client`
- **Build Command**: `npm run build`
- **Output Directory**: `dist`
- **Environment Variables**: Configure `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`, and `VITE_API_BASE_URL`.

### Backend (Docker / Azure Container Apps)

Build and run the multi-stage container defined in [server/Dockerfile](server/Dockerfile) (automated CI/CD pushes SHA-tagged images to `ghcr.io` via [.github/workflows/docker-ghcr.yml](.github/workflows/docker-ghcr.yml)), or run directly from `server/`:

```powershell
cd server
uvicorn main:app --host 0.0.0.0 --port 8000
```

Set `VITE_API_BASE_URL` in the frontend to point to the deployed backend URL.

---

## Limitations

- **External Service Dependencies**: Requires active Google Gemini, Pinecone, Supabase, and Jina AI credentials (plus optional NVIDIA NIM) and network access; offline/local-only LLM execution is not supported out of the box.

---

## Contributing

1. Fork the repository.
2. Create a feature branch (`git checkout -b feature/name`).
3. Make focused changes and run tests.
4. Open a pull request with a concise description of the changes.

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.
