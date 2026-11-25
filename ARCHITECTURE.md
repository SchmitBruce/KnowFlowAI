# KnowFlow AI 技术架构

> 文档状态: 执行中 | 最后更新: 2026-11-25 | 说明: 本文档区分“当前实现”“已验证结果”和“目标架构”

当前已提交实现包含 P0 基础治理与 S1–S5：页级解析分块、文档注册表、会话持久化、JWT 认证与所有权隔离、后台索引（ADR-005）。S4 于 2026-11-24 通过门禁入库，Chroma chunk 已带 `owner_id`（KF-001 Resolved）。本文是治理层概览，逐文件的实际拓扑、请求与错误边界以 [docs/architecture.md](docs/architecture.md) 为准，验证数据见 [docs/current_progress.md](docs/current_progress.md)，风险清单见 [docs/known_issues.md](docs/known_issues.md)。

## 1. 架构目标

目标架构需要满足以下约束：

- 文档处理可异步执行，不阻塞 API 主线程。
- 检索结果可追溯到文档、页码和文本片段。
- 会话与文档元数据可持久化，服务重启后仍可恢复。
- 前端与后端独立部署，所有地址和密钥通过环境配置注入。
- RAG 效果可评估，模型和向量库可替换。
- 核心链路具备测试、日志、指标和故障降级能力。

## 2. 当前实现架构

```mermaid
flowchart LR
    U[Browser] --> R[React SPA]
    R -->|Axios| A[FastAPI]
    A --> AUTH[Auth Router / Current User]
    AUTH --> DB[(SQLite)]
    A --> C[Chat Router]
    A --> D[Document Router]
    C --> CS[Conversation Service]
    CS --> DB[(SQLite / PostgreSQL)]
    C --> G[RAG Service]
    D --> DS[Document Service]
    DS --> DB[(SQLite / PostgreSQL)]
    DS --> Q[Index Queue / ThreadPool]
    Q --> P[Document Processor]
    P --> E[Embedding Provider]
    P --> V[(ChromaDB)]
    G --> V
    G --> L[DeepSeek / Gemini / OpenAI]
    P --> F[Local Uploads]
    A --> CFG[Pydantic Settings]
    A --> LOG[Request Context / Logs]
```

### 2.1 组件职责

| 组件 | 当前职责 |
|---|---|
| React SPA | 上传文档、发送消息、展示对话；当前会话由 URL 持有（`/chat/{id}?doc=`） |
| FastAPI | 暴露上传、聊天、会话与健康检查 API |
| Auth Router / Current User | 注册、登录、JWT 校验和请求用户注入 |
| Document Service | 文档注册表状态机、分页查询、删除级联与重建编排；索引中禁止删除 |
| Index Queue | 进程内 `ThreadPoolExecutor`，按 `INDEX_WORKERS` 调度，文档行即任务记录（ADR-005） |
| Document Processor | 按页解析、分块、向量生成、Chroma 写入与删除 |
| RAG Service | 查询预处理、检索、上下文拼装、LLM 调用与回答返回 |
| Conversation Service | 会话标题、消息顺序、最近历史与事务提交 |
| SQLite / PostgreSQL | 持久化文档元数据；开发期默认 `backend/data/knowflow.db` |
| ChromaDB | 持久化文本块向量及文档元数据 |
| DeepSeek / Gemini / OpenAI | 回答生成，按 `LLM_PROVIDER_ORDER` 依次尝试；DeepSeek 走 OpenAI 协议、无 embedding 端点；Sentence Transformers 提供本地 embedding 回退 |
| Pydantic Settings | 统一主机、端口、CORS、模型、存储、分块和检索参数 |
| Request Context | 生成或透传 `X-Request-ID`，记录请求耗时和异常 |

### 2.2 基线主要结构问题

- ~~当前工作区已有 JWT、上传四道校验和单进程限流，但尚未通过门禁、配置示例、迁移和前端认证未收口。~~ 已由 S4（2026-11-24）修复。
- ~~上传与索引仍同步执行，P1-05 完成前大文档会占用请求线程。~~ 已由 S5（2026-11-25，ADR-005）修复。
- Chroma 距离度量和 embedding 模型版本尚未治理，属于 P1-07。
- ~~Chroma chunk 没有 `owner_id`，不带 `document_id` 的聊天可能跨用户检索，见 KF-001。~~ 已由 S4（2026-11-23）修复，现状见 `docs/architecture.md` 3.6。

S2（2026-11-22）已新增文档注册表与生命周期接口，具体实现见 2.7。

