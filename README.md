# KnowFlow AI

KnowFlow AI 是一个基于 FastAPI、React、ChromaDB 以及 DeepSeek / Gemini / OpenAI 构建的全栈智能文档问答应用。项目起源于一个开源 RAG MVP，并持续演进为一个具备完善测试、可运维性与安全意识的工程化作品集项目。

## 当前状态

- S1 页级解析、S2 文档注册表、S3 会话持久化以及 S4 认证/归属权隔离/上传安全加固均已提交。
- 文档上传与重建索引接口返回 `202`，并在后台队列中异步执行索引（参见 [ADR-005](docs/adr/ADR-005-background-indexing.md)）；批量问答与流式问答两个端点均已脱离事件循环阻塞执行。
- 前端支持注册登录、文档与会话列表管理、经安全过滤的 Markdown 流式回答渲染，并将当前会话状态同步至 URL（`/chat/{id}?doc={document_id}`），支持页面刷新与深链恢复。
- 质量门禁已在本地跑通并接入 GitHub Actions：包含 Ruff、mypy、85% 覆盖率下限的 pytest、ESLint、Jest、前端生产构建以及 5 例浏览器冒烟测试。
- 由于缺少 Docker 环境与在线 API Key，Docker Compose、Nginx `/api` 反向代理与真实模型问答链路尚未完全验证。
- 检索质量尚未建立量化评测（缺少黄金测试集 / recall@k）；详见 [docs/known_issues.md](docs/known_issues.md) 中的 `KF-021`。

## 系统架构

```mermaid
flowchart LR
    U[浏览器] --> N[Nginx 或 React 开发服务器]
    N --> FE[React SPA]
    N -->|/api| API[FastAPI]
    API --> AUTH[鉴权 / 当前用户依赖]
    API --> D[文档路由]
    API --> C[对话路由]
    AUTH --> DB[(SQLite)]
    D --> DS[文档服务]
    D --> P[文档处理器]
    C --> CS[会话服务]
    CS --> DB
    C --> R[RAG 服务]
    DS --> P
    P --> E[Embedding 提供方]
    P --> V[(ChromaDB)]
    R --> V
    R --> L[DeepSeek / Gemini / OpenAI]
```

S1–S5 阶段能力已提交：页级文档解析、文档注册表、会话持久化、基于 JWT 的认证与 SQL/向量双层归属权过滤，以及后台异步索引（ADR-005）。前端已打通从注册登录、带溯源引用的问答到刷新恢复的主流程。剩余待完善项包括向量库治理（S6）、检索效果评测（S7）以及容器部署验证，具体优先级见 [docs/backlog.md](docs/backlog.md)。详细的模块边界说明见 [ARCHITECTURE.md](ARCHITECTURE.md)、[docs/architecture.md](docs/architecture.md) 与 [docs/important_decisions.md](docs/important_decisions.md)。

## 仓库目录结构

```text
backend/             FastAPI 后端应用与 pytest 测试
frontend/            React 前端应用与 Nginx 配置
docs/                当前跨 Agent 知识库、ADR、历史基线评估与截图
scripts/             本地质量门禁与辅助脚本
PROJECT_OVERVIEW.md  产品范围与成功标准
ARCHITECTURE.md      当前架构与目标架构
DEVELOPMENT_PLAN.md  分阶段任务、验收标准与进度
TODO.md              当前可执行待办事项
CHANGELOG.md         基于事实的变更历史
AGENTS.md            工程规范与 AI 代理协作约定
CODEBUDDY.md         WorkBuddy 及跨 Agent 交接指南
```

`docs/` 目录同时包含当前的跨 Agent 知识库文档和早期的 `docs/baseline/` 基线材料。请以 `docs/project_overview.md`、`docs/architecture.md` 以及实际源码作为当前事实基线；`docs/baseline/` 仅作历史背景参考。

## 快速开始

### 环境要求

- Python 3.11+
- Node.js 18+ 及 npm
- Docker（仅在使用容器化部署路径时需要）

