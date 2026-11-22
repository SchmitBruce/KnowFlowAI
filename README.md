# KnowFlow AI

KnowFlow AI is a full-stack document question-answering application built with FastAPI, React, ChromaDB, and Google Gemini. It is based on an open-source RAG MVP and is being evolved into a tested, operable, and security-conscious portfolio project.

## Current Status

- Phase 0 (repository governance and runnable baseline) is in progress.
- The backend quality gate runs green locally: Ruff, mypy, and 23 pytest cases.
- The frontend quality gate runs green locally: ESLint, 5 Jest cases, and a production build.
- The API has been smoke-tested against a live server: `/api/health`, `/`, upload suffix validation, chat error masking, and structured request logs with request ID, status, and latency.
- Docker Compose and the Nginx `/api` proxy are still configuration-only, because Docker is not installed in the current environment.

See [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) for the task-level status and acceptance criteria.

## Architecture

```mermaid
flowchart LR
    U[Browser] --> N[Nginx or React Dev Server]
    N --> FE[React SPA]
    N -->|/api| API[FastAPI]
    API --> D[Document Router]
    API --> C[Chat Router]
    D --> P[Document Processor]
    P --> E[Embedding Provider]
    P --> V[(ChromaDB)]
    C --> R[RAG Service]
    R --> V
    R --> L[Gemini or OpenAI]
```

The current baseline keeps conversations in memory and performs indexing synchronously. Persistence, background jobs, page-accurate citations, authentication, and retrieval evaluation are planned in later phases. Detailed boundaries and target architecture are documented in [ARCHITECTURE.md](ARCHITECTURE.md).

## Repository Layout

```text
backend/             FastAPI application and pytest tests
frontend/            React application and Nginx configuration
docs/                Baseline notes and screenshots
scripts/             Local quality-gate scripts
PROJECT_OVERVIEW.md  Product scope and success criteria
ARCHITECTURE.md      Current and target architecture
DEVELOPMENT_PLAN.md  Phased tasks, acceptance criteria, and progress
TODO.md              Current executable work
CHANGELOG.md         Factual change history
AGENTS.md            Engineering and AI-agent conventions
```

## Quick Start

### Prerequisites

- Python 3.11+
- Node.js 18+ and npm
- Docker only when using the container deployment path

### 1. Backend

From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements-dev.txt
Copy-Item backend\.env.example backend\.env
```

Configure `GOOGLE_API_KEY` in `backend/.env` for generated answers. OpenAI is optional and is used for embeddings and as a chat fallback. Without provider keys, the application can still start and return offline retrieval results.

```powershell
cd backend
..\.venv\Scripts\python.exe -m app.main
```

The API is available at `http://127.0.0.1:8000` and Swagger UI at `http://127.0.0.1:8000/docs`.

### 2. Frontend

In another terminal:

```powershell
cd frontend
npm ci
Copy-Item .env.example .env.development.local
npm start
```

Open `http://localhost:3000`. `.env.development.local` is read by `npm start` only, so it cannot leak a local API address into tests or the production build.

On Windows, `START_PROJECT.bat` opens both development servers and applies the local API default.

If `npm ci` stalls, the default registry is usually the bottleneck. Retry against a mirror:

```powershell
npm ci --registry=https://registry.npmmirror.com
```

### Docker

```powershell
Copy-Item .env.example .env
docker compose up --build
```

Open `http://127.0.0.1`. The frontend Nginx container serves the SPA and proxies `/api` to the backend service.

### Visual Studio Code

The repository ships shared editor configuration under `.vscode/`. Open the folder with `File > Open Folder`, accept the recommended extensions, and select `.venv` as the interpreter when prompted.

Run and debug from the Run and Debug view:

| Configuration | Purpose |
|---|---|
| `Backend: FastAPI` | Runs `python -m app.main` with `backend/.env`, so breakpoints work in routers and services |
| `Backend: Pytest` | Debugs the backend suite |
| `Backend: Current File` | Debugs the active Python file |
| `Frontend: Dev Server (npm)` | Runs `npm run start` in a terminal without attaching a browser |
| `Frontend: Edge` / `Frontend: Chrome` | Starts the dev server task and attaches the browser; close all running browser windows first |
| `Full Stack: Backend + Frontend` | Launches both sides together |

Tasks are available through `Terminal > Run Task`:

| Task | Purpose |
|---|---|
| `env: bootstrap` | Installs backend and frontend dependencies |
| `backend: run (dev server)` | Starts the API with autoreload |
| `backend: pytest` / `backend: ruff` / `backend: mypy` | Individual backend checks |
| `frontend: start` / `frontend: lint` / `frontend: test` / `frontend: build` | Individual frontend checks |
| `check: backend` / `check: frontend` / `check: all` | Quality gates, mirroring `scripts/check.ps1` |

Keep `UVICORN_RELOAD=false` in `backend/.env` while debugging; the reload worker runs in a subprocess that the debugger does not follow.

## Configuration

The backend uses `pydantic-settings`. Local development reads `backend/.env`; Docker Compose reads the repository-root `.env`.