已由 S1（2026-11-22）修复：

- 后缀与解析器解耦，`ParserRegistry` 按后缀路由，`.doc` 明确返回 415 而不是落入 DOCX 解析。
- 分块按页进行，chunk 不跨页，`page_number` 只来自解析结果，不再用片段匹配猜测。
- PDF 只保留 PyMuPDF 一个后端，`import fitz` 废弃告警消除，未安装的 PyPDF2 分支删除。

仍待修复：

- DOCX 的表格文本尚未提取，段落以外的内容会丢失（KF-009）。
- DOCX 没有分页信息，其 chunk metadata 不含 `page_number`，前端引用需显示为未知页码。
- Chroma 距离度量和 embedding 模型版本尚未治理，属于 P1-07（KF-007）。
- 零向量回退仍会静默降低检索质量，和 ADR-001 的要求不一致（KF-007）。

已由 S4（2026-11-24）与 S5（2026-11-25）修复：

- S4 收口：JWT 配置示例、旧库迁移（KF-004）、前端认证、向量用户隔离（KF-001）与完整回归。
- 上传与索引改为后台线程池执行，上传/重建立即返回 202（ADR-005，KF-006）。

### 2.3 P0 工程治理实现状态（2026-11-19）

| 能力 | 实现状态 | 验证状态 |
|---|---|---|
| 环境配置 | 已由 pydantic-settings 读取 `backend/.env` 或容器环境变量 | 配置单测通过；`python -m app.main` 实测应用 host、port、loop 配置 |
| 日志与 request-id | 已替换核心链路 `print`，错误详情不回传客户端 | 实测响应带 `X-Request-ID`，访问日志含方法、路径、状态码与耗时 |
| 向量库初始化 | 已改为懒初始化，导入应用不创建 Chroma | 健康检查在缺少 ChromaDB 时仍返回 200 |
| 上传边界 | 已使用配置目录、UUID 存储名和大小限制 | 实测 `.txt` 上传返回 400 与可读提示；路由单测通过 |
| 错误边界 | 聊天异常只返回通用文案 | 实测 500 响应体为 `Unable to process the chat request.`，堆栈仅写日志 |
| 前端 API 地址 | 已改用 `REACT_APP_API_BASE_URL` 和同源相对路径 | 5 个配置单测通过，生产构建成功 |
| Nginx / Compose | 已加入 `/api` 代理、根 `.env` 和健康检查依赖 | 仅静态检查，本机未安装 Docker |
| 质量门禁命令 | 已添加 `scripts/check.ps1` 和 `scripts/check.sh` | 后端 Ruff、mypy、pytest 23 例与前端 ESLint、Jest、build 均实测通过 |
| 本地开发体验 | 新增 `.vscode/` 共享配置：解释器、pytest 发现、任务与调试入口 | 任务与启动配置已按实际命令校验；调试会话未在 CI 中验证 |
| 向量库遥测 | ChromaDB 默认向 PostHog 上报使用事件，已改为配置项且默认关闭 | 实测关闭后不再出现遥测 ERROR 日志 |
| 文档主链路 | 上传 → 解析 → 分块 → 入库 → 检索 → 回答 | 无 Key 离线场景实测通过；有 Key 场景缺密钥未验证 |

### 2.4 Windows 事件循环约束

uvicorn 在 Windows 上默认使用 `ProactorEventLoop`。部分 Windows 主机的 Winsock 过滤驱动会让 IOCP `AcceptEx` 失败，表现为服务已监听但所有请求挂起，服务端日志出现 `Accept failed on a socket` 与 `WinError 10014`。

本项目把事件循环工厂做成配置项 `UVICORN_LOOP`：默认 `auto` 保持 uvicorn 平台默认值；受影响主机设为 `asyncio:SelectorEventLoop`。该值由 `python -m app.main` 传给 uvicorn，Linux、macOS 与容器部署不受影响。

### 2.5 主链路验证记录（2026-11-19）

使用 `scripts/make_sample_docs.py` 生成两页 PDF 与一份 DOCX，清空 `backend/chroma_db` 与 `backend/uploads` 后从干净状态实测：