### 1. 后端

在仓库根目录执行：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements-dev.txt
Copy-Item backend\.env.example backend\.env
```

在 `backend/.env` 中配置 `DEEPSEEK_API_KEY` 用于生成回答。DeepSeek 兼容 OpenAI 协议，因此直接复用 `openai` SDK 并配合 `DEEPSEEK_BASE_URL`；Gemini 和 OpenAI 仍可作为回退提供方，按 `LLM_PROVIDER_ORDER` 指定的顺序依次尝试。目前只有 OpenAI 提供真实的云端向量嵌入（DeepSeek 无 Embeddings 端点），因此仅配置 DeepSeek Key 时，检索将使用本地 Sentence Transformers 或降级为零向量回退。即使不配置任何模型 API Key，应用依然可以启动并返回离线检索结果。

```powershell
cd backend
..\.venv\Scripts\python.exe -m app.main
```

启动后后端 API 地址为 `http://127.0.0.1:8000`，Swagger 接口文档地址为 `http://127.0.0.1:8000/docs`。

用户认证通过 `JWT_SECRET_KEY` 配置，两个示例环境文件均已包含该配置项：

- `backend/.env.example` 内置了一个**仅限本地开发使用的占位密钥**，便于新拉取代码后直接注册与登录；对外暴露 API 前务必替换。
- `.env.example`（用于 Docker/Compose）刻意将其留空：当 `ENVIRONMENT=production` 时，若密钥为空或长度不足 32 位，API 将在启动阶段直接拒绝运行，避免带病启动后导致所有受保护接口返回 `503`。

生成安全随机密钥：

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

> 注：早期版本前端尚未发送 Bearer Token（`KF-002`），当前主流程的登录态携带说明请参见下文“接口说明”章节。

### 2. 前端

打开另一个终端执行：

```powershell
cd frontend
npm ci
Copy-Item .env.example .env.development.local
npm start
```

浏览器访问 `http://localhost:3000`。`.env.development.local` 仅在 `npm start` 时读取，不会将本地 API 地址泄露到测试或生产构建中。

在 Windows 上可直接运行 `START_PROJECT.bat` 一键启动前后端开发服务并应用本地 API 默认配置。

如果 `npm ci` 卡住，通常是默认镜像源网络较慢，可改用国内镜像重试：

```powershell
npm ci --registry=https://registry.npmmirror.com
```

### Docker 部署

```powershell
Copy-Item .env.example .env
docker compose up --build
```

访问 `http://127.0.0.1`。前端 Nginx 容器负责托管 React 单页应用，并将 `/api` 反向代理至后端服务。

### Visual Studio Code

仓库在 `.vscode/` 下提供了共享编辑器配置。使用 `File > Open Folder` 打开仓库根目录，接受推荐扩展提示，并在提示时选择 `.venv` 作为 Python 解释器。

可在“运行和调试（Run and Debug）”视图中直接使用以下配置：

| 调试配置 | 用途 |
|---|---|
| `Backend: FastAPI` | 加载 `backend/.env` 并运行 `python -m app.main`，支持在路由和服务层打断点 |
| `Backend: Pytest` | 调试后端测试套件 |
| `Backend: Current File` | 调试当前打开的 Python 文件 |
| `Frontend: Dev Server (npm)` | 在终端启动 `npm run start`（不自动附加浏览器） |
| `Frontend: Edge` / `Frontend: Chrome` | 启动前端开发服务并附加浏览器调试（使用前请先关闭已运行的浏览器窗口） |
| `Full Stack: Backend + Frontend` | 同时启动前后端进行联调 |

可通过 `Terminal > Run Task` 执行预置任务：