| Variable | Purpose | Default |
|---|---|---|
| `ENVIRONMENT` | Runtime environment name | `development` |
| `HOST` / `PORT` | FastAPI bind address | `127.0.0.1:8000` |
| `LOG_LEVEL` | Application log level | `INFO` |
| `UVICORN_LOOP` | Dev-server event loop, see the Windows note below | `auto` |
| `UVICORN_RELOAD` | Autoreload for the local dev server | `false` |
| `CORS_ORIGINS` | Comma-separated allowed browser origins | localhost origins |
| `GOOGLE_API_KEY` | Gemini API key | empty |
| `OPENAI_API_KEY` | OpenAI API key | empty |
| `UPLOAD_DIR` | Uploaded file directory | `backend/uploads` |
| `CHROMA_DIR` | Chroma persistence directory | `backend/chroma_db` |
| `DATABASE_PATH` | SQLite registry file | `backend/data/knowflow.db` |
| `DATABASE_URL` | Optional SQLAlchemy URL overriding `DATABASE_PATH` | empty |
| `MAX_UPLOAD_SIZE_MB` | Upload size cap | `50` |
| `CHROMA_ANONYMIZED_TELEMETRY` | ChromaDB usage telemetry to PostHog | `false` |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | Chunking parameters | `1000` / `200` |
| `RETRIEVAL_DISTANCE_THRESHOLD` | Similarity acceptance threshold | `1.5` |
| `DEFAULT_SEARCH_RESULTS` | General retrieval limit | `8` |
| `QUESTION_SEARCH_RESULTS` | Question retrieval limit | `12` |
| `BROAD_SEARCH_RESULTS` | Summary and quiz retrieval limit | `15` |
| `CHAT_HISTORY_LIMIT` | Maximum persisted messages loaded for chat context | `20` |

`REACT_APP_API_BASE_URL` is optional. Leave it empty when the SPA and API share an origin through Nginx.

`UVICORN_LOOP` accepts a uvicorn preset (`auto`, `asyncio`, `uvloop`, `none`) or a `<module>:<attribute>` import string for a custom event loop factory. Some Windows hosts cannot accept connections on uvicorn's default Proactor loop and log `Accept failed on a socket` with `WinError 10014`; on those machines set `UVICORN_LOOP=asyncio:SelectorEventLoop`. Leave it at `auto` on Linux, macOS, and in containers.

Do not commit `.env`, provider keys, uploads, Chroma data, or local model caches.

## API

| Method | Endpoint | Current behavior |
|---|---|---|
| `GET` | `/api/health` | Health check with request ID header |
| `POST` | `/api/documents/upload` | Validate, store, and synchronously index one document |
| `GET` | `/api/documents` | Paginated document registry, newest first |
| `GET` | `/api/documents/{id}` | Document metadata and indexing status |
| `DELETE` | `/api/documents/{id}` | Delete registry row, vector chunks, and stored file |
| `POST` | `/api/documents/{id}/reindex` | Rebuild vector chunks for an existing document |
| `GET` | `/api/documents/list` | Deprecated compatibility alias for `GET /api/documents` |
| `POST` | `/api/chat/` | Retrieve context and generate an answer |
| `GET` | `/api/chat/{id}` | Return a persisted conversation and ordered messages |
| `GET` | `/api/chat/conversation/{id}` | Deprecated compatibility alias for conversation history |

Supported upload suffixes are `.pdf` and `.docx`. Legacy `.doc` files return `415` and must be converted before upload.

## Quality Checks

Run the repository quality gate after installing dependencies:

```powershell
.\scripts\check.ps1
```

Linux/macOS:

```bash
bash scripts/check.sh
```

The gate runs Ruff, mypy, pytest, ESLint, React tests, and a production frontend build. Individual commands are available through `backend/requirements-dev.txt` and `frontend/package.json`.

## Sample Documents

Generate reproducible fixtures for the upload and retrieval path:

```powershell
.\.venv\Scripts\python.exe scripts\make_sample_docs.py
```

This writes a two-page PDF and a DOCX into `backend/samples/`, which is gitignored so binary fixtures stay out of the repository. Upload them through the UI or:

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/documents/upload -F "file=@backend/samples/knowflow-policy.pdf"
```

## Known Limitations

- Upload and indexing run synchronously and can block a request for large files.
- There is no authentication, authorization, or rate limiting yet.
- The vector-store distance metric and embedding model version are not yet governed.
- Docker Compose and the Nginx `/api` proxy remain unverified because Docker is not installed in the current environment.
- Without `sentence-transformers` installed, embeddings fall back to zero-filled vectors, so retrieval exercises the pipeline but returns chunks in insertion order rather than by semantic rank.
- `google.generativeai` is end-of-life and logs a FutureWarning at import; migrating to `google.genai` is tracked in `TODO.md`.
- No Python dependency lock file yet; `requirements.txt` and `requirements-dev.txt` carry bounded version ranges only.

## Documentation

- [PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md)
- [ARCHITECTURE.md](ARCHITECTURE.md)
- [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md)
- [TODO.md](TODO.md)
- [CHANGELOG.md](CHANGELOG.md)
- [AGENTS.md](AGENTS.md)
- [REDEVELOPMENT_PLAN.md](REDEVELOPMENT_PLAN.md)

## License

MIT. See [LICENSE](LICENSE).