| 环节 | 实测结果 |
|---|---|
| `GET /api/health` | 200，响应带 `X-Request-ID` |
| PDF 上传 | 200，返回 `document_id`，约 800ms（含建库） |
| DOCX 上传 | 200，返回 `document_id`，约 110ms |
| `.txt` 上传 | 400，提示 `Unsupported file type. Allowed: .doc, .docx, .pdf` |
| 离线问答 | 200，返回 `Offline Mode - Search Results:` 加实际检索片段 |
| `document_id` 限定 | 只返回对应文档的片段 |
| 向量库元数据 | chunk 带 `document_id`、`filename`、`chunk_index`、`page_number`、`upload_date` |
| 异常边界 | 缺 ChromaDB 时聊天返回 500 且响应体为通用文案，完整堆栈仅写服务端日志 |

两个已确认的限制：

1. 未安装 `sentence-transformers` 时 embedding 回退为零向量，检索能跑通但没有语义排序，返回顺序实际是入库顺序。
2. 跨页 PDF 如果文本不足一个 chunk，两页会合并为单条，`_page_number_for_chunk` 只返回首个片段所在页，因此 `page_number` 仍是启发式值，对应 P1-02（已于 2026-11-22 修复，页码只来自解析结果）。

### 2.6 解析与分块重构（S1，2026-11-22）

| 能力 | 实现 | 验证 |
|---|---|---|
| 解析器注册表 | `app/parsers/`：`Parser` 协议、`PdfParser`、`DocxParser`、`ParserRegistry`，后缀大小写不敏感 | 解析器单测 9 例通过 |
| 错误映射 | `.doc` 返回 415；未知后缀 400；损坏文件 422；无可提取文本 400 | 路由测试覆盖，并断言失败文件被删除。**2026-11-25 起（ADR-005）破坏性解析失败改为 202 + 文档 `failed`** |
| 页级分块 | `app/chunking/page_chunker.py`：先按页切，再页内递归切，chunk 不跨页 | 两页短文本回归测试证明不再合并 |
| chunk metadata | `document_id`、`filename`、`chunk_index`（文档内全局递增）、`upload_date`；有真实页码时写 `page_number` | 处理器测试核对页码与下标 |
| 文本清洗 | PDF 去掉页脚短页码行与每页尾部换行 | 解析器与处理器测试 |
| 依赖收敛 | 移除未安装的 PyPDF2 分支，`pymupdf` 为唯一 PDF 后端 | ruff、mypy、pytest 全绿 |

### 2.7 文档注册表（S2，2026-11-22）

| 能力 | 实现 | 验证 |
|---|---|---|
| 关系数据库 | SQLAlchemy 2.0；默认 SQLite `backend/data/knowflow.db`，`DATABASE_URL` 可覆盖 | 服务与路由测试使用临时 SQLite，不污染开发库 |
| 文档状态机 | `processing`、`ready`、`failed`；失败写可读 `error_message`，意外异常写通用文案 | 解析失败与意外异常各有服务测试 |
| 生命周期接口 | `GET /api/documents`（分页）、`GET/DELETE /api/documents/{id}`、`POST /api/documents/{id}/reindex` | 正常、404、文件缺失、删除与重建索引路径均有测试 |
| 兼容接口 | `GET /api/documents/list` 保留并标记 deprecated | 兼容别名测试通过 |
| 删除编排 | 先删 Chroma chunks，再删磁盘文件，最后删数据库记录 | 假处理器断言调用与最终状态 |
| 运行数据隔离 | `backend/data/` 同时加入 Git 与 Docker 忽略规则，容器使用持久卷 | Docker 运行仍未验证 |

上传仍在请求内同步完成索引，异步任务切片的入口条件不变（P1-05）。

### 2.8 会话与消息持久化（S3，2026-11-22）

| 能力 | 实现 | 验证 |
|---|---|---|
| 会话模型 | `conversations` 关联可空 `document_id`，首条用户消息生成最长 60 字符标题 | 标题规范化与截断测试通过 |
| 消息模型 | `chat_messages` 保存角色、正文、`sources_json` 与 UTC 时间 | 服务重启后恢复完整顺序 |
| 历史读取 | `GET /api/chat/{id}`；旧 `/conversation/{id}` 保留并标记 deprecated | 正常与 404 均有测试 |
| 上下文窗口 | `CHAT_HISTORY_LIMIT` 控制加载消息数，默认 20 | 最近历史截取测试通过 |
| 一致性 | RAG 失败时回滚新会话；会话一旦绑定文档不可切换到另一文档 | 失败回滚与 409 测试通过 |
| 级联删除 | 删除文档时通过 SQLite 外键与 ORM 关系清理会话和消息 | SQLite `PRAGMA foreign_keys=ON` 下测试通过 |

### 2.9 S4 认证与上传安全（2026-11-24 已验收）