| 任务名称 | 用途 |
|---|---|
| `env: bootstrap` | 安装后端与前端依赖 |
| `backend: run (dev server)` | 启动带热重载的后端开发服务 |
| `backend: pytest` / `backend: ruff` / `backend: mypy` | 单项后端检查 |
| `frontend: start` / `frontend: lint` / `frontend: test` / `frontend: build` | 单项前端检查 |
| `check: backend` / `check: frontend` / `check: all` | 质量门禁任务，与 `scripts/check.ps1` 保持一致 |

调试后端时请在 `backend/.env` 中保持 `UVICORN_RELOAD=false`；开启 reload 后工作进程会运行在子进程中，调试器无法正确命中。

## 配置说明

后端使用 `pydantic-settings` 管理配置。本地开发读取 `backend/.env`，Docker Compose 读取仓库根目录的 `.env`。

| 环境变量 | 用途 | 默认值 |
|---|---|---|
| `ENVIRONMENT` | 运行环境名称 | `development` |
| `HOST` / `PORT` | FastAPI 监听地址与端口 | `127.0.0.1:8000` |
| `LOG_LEVEL` | 应用日志级别 | `INFO` |
| `UVICORN_LOOP` | 开发服务器事件循环，见下方 Windows 说明 | `auto` |
| `UVICORN_RELOAD` | 本地开发服务器自动重载开关 | `false` |
| `CORS_ORIGINS` | 允许跨域的浏览器来源（逗号分隔） | 本地 localhost 来源 |
| `DEEPSEEK_API_KEY` | DeepSeek API 密钥（用于回答生成） | 空 |
| `DEEPSEEK_BASE_URL` | DeepSeek 接口地址（末尾不带 `/v1`） | `https://api.deepseek.com` |
| `DEEPSEEK_CHAT_MODEL` | DeepSeek 对话模型名称 | `deepseek-chat` |
| `LLM_PROVIDER_ORDER` | 模型提供方优先级，逗号分隔（`deepseek,gemini,openai`） | `deepseek,gemini,openai` |
| `GOOGLE_API_KEY` | Gemini API 密钥 | 空 |
| `OPENAI_API_KEY` | OpenAI API 密钥（对话回退与向量嵌入） | 空 |
| `UPLOAD_DIR` | 上传文件存储目录 | `backend/uploads` |
| `CHROMA_DIR` | ChromaDB 持久化目录 | `backend/chroma_db` |
| `DATABASE_PATH` | SQLite 数据库文件路径 | `backend/data/knowflow.db` |
| `DATABASE_URL` | 可选 SQLAlchemy 连接串（设置后覆盖 `DATABASE_PATH`） | 空 |
| `MAX_UPLOAD_SIZE_MB` | 单个上传文件大小上限（MB） | `50` |
| `CHROMA_ANONYMIZED_TELEMETRY` | 是否向 PostHog 上报 ChromaDB 匿名遥测 | `false` |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | 文本分块大小与重叠长度 | `1000` / `200` |
| `RETRIEVAL_DISTANCE_THRESHOLD` | 向量相似度检索接受阈值 | `1.5` |
| `DEFAULT_SEARCH_RESULTS` | 通用检索返回条数上限 | `8` |
| `QUESTION_SEARCH_RESULTS` | 问答检索返回条数上限 | `12` |
| `BROAD_SEARCH_RESULTS` | 摘要与测验场景检索返回条数上限 | `15` |
| `SOURCE_SNIPPET_CHARS` | 每条引用片段保留的字符数 | `280` |
| `CHAT_HISTORY_LIMIT` | 问答上下文加载的持久化历史消息上限 | `20` |
| `JWT_SECRET_KEY` | JWT 签名密钥（至少 32 位；`ENVIRONMENT=production` 时必填） | `backend/.env.example` 为开发占位符，Docker 示例为空 |
| `JWT_EXPIRE_MINUTES` | 访问令牌有效期（分钟） | `60` |
| `AUTH_RATE_LIMIT_PER_MINUTE` | 单个客户端每分钟登录/注册请求上限 | `10` |
| `UPLOAD_RATE_LIMIT_PER_MINUTE` | 单个已认证用户每分钟上传请求上限 | `30` |
| `CORS_ALLOW_CREDENTIALS` | 是否允许跨域携带凭据 | `true` |

