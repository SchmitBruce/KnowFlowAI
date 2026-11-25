# KnowFlow AI

KnowFlow AI is a full-stack document question-answering application built with FastAPI, React, ChromaDB, and DeepSeek/Gemini/OpenAI. It is based on an open-source RAG MVP and is being evolved into a tested, operable, and security-conscious portfolio project.

## Current Status

- S1 page parsing, S2 document registry, S3 conversation persistence and S4 authentication/ownership/upload hardening are committed.
- Uploads and reindex requests return `202` and index in a background queue ([ADR-005](docs/adr/ADR-005-background-indexing.md)); chat runs off the event loop on both endpoints.
- The frontend signs in, lists documents and conversations, streams answers with sanitised Markdown, and keeps the open thread in the URL (`/chat/{id}?doc={document_id}`), so refresh and deep links work.
- The quality gate is green locally and wired to GitHub Actions: Ruff, mypy, pytest with an 85% coverage floor, ESLint, Jest, a production build and 5 browser smoke tests.
- Docker Compose, the Nginx `/api` proxy, and real-model Q&A remain unverified because Docker and API keys are unavailable.
- Retrieval quality is still unmeasured (no golden set / recall@k); see [docs/known_issues.md](docs/known_issues.md) KF-021.

## Architecture

```mermaid
flowchart LR
    U[Browser] --> N[Nginx or React Dev Server]
    N --> FE[React SPA]
    N -->|/api| API[FastAPI]
    API --> AUTH[Auth / Current User Dependency]
    API --> D[Document Router]
    API --> C[Chat Router]
    AUTH --> DB[(SQLite)]
    D --> DS[Document Service]
    D --> P[Document Processor]
    C --> CS[Conversation Service]
    CS --> DB
    C --> R[RAG Service]
    DS --> P
    P --> E[Embedding Provider]
    P --> V[(ChromaDB)]
    R --> V
    R --> L[DeepSeek / Gemini / OpenAI]
```

S1–S5 are committed: page-level parsing, the document registry, conversation persistence, JWT auth with SQL and vector ownership filters, and background indexing (ADR-005). The frontend drives the main flow from register to cited answer to refresh-restore. Remaining gaps are vector governance (S6), retrieval evaluation (S7), and deployment verification — tracked with priorities in [docs/backlog.md](docs/backlog.md). Detailed boundaries live in [ARCHITECTURE.md](ARCHITECTURE.md), [docs/architecture.md](docs/architecture.md), and [docs/important_decisions.md](docs/important_decisions.md).

## Repository Layout

```text
backend/             FastAPI application and pytest tests
frontend/            React application and Nginx configuration
docs/                Current knowledge base, ADRs, historical baseline notes, and screenshots
scripts/             Local quality-gate scripts
PROJECT_OVERVIEW.md  Product scope and success criteria
ARCHITECTURE.md      Current and target architecture
DEVELOPMENT_PLAN.md  Phased tasks, acceptance criteria, and progress
TODO.md              Current executable work
CHANGELOG.md         Factual change history
AGENTS.md            Engineering and AI-agent conventions
CODEBUDDY.md         WorkBuddy and cross-agent handoff guide
```

The `docs/` directory contains both current cross-agent knowledge-base files and the old `docs/baseline/` materials. Treat `docs/project_overview.md`, `docs/architecture.md`, and the source code as current; `docs/baseline/` is historical context.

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

Configure `DEEPSEEK_API_KEY` in `backend/.env` for generated answers. DeepSeek speaks the OpenAI protocol, so it reuses the `openai` SDK with `DEEPSEEK_BASE_URL`; Gemini and OpenAI remain available as fallbacks, in the order set by `LLM_PROVIDER_ORDER`. OpenAI is still the only source of real embeddings — DeepSeek has no embeddings endpoint, so with only that key retrieval runs on Sentence Transformers or the zero-vector fallback. Without any provider key, the application still starts and returns offline retrieval results.

```powershell
cd backend
..\.venv\Scripts\python.exe -m app.main
```

The API is available at `http://127.0.0.1:8000` and Swagger UI at `http://127.0.0.1:8000/docs`.