下表的"实现"列是 2026-11-23 的记录，"验收状态"列已按 2026-11-24 的实际结果更新。

| 能力 | 实现 | 验收状态 |
|---|---|---|
| 用户与认证 | `users` 表、注册/登录、scrypt 密码哈希、HS256 JWT、Bearer 依赖 | 通过；JWT 配置示例与前端认证已接通 |
| 关系数据所有权 | 文档与会话按 `owner_id` 过滤，越权 404 | 通过；旧库由 `scripts/migrate_s2_s3_database.py` 迁移（KF-004） |
| 上传安全 | 扩展名、MIME、magic bytes、大小、UUID 文件名和失败清理 | 通过；`UPLOAD_FORMATS` 单一配置表 |
| 限流 | 登录/注册按 IP、上传按用户，内存滑动窗口 | 通过；不跨 worker、无可信代理策略（KF-010） |
| 向量所有权 | Chroma chunk 写入 `owner_id`，读取统一经 `chunk_scope` | 通过（KF-001 Resolved） |
| 后台索引 | 校验并落盘后入队，立即返回 202；解析失败落到文档 `failed` | 通过（ADR-005，重启残留由 lifespan 回收） |

2026-11-23 的当时记录：Ruff 2 个导入顺序错误，pytest 72 passed / 2 failed，mypy 通过，因此当日未标记 Done。该问题已随 S4 收口修复，当前门禁 168 backend passed、覆盖率 89.98%。详细实测见 `docs/current_progress.md`。

## 3. 目标架构

```mermaid
flowchart TB
    U[Browser] --> N[Nginx / TLS]
    N --> FE[React SPA]
    N -->|/api| API[FastAPI]
    API --> AUTH[Auth & Rate Limit]
    AUTH --> DOC[Document Service]
    AUTH --> CHAT[Chat Service]
    DOC --> Q[Task Queue]
    Q --> WORK[Indexing Worker]
    WORK --> PARSE[Parser Registry]
    WORK --> EMB[Embedding Provider]
    WORK --> VDB[(Vector DB)]
    DOC --> DB[(PostgreSQL / SQLite)]
    CHAT --> DB
    CHAT --> RETRIEVE[Hybrid Retrieval + Rerank]
    RETRIEVE --> VDB
    CHAT --> LLM[LLM Provider Abstraction]
    DOC --> OBJ[(Local / S3 Object Storage)]
    API --> OBS[Logs / Metrics / Tracing]
```

### 3.1 分层设计

| 层 | 职责 | 建议组件 |
|---|---|---|
| 接入层 | TLS、静态资源、API 代理 | Nginx / Caddy |
| API 层 | 认证、限流、请求校验 | FastAPI、JWT、slowapi |
| 应用层 | 文档、会话、问答编排 | Services / Use Cases |
| 领域层 | 分块、检索、重排、引用、评估 | 独立接口与可替换实现 |
| 任务层 | 解析、向量化、重建索引 | BackgroundTasks，后续 ARQ/Celery |
| 存储层 | 关系数据、向量数据、对象数据 | SQLite/Postgres、Chroma/Qdrant、本地/S3 |
| 外部服务 | 模型推理与 embedding | DeepSeek、Gemini、OpenAI、本地模型 |
| 可观测层 | 日志、指标、追踪 | structlog、Prometheus、OpenTelemetry |

### 3.2 双模板融合方案（2026-11-21）

目标架构不是重写，而是把两个参考模板已验证的强项合并到一条实现主线：基线模板提供前端形态与向量检索栈，`pdf-chat-main` 提供持久化、页级引用与流式协议。两个模板均只读分析，源码不进入本仓库。