`REACT_APP_API_BASE_URL` 为可选项。当前端 SPA 与后端 API 通过 Nginx 同源部署时留空即可。

`UVICORN_LOOP` 支持 uvicorn 内置预设（`auto`、`asyncio`、`uvloop`、`none`）或 `<module>:<attribute>` 格式的自定义事件循环工厂。部分 Windows 主机在 uvicorn 默认的 Proactor 事件循环下无法接受连接并报 `Accept failed on a socket`（`WinError 10014`），遇到此问题可设置 `UVICORN_LOOP=asyncio:SelectorEventLoop`；在 Linux、macOS 与容器中保持 `auto` 即可。

请勿提交 `.env`、模型密钥、上传文件、Chroma 向量数据或本地模型缓存。

## 迁移 S2/S3 阶段数据库

S4 之前创建的数据库表不包含 `owner_id` 字段，由于当前所有查询均强制按归属用户过滤，API 会拒绝读取旧库。SQLite 不支持原地添加非空外键列，因此需要通过脚本重建表结构：

```powershell
.\.venv\Scripts\python.exe scripts\migrate_s2_s3_database.py --owner-email you@example.com          # 仅预览报告，不修改数据
.\.venv\Scripts\python.exe scripts\migrate_s2_s3_database.py --owner-email you@example.com --apply  # 备份并执行重建
```

迁移前目标账号必须已存在：先启动一次 API 创建 `users` 表，完成注册后停止 API，再执行迁移。`--apply` 会在修改前自动在原库同目录生成备份，将所有历史记录归属到该账号，并输出行数统计与 `PRAGMA foreign_key_check` 校验结果；重复执行为幂等空操作。

## 接口说明

| 方法 | 路径 | 当前行为 |
|---|---|---|
| `POST` | `/api/auth/register` | 注册新用户并返回 JWT |
| `POST` | `/api/auth/login` | 校验账号密码并返回 JWT |
| `GET` | `/api/health` | 健康检查，响应头附带请求 ID |
| `POST` | `/api/documents/upload` | 需 Bearer 认证；校验并保存文件，返回 `202` 与 `status: "processing"` 并在后台异步索引 |
| `GET` | `/api/documents` | 需 Bearer 认证；分页返回当前用户的文档列表（按最新排序） |
| `GET` | `/api/documents/{id}` | 需 Bearer 认证；返回当前用户文档的元数据与索引状态（`processing` / `ready` / `failed`） |
| `DELETE` | `/api/documents/{id}` | 需 Bearer 认证；级联删除当前用户的文档记录、向量分块与磁盘文件 |
| `POST` | `/api/documents/{id}/reindex` | 需 Bearer 认证；将重建索引任务入队（返回 `202`；若正在索引则返回 `409`） |
| `GET` | `/api/documents/list` | 已弃用的兼容别名；需 Bearer 认证 |
| `POST` | `/api/chat/` | 需 Bearer 认证；检索上下文并生成批量回答 |
| `POST` | `/api/chat/stream` | 需 Bearer 认证；通过 SSE 流式返回回答（事件类型：`start`、`sources`、`token`、`error`、`close`） |
| `GET` | `/api/chat/` | 需 Bearer 认证；分页列出当前用户的会话列表（`limit`、`offset`）及消息数 |
| `GET` | `/api/chat/{id}` | 需 Bearer 认证；获取当前用户的持久化会话详情 |
| `PATCH` | `/api/chat/{id}` | 需 Bearer 认证；重命名当前用户的会话（1–60 个字符，自动折叠空白） |
| `DELETE` | `/api/chat/{id}` | 需 Bearer 认证；删除当前用户的会话及其消息 |
| `GET` | `/api/chat/conversation/{id}` | 已弃用的兼容别名；需 Bearer 认证 |