Authentication is configured through `JWT_SECRET_KEY`, which now ships in both example files.

- `backend/.env.example` carries a **development-only placeholder** so a fresh checkout can register and log in immediately. Replace it before exposing the API.
- `.env.example` (Docker/Compose) leaves it empty on purpose: when `ENVIRONMENT=production` the API refuses to start without a secret of at least 32 characters, instead of booting and answering `503` from every protected route.

Generate a real secret:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

The frontend still does not send a Bearer token, so the browser flow remains incomplete (`KF-002`).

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
| `DEEPSEEK_API_KEY` | DeepSeek API key (answer generation) | empty |
| `DEEPSEEK_BASE_URL` | DeepSeek endpoint; no trailing `/v1` | `https://api.deepseek.com` |
| `DEEPSEEK_CHAT_MODEL` | DeepSeek chat model | `deepseek-chat` |
| `LLM_PROVIDER_ORDER` | Provider priority, comma-separated (`deepseek,gemini,openai`) | `deepseek,gemini,openai` |
| `GOOGLE_API_KEY` | Gemini API key | empty |
| `OPENAI_API_KEY` | OpenAI API key (chat fallback and embeddings) | empty |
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
| `SOURCE_SNIPPET_CHARS` | Characters kept per citation snippet | `280` |
| `CHAT_HISTORY_LIMIT` | Maximum persisted messages loaded for chat context | `20` |
| `JWT_SECRET_KEY` | JWT signing secret, at least 32 characters; required when `ENVIRONMENT=production` | dev placeholder in `backend/.env.example`, empty for Docker |
| `JWT_EXPIRE_MINUTES` | Access-token lifetime in minutes | `60` |
| `AUTH_RATE_LIMIT_PER_MINUTE` | Login/register requests per client per minute | `10` |
| `UPLOAD_RATE_LIMIT_PER_MINUTE` | Uploads per authenticated user per minute | `30` |
| `CORS_ALLOW_CREDENTIALS` | Whether CORS credentials are enabled | `true` |

`REACT_APP_API_BASE_URL` is optional. Leave it empty when the SPA and API share an origin through Nginx.

`UVICORN_LOOP` accepts a uvicorn preset (`auto`, `asyncio`, `uvloop`, `none`) or a `<module>:<attribute>` import string for a custom event loop factory. Some Windows hosts cannot accept connections on uvicorn's default Proactor loop and log `Accept failed on a socket` with `WinError 10014`; on those machines set `UVICORN_LOOP=asyncio:SelectorEventLoop`. Leave it at `auto` on Linux, macOS, and in containers.

Do not commit `.env`, provider keys, uploads, Chroma data, or local model caches.

## Migrating an S2/S3 database

Databases created before S4 have no `owner_id`, and the API rejects them because every query is owner-scoped. SQLite cannot add a non-null foreign key in place, so the tables are rebuilt:

```powershell
.\.venv\Scripts\python.exe scripts\migrate_s2_s3_database.py --owner-email you@example.com          # report only
.\.venv\Scripts\python.exe scripts\migrate_s2_s3_database.py --owner-email you@example.com --apply  # backup + rebuild
```

The account must exist first: start the API once so `users` is created, register, stop the API, then migrate. `--apply` copies the database next to the original before touching it, assigns every existing row to that account, and prints the row counts plus any `PRAGMA foreign_key_check` violation. Re-running is a no-op.

## API