| 能力维度 | 基线 `ai-document-chatbot-main` | 参考 `pdf-chat-main` | 融合后本项目做法 | 任务 |
|---|---|---|---|---|
| 前端形态 | React SPA + Axios，可组件化扩展 | Jinja2 SSR + 原生 JS，无构建链 | 保留 React SPA，借鉴其引用渲染与流式交互 | P3-01 至 P3-06 |
| 向量检索 | 嵌入式 ChromaDB，metadata 原生过滤 | FAISS 单索引加召回后过滤 | 保留 Chroma，显式 cosine，业务层只依赖 `VectorStore` 与 `Retriever` 协议（ADR-001） | P1-07、P2-02 |
| 分块策略 | 全文递归分块，页码靠片段猜测 | 按页分块，`page` 精确 | 采用按页分块，页码只来自解析结果，跨页写 `page_span` | P1-02 |
| 关系数据 | 无，文档列表为占位接口 | SQLAlchemy 2.0 + SQLite 三表模型 | 采用三表模型并扩展 `jobs` 与 `users`；时间戳统一 `datetime.now(UTC)` | P1-03、P1-04 |
| 文档生命周期 | 上传后不可管理 | 三态 status、`error_message`、级联删除 | 采纳，并把解析与索引移出请求线程 | P1-03、P1-05 |
| 引用协议 | `sources` 为字符串数组 | `SourceChunk` 结构化对象 | 采纳结构化对象，`[n]` 与数组下标对齐 | P2-04 |
| 流式回答 | 无，一次性返回 | SSE `start`、`sources`、`token`、`error`、`close` | 采纳事件语义，用 Starlette `StreamingResponse` 自研，不引入 LangChain | P2-06 |
| 上传安全 | 扩展名、大小与 UUID 存储名 | 追加 magic bytes 校验 | 四道校验：扩展名、MIME、magic bytes、大小 | P1-06 |
| 文档摘要 | 无 | 结构化 json_schema 摘要 | 采纳结构化摘要写入 `documents.summary`，provider 走抽象层 | P1-03、P2-04 |
| 依赖治理 | 版本区间约束 | 全量精确锁定 | 保留区间约束，并补生成锁文件 | P0-07 |
| 项目文档 | 六份治理文档加 ADR | `INSTRUCTION.md` 与 `PROJECT_REVIEW.md` | 治理文档保留，追加零基础上手文档与分级自评报告 | P4-05 |

融合边界，明确不合并的部分：

- 不引入 LangChain、FAISS 与 LCEL 链式编排，理由见 [ADR-001](docs/adr/ADR-001-vector-store-and-retrieval-stack.md)。
- 不采纳模板在请求线程内同步索引、`vs.docstore._dict` 私有属性判空、`allow_dangerous_deserialization` 加载 pickle。
- 不采纳模板自评中已记录的安全缺陷：CORS `*` 叠加 credentials、无认证、未使用的 `SECRET_KEY`、`datetime.utcnow()`。
- SSR 模板与其静态资源目录不合并进本仓库，React SPA 是唯一前端。

融合后的后端模块边界（现有 `services/document_processor.py` 与 `services/rag_service.py` 将在 Phase 1 按此拆分）：

```text
backend/app/
  core/        config, logging, middleware, security     # 基线已有，P1-06 扩展 security
  db/          engine, session, models, migrations       # 源自 pdf-chat-main 数据模型
  parsers/     base, pdf, docx, registry                 # 源自 pdf-chat-main 按页解析
  chunking/    page_chunker                              # 源自 pdf-chat-main 分块策略
  retrieval/   base, chroma_store, hybrid                # ADR-001 协议层与 Chroma 实现
  services/    document_service, chat_service, index_queue, summary_service
  routers/     documents, chat, auth, health
  streaming/   events, sse                               # 源自 pdf-chat-main 事件协议
```

## 4. 核心数据模型

目标关系模型：

```text
users(id, email, password_hash, role, created_at)
documents(id, owner_id, filename, storage_key, size, page_count,
          chunk_count, status, created_at, updated_at)
conversations(id, owner_id, document_id, title, created_at, updated_at)
chat_messages(id, conversation_id, role, content, sources_json, created_at)
```

ADR-005 决定不引入 `jobs` 表：文档行本身即任务记录，索引进度复用 `documents.status` 与 `error_message`。

向量数据库中的每个 chunk 至少包含：

```json
{
  "document_id": "uuid",
  "owner_id": "uuid",
  "chunk_index": 12,
  "page_start": 4,
  "page_end": 5,
  "embedding_model": "text-embedding-3-small",
  "content_hash": "sha256"
}
```

## 5. 核心数据流

### 5.1 文档上传与索引

1. 前端请求上传，服务端校验认证、大小、MIME 和扩展名。
2. 文件以 UUID 命名保存，元数据写入 `documents`，状态置为 `processing`。
3. 文档行即任务记录，由进程内索引队列投递后立即返回 202（ADR-005）；不建 `jobs` 表。
4. Worker 选择解析器，抽取页级文本并记录页跨度。
5. 分块、去重、生成 embedding，写入向量库。
6. 更新文档状态为 `ready` 或 `failed`；失败原因写入 `error_message`，前端轮询 `GET /api/documents/{id}` 获取进度。