流式问答遵循 [ADR-003](docs/adr/ADR-003-streaming-answer-protocol.md) 定义的协议。由于浏览器原生 `EventSource` 无法发送 `Authorization` 请求头与 JSON 请求体，`frontend/src/chatStream.js` 改用 `fetch` 发起 POST 并从 `ReadableStream` 逐帧解析；前端在 token 到达时实时渲染，并支持随时中止生成。部署在 Nginx 之后时，`/api/chat/stream` 需要配置 `proxy_buffering off`（`frontend/nginx.conf` 中已配置）。

React 前端通过两个 `/api/auth` 接口完成登录，将 Bearer Token 存入 `localStorage`（键名 `knowflow.access_token`），并通过 `frontend/src/auth.js` 自动附加到所有 API 请求中。若受保护请求返回 `401`，前端会自动清空会话并返回登录页。该存储方案的权衡与复审触发条件记录在 [docs/important_decisions.md](docs/important_decisions.md)（`AUTH-002`）。

助手回答在渲染到页面前先经 `marked` 解析并由 DOMPurify 进行安全净化（`frontend/src/Markdown.js`），避免文档内容中的恶意片段注入 DOM；远程图片、脚本、事件处理器与内联样式均会被移除。

支持的上传文件格式为 `.pdf`、`.docx` 和 `.pptx`。旧版 `.doc` / `.ppt` 文件将返回 `415`，需先转换格式后再上传。

由于索引采用异步执行，文件解析失败不会改变上传接口的状态码：文档记录最终会标记为 `failed` 并记录可读的 `error_message`，侧栏会直接展示失败原因。当存在处于 `processing` 状态的文档时，前端会每 1.5 秒轮询一次 `GET /api/documents`（上限约 3 分钟），并在所选文档就绪前禁用输入框。

## 质量检查

安装好依赖后，可运行仓库统一质量门禁脚本：

```powershell
.\scripts\check.cmd      # 若 PowerShell 默认策略禁止运行 .ps1，请使用此入口
.\scripts\check.ps1
```

Linux / macOS：

```bash
bash scripts/check.sh
```

`check.cmd` 仅是在当前进程范围内以 `-ExecutionPolicy Bypass` 包装调用 `check.ps1`，以适配 Windows 默认执行策略。两端脚本支持相同选项：`-RunE2E`（或 `RUN_E2E=1`）附加浏览器冒烟测试，`-SkipFrontend`（或 `SKIP_FRONTEND=1`）仅运行后端检查。

质量门禁依次执行 Ruff、mypy、pytest（含 85% 覆盖率下限）、ESLint、React 单元测试以及前端生产构建。各单项命令亦可参考 `backend/requirements-dev.txt` 与 `frontend/package.json` 单独执行。

GitHub Actions 在每次 push 和 pull request 时运行相同门禁：`.github/workflows/ci.yml` 包含后端任务（Python 3.11 对应 Docker 镜像环境，Python 3.13 对应本地开发虚拟环境）、前端任务，以及安装 Playwright Chromium 的 E2E 任务。

如果 pytest 在初始化阶段对 `%TEMP%\pytest-of-LEE` 报 `PermissionError: [WinError 5]`，说明该系统临时目录权限异常（并非测试用例问题），可将运行临时目录指向新路径：

```powershell
$env:PYTEST_BASETEMP = "E:/YourPath/.pytest_tmp/run-$(Get-Date -Format HHmmss)"
.\scripts\check.cmd -RunE2E
```

路径请使用正斜杠，且不要复用同一个 `basetemp` 目录（pytest 每次启动都会尝试清空该目录，若目录无法删除会导致后续运行持续报错）。未设置 `PYTEST_BASETEMP` 时脚本保持 pytest 默认行为。

最近一次记录的门禁结果（2026-11-25）：Ruff 无告警，mypy 检查 34 个源码文件通过，pytest 168 项通过且覆盖率 90.0%，ESLint 0 警告，Jest 11 个测试套件 / 75 项测试通过，前端生产构建成功，Playwright 5 例浏览器冒烟测试通过（Microsoft Edge）。