| Method | Endpoint | Current behavior |
|---|---|---|
| `POST` | `/api/auth/register` | Create a user and return a JWT; current working tree only |
| `POST` | `/api/auth/login` | Validate credentials and return a JWT; current working tree only |
| `GET` | `/api/health` | Health check with request ID header |
| `POST` | `/api/documents/upload` | Requires Bearer auth; validates and stores the file, returns `202` with `status: "processing"` and indexes in the background |
| `GET` | `/api/documents` | Requires Bearer auth; returns the current user's paginated documents, newest first |
| `GET` | `/api/documents/{id}` | Requires Bearer auth; returns owned document metadata and indexing status (`processing` / `ready` / `failed`) |
| `DELETE` | `/api/documents/{id}` | Requires Bearer auth; deletes owned registry row, vector chunks, and stored file |
| `POST` | `/api/documents/{id}/reindex` | Requires Bearer auth; queues a rebuild (`202`; `409` while already indexing) |
| `GET` | `/api/documents/list` | Deprecated compatibility alias; requires Bearer auth |
| `POST` | `/api/chat/` | Requires Bearer auth; retrieve context and generate an answer |
| `POST` | `/api/chat/stream` | Requires Bearer auth; same answer as SSE (`start`, `sources`, `token`, `error`, `close`) |
| `GET` | `/api/chat/` | Requires Bearer auth; lists the current user's conversations (`limit`, `offset`) with message counts |
| `GET` | `/api/chat/{id}` | Requires Bearer auth; return an owned persisted conversation |
| `PATCH` | `/api/chat/{id}` | Requires Bearer auth; rename an owned conversation (1-60 characters, whitespace collapsed) |
| `DELETE` | `/api/chat/{id}` | Requires Bearer auth; delete an owned conversation and its messages |
| `GET` | `/api/chat/conversation/{id}` | Deprecated compatibility alias; requires Bearer auth |

Streaming uses the protocol in [ADR-003](docs/adr/ADR-003-streaming-answer-protocol.md). `EventSource` cannot send an `Authorization` header or a JSON body, so `frontend/src/chatStream.js` posts with `fetch` and parses the frames from a `ReadableStream`; the SPA renders tokens as they arrive and can abort generation. Behind Nginx, `/api/chat/stream` needs `proxy_buffering off`, which `frontend/nginx.conf` already configures.

The React SPA signs in through the two `/api/auth` endpoints, stores the bearer token in `localStorage` under `knowflow.access_token`, and attaches it to every API call through `frontend/src/auth.js`. A `401` on an authenticated request clears the session and returns to the sign-in screen. The storage trade-off and its review triggers are recorded in [docs/important_decisions.md](docs/important_decisions.md) (AUTH-002).

Assistant answers are rendered with `marked` and sanitised by DOMPurify before insertion, because document text reaches the DOM (`frontend/src/Markdown.js`). Remote images, scripts, event handlers and inline styles are removed.

Supported upload suffixes are `.pdf`, `.docx` and `.pptx`. Legacy `.doc`/`.ppt` files return `415` and must be converted before upload.

Because indexing is asynchronous, a parse failure no longer changes the upload status code: the document row ends up `failed` with a readable `error_message`, and the sidebar shows it. The SPA polls `GET /api/documents` every 1.5 s while any document is processing (capped at ~3 minutes) and disables the composer until the selected document is ready.

## Quality Checks

Run the repository quality gate after installing dependencies:

```powershell
.\scripts\check.cmd      # use this if PowerShell refuses to run .ps1
.\scripts\check.ps1
```

Linux/macOS:

```bash
bash scripts/check.sh
```

`check.cmd` only wraps the same script with `-ExecutionPolicy Bypass` scoped to that one process, which is what a default Windows install needs before it will run any `.ps1`. Both frontends of the gate accept the same options: `-RunE2E` (or `RUN_E2E=1`) adds the browser smoke test, `-SkipFrontend` (or `SKIP_FRONTEND=1`) stops after the backend.

The gate runs Ruff, mypy, pytest (with an 85% coverage floor), ESLint, React tests, and a production frontend build. Individual commands are available through `backend/requirements-dev.txt` and `frontend/package.json`.

GitHub Actions runs the same commands on every push and pull request: `.github/workflows/ci.yml` has a backend job (Python 3.11 for the Docker image and 3.13 for the dev venv), a frontend job, and an E2E job that installs Playwright's Chromium. A local pass therefore means the same commands pass in CI; the workflow itself has not run on GitHub yet because the repository has no remote.

If pytest fails at setup with `PermissionError: [WinError 5]` on `%TEMP%\pytest-of-LEE`, that directory is unusable on the machine, not the tests. Point the run at a fresh directory:

```powershell
$env:PYTEST_BASETEMP = "E:/YourPath/.pytest_tmp/run-$(Get-Date -Format HHmmss)"
.\scripts\check.cmd -RunE2E
```