### 5.2 问答与引用

1. 前端提交问题、conversation ID 和查询范围。
2. Chat Service 校验文档权限并加载最近对话。
3. Query Understanding 判断页码、摘要、测验或事实问题。
4. 混合检索召回候选，reranker 重排并组装 token 预算内的上下文。
5. LLM 根据结构化上下文生成带 `[n]` 标记的回答。
6. 服务端返回文本与 `sources`，前端渲染可点击引用。

## 6. 接口边界

目标接口将逐步演进为：

| 方法 | 路径 | 用途 |
|---|---|---|
| POST | `/api/auth/register` | 用户注册 |
| POST | `/api/auth/login` | 获取 JWT |
| POST | `/api/documents` | 上传文档并创建索引任务 |
| GET | `/api/documents` | 文档列表 |
| GET | `/api/documents/{id}` | 文档详情与状态 |
| POST | `/api/documents/{id}/reindex` | 重建索引 |
| DELETE | `/api/documents/{id}` | 删除文档及索引 |
| POST | `/api/chat` | 发起问答 |
| GET | `/api/chat/{conversation_id}` | 获取会话历史 |
| GET | `/api/jobs/{id}` | 查询后台任务状态 |
| GET | `/api/health` | 健康检查 |
| GET | `/metrics` | Prometheus 指标 |

接口变更必须同步更新本文档和 `CHANGELOG.md`。

两点与目标设计的偏离（已由 ADR-005 决定）：上传的实际路径是 `POST /api/documents/upload`；不引入 `GET /api/jobs/{id}`，索引进度复用 `GET /api/documents/{id}`。当前完整接口清单见 [docs/architecture.md](docs/architecture.md) 3.2。

## 7. 部署架构

### 开发环境

- React development server。
- FastAPI 单进程热重载。
- SQLite、嵌入式 ChromaDB、本地文件存储。
- 本地进程执行后台任务，便于调试。

### 生产环境

- Nginx 提供静态资源并代理 `/api`。
- FastAPI 以无状态方式运行，可水平扩展。
- PostgreSQL 保存业务数据，外部向量库保存索引。
- 对象存储保存原始文件，任务队列执行解析和索引。
- 日志、指标、追踪接入集中式平台。

## 8. 关键架构决策与约束

- 开发阶段允许 SQLite 和嵌入式 ChromaDB，但业务层不得依赖其专有实现细节。
- LLM 与 embedding 必须通过提供方接口调用，禁止在业务代码中直接绑定模型名称。
- 更换 embedding 模型必须记录版本并提供全量重建索引方案。
- 页码引用必须以页级解析结果为准，不使用文本片段猜测。
- 所有外部输入都必须经过认证、权限校验、大小限制和安全文件名处理。
- 新增基础设施组件前先写 ADR，说明问题、替代方案、取舍和回退方案。

## 9. ADR 索引

| ADR | 主题 | 状态 | 关联任务 |
|---|---|---|---|
| [ADR-001](docs/adr/ADR-001-vector-store-and-retrieval-stack.md) | 向量库与检索栈选型：Chroma + cosine，不引入 FAISS/LangChain | Accepted 2026-11-21 | P1-07、P2-02 |
| ADR-002 | 混合检索与重排策略 | 待写 | P2-02、P2-03 |
| [ADR-003](docs/adr/ADR-003-streaming-answer-protocol.md) | 流式回答协议 | Accepted 2026-11-24 | P2-06 |
| [ADR-004](docs/adr/ADR-004-document-conversation-data-model.md) | 文档、会话与用户数据模型 | Accepted 2026-11-22 | P1-03、P1-04 |
| [ADR-005](docs/adr/ADR-005-background-indexing.md) | 后台索引：文档行即任务记录、202 + 状态轮询 | Accepted 2026-11-25 | P1-05 |
| ADR-006 | 对象存储与文档安全 | 待写 | P1-06、P4-01 |

新增决策往后追加编号，不复用已废弃编号；完整交付计划见 `DEVELOPMENT_PLAN.md` 1.4。
当前工作区的临时取舍和未决问题见 [docs/important_decisions.md](docs/important_decisions.md)，不能用它替代正式 ADR。

## 10. 维护规则

- 组件边界、数据模型、接口、部署拓扑发生变化时更新本文档。
- “当前实现架构”描述代码现状，验证状态必须单独标注；规划内容放在“目标架构”。
- 每次结构调整需同步更新 `DEVELOPMENT_PLAN.md` 和 `CHANGELOG.md`。