浏览器冒烟测试（可选，需本地安装浏览器）：

```powershell
cd frontend
npm run test:e2e          # 无需下载浏览器：优先复用本机已安装的 Edge 或 Chrome
```

`playwright.config.js` 会优先选用本机已安装的 Microsoft Edge，其次是 Google Chrome，仅在均不可用时才回退至 Playwright 内置 Chromium（需要执行 `npx playwright install chromium` 下载约 130 MB）。可通过 `E2E_CHANNEL=msedge|chrome` 指定浏览器，或设置 `E2E_CHANNEL=bundled` 强制使用内置浏览器（无系统浏览器的 CI 环境默认走此路径）。

该测试在真实浏览器中驱动前端构建产物，并通过 `page.route` 模拟 `/api/**` 响应，因此无需启动后端或配置 API Key。在 `scripts/check.ps1` 中加上 `-RunE2E` 可将其纳入统一门禁；测试脚本见 `frontend/tests/e2e/chat-pipeline.spec.js`。

端到端真实模型问答冒烟测试（可选，需配置模型 API Key）：

```powershell
.\.venv\Scripts\python.exe scripts\smoke_deepseek.py
```

脚本会在临时工作区启动真实的 uvicorn 服务，上传一份两页 PDF，并通过真实 HTTP 依次验证异步索引、批量问答、SSE 流式问答与多轮追问。未配置任何模型 Key 时自动跳过；所有数据库、上传文件和 Chroma 数据均隔离在 `.pytest_tmp` 下，不会触碰本地开发库。

## 示例文档

生成可复现的上传与检索测试样本：

```powershell
.\.venv\Scripts\python.exe scripts\make_sample_docs.py
```

脚本会在 `backend/samples/` 下生成一份两页 PDF 和一份 DOCX（该目录已加入 `.gitignore`，避免二进制测试文件进入仓库）。可通过前端界面或以下命令上传：

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/documents/upload -F "file=@backend/samples/knowflow-policy.pdf"
```

## 已知限制

- 异步索引运行在进程内小型线程池中（`INDEX_WORKERS`，默认 2）。进程重启会丢失排队中的任务，下次启动时会自动将其标为 `failed` 以便手动重建索引；多 Worker 部署时每个进程各自维护线程池，暂无全局并发上限（参见 ADR-005 §5）。
- 限流器为进程内内存实现：多 Worker 或反向代理部署下，计数会变为按单 Worker 或按代理 IP 统计（详见 `KF-010`）。
- 向量库距离度量与 Embedding 模型版本尚未纳入统一治理（`KF-007`）；当前所有分块均已携带 `owner_id`，且所有检索路径均强制按其过滤。
- 因当前环境未安装 Docker，Docker Compose 与 Nginx `/api` 代理链路仍待验证。
- 未安装 `sentence-transformers` 时，向量嵌入会降级为零向量填充，检索流程可正常走通，但返回的分块按插入顺序而非语义相似度排序。在仅配置 DeepSeek Key 的部署中需特别留意，因为 DeepSeek 仅提供回答生成而不提供 Embeddings 接口。
- `google.generativeai` 已进入弃用周期，导入时会输出 `FutureWarning`；迁移至 `google.genai` 已列入 `TODO.md`。
- 暂未引入 Python 依赖锁文件，`requirements.txt` 与 `requirements-dev.txt` 目前使用带上下界约束的版本范围。
- Playwright 目前在模拟 API 的环境下验证前端链路；DeepSeek 真实链路通过独立的 HTTP 冒烟脚本覆盖，尚未接入 CI（`KF-021`）。
- 提示词注入防护目前采用提示词层隔离加前端渲染净化，尚非硬隔离边界（`KF-020`）。

## 相关文档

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

## 开源协议

MIT，详见 [LICENSE](LICENSE)。