Use forward slashes, and do not reuse one basetemp directory: pytest empties it at the start of every run, so a directory that cannot be deleted fails every run after the first. The gate leaves the location alone unless `PYTEST_BASETEMP` is set.

Last recorded run (2026-11-25): Ruff clean, mypy 34 source files clean, pytest 168 passed with 90.0% coverage, ESLint 0 warnings, Jest 11 suites / 75 tests, production build compiled, Playwright 5 browser smoke tests passed (Microsoft Edge).

Browser smoke test (optional, needs a browser):

```powershell
cd frontend
npm run test:e2e          # no download: reuses Edge or Chrome if present
```

`playwright.config.js` picks an already installed Microsoft Edge first, then Google Chrome, and only falls back to Playwright's bundled Chromium — which requires `npx playwright install chromium` (about 130 MB from a CDN that is blocked or very slow on some networks). Pin a browser with `E2E_CHANNEL=msedge|chrome`, or set `E2E_CHANNEL=bundled` to force the downloaded build, which is what a CI runner without a system browser will use.

It drives the real bundle in a browser with `/api/**` stubbed by `page.route`, so it needs no backend or API key. Add `-RunE2E` to `scripts/check.ps1` to include it in the gate. See `frontend/tests/e2e/chat-pipeline.spec.js`.

End-to-end answer smoke (optional, needs a provider key):

```powershell
.\.venv\Scripts\python.exe scripts\smoke_deepseek.py
```

Starts a real uvicorn in a throwaway workspace, uploads a two-page PDF, then checks indexing, a batch answer, the SSE stream, and a follow-up turn over real HTTP. It skips itself when no provider key is configured, and it redirects the registry, uploads and Chroma under `.pytest_tmp`, so the developer database is never touched.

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

- Indexing runs on a small in-process thread pool (`INDEX_WORKERS`, default 2). A process restart loses queued jobs; startup marks them `failed` so the document can be reindexed by hand. Multiple workers each keep their own pool, so there is no global concurrency cap (ADR-005 §5).
- The rate limiter is in-process: multiple workers or a real reverse proxy make the counters per-worker and per-proxy-IP. See KF-010.
- The vector-store distance metric and embedding model version are not yet governed (KF-007); chunks now carry `owner_id`, and every retrieval path filters by it.
- Docker Compose and the Nginx `/api` proxy remain unverified because Docker is not installed in the current environment.
- Without `sentence-transformers` installed, embeddings fall back to zero-filled vectors, so retrieval exercises the pipeline but returns chunks in insertion order rather than by semantic rank. This now matters in practice: DeepSeek provides answers but no embeddings, so a DeepSeek-only deployment still retrieves without semantic ranking.
- `google.generativeai` is end-of-life and logs a FutureWarning at import; migrating to `google.genai` is tracked in `TODO.md`.
- No Python dependency lock file yet; `requirements.txt` and `requirements-dev.txt` carry bounded version ranges only.
- Playwright covers the UI against a stubbed API. The DeepSeek path is covered by a separate real-HTTP smoke run, not by CI (KF-021).
- Prompt-injection resistance is a prompt-level mitigation plus sanitised rendering, not a hard boundary (KF-020).

## Documentation

- [PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md)
- [ARCHITECTURE.md](ARCHITECTURE.md)
- [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md)
- [TODO.md](TODO.md)
- [CHANGELOG.md](CHANGELOG.md)
- [AGENTS.md](AGENTS.md)
- [CODEBUDDY.md](CODEBUDDY.md)
- [docs/project_overview.md](docs/project_overview.md)
- [docs/architecture.md](docs/architecture.md)
- [docs/development_log.md](docs/development_log.md)
- [docs/current_progress.md](docs/current_progress.md)
- [docs/known_issues.md](docs/known_issues.md)
- [docs/backlog.md](docs/backlog.md)
- [docs/important_decisions.md](docs/important_decisions.md)
- [REDEVELOPMENT_PLAN.md](REDEVELOPMENT_PLAN.md)

## License

MIT. See [LICENSE](LICENSE).
