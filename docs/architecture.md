# KnowFlow AI 当前架构

> 快照: 2026-11-25（Asia/Shanghai）
> 代码基线: S1–S5、ADR-005 与 DeepSeek provider 均已提交并通过门禁（168 backend passed / 覆盖率 89.98% / 11 suites 75 tests / 5 E2E）
> 本文描述实际实现；规划能力单独标注，不能作为已完成能力引用

## 1. 状态标记

| 标记 | 含义 |
|---|---|
| 已提交 | 已进入 Git 历史，并通过质量门禁 |
| 当前工作区 | 文件已存在或已修改，但没有提交，未完成质量验收 |
| 计划中 | 只有任务/ADR/目标设计，没有可验收实现 |
| 未验证 | 配置或代码存在，但没有在当前环境执行成功 |

当前架构最关键的边界事实：

- 关系数据库中的文档和会话按 `owner_id` 查询；旧库需要走 `scripts/migrate_s2_s3_database.py` 迁移成非空外键（KF-004）。
- ChromaDB 中的 chunk 已写入 `owner_id`，所有读取经 `chunk_scope(owner_id, document_id)`，含无 `document_id` 的全库检索（KF-001）。
- 聊天请求允许不传 `document_id`；此时仍以 `owner_id` 约束集合，且初始召回为空后的兜底查询继续带该过滤条件。
- 前端持有 JWT 并注入 `Authorization`，流式请求自行设置请求头（`EventSource` 无法带 Token，见 ADR-003）。
- 上传与重建索引只做校验、落盘与入队，解析、embedding 和 Chroma 写在进程内线程池（ADR-005）；聊天单条与批量端点都在线程池里跑（KF-006）。
- 前端打开的会话写在 URL（`/chat/{id}?doc={document_id}`），刷新与深链由 `GET /api/chat/{id}` 恢复。

## 2. 当前运行时拓扑

```mermaid
flowchart LR
    B[Browser / React SPA] -->|HTTP + Bearer Token| N[Nginx 或 React Dev Server]
    N -->|/api| A[FastAPI]
    A --> M[RequestContextMiddleware]
    A --> R1[Auth Router]
    A --> R2[Document Router]
    A --> R3[Chat Router]
    A --> D1[get_current_user]
    D1 --> SEC[JWT + scrypt]
    D1 --> DB[(SQLite / SQLAlchemy)]
    R2 --> DS[DocumentService]
    R3 --> CS[ConversationService]
    R3 --> RAG[RAGService]
    DS --> DB
    CS --> DB
    DS --> DP[DocumentProcessor]
    DP --> P[ParserRegistry]
    P --> PDF[PdfParser / PyMuPDF]
    P --> DOCX[DocxParser / python-docx]
    DP --> E[Embedding Providers]
    DP --> V[(ChromaDB)]
    RAG --> DP
    RAG --> V
    RAG --> LLM[DeepSeek / Gemini / OpenAI / Offline]
    A --> CFG[pydantic-settings]
```

外部信任边界：

```text
不可信输入
  用户请求体 / 文件名 / MIME / 文件内容 / 文档内指令
      |
      v
认证与授权边界
  Bearer JWT -> User -> SQL 资源所有权
      |
      v
处理边界
  扩展名 / MIME / magic bytes / 大小 / Parser
      |
      v
存储与外部服务
  SQLite, 本地文件, ChromaDB, DeepSeek/Gemini/OpenAI
```

当前主要信任缺口：

- Chroma 查询没有用户边界。
- 文档内提示注入只靠系统提示声明“把文档当数据”，没有测试或结构化缓解。
- 外部模型会接收检索文本，部署者必须确认数据合规。
- 进程内限流不跨 worker，也不处理可信代理转发策略。

## 3. 分层与组件职责

### 3.1 接入层

| 组件 | 当前职责 | 状态 |
|---|---|---|
| React SPA | 认证、上传、文档/会话侧栏、流式聊天、Markdown 渲染、URL 路由 | 已接入 Bearer；浏览器冒烟 5 例 |
| Nginx | 静态资源、`/api` 代理、gzip、基础安全头 | 已提交；未运行验证 |
| FastAPI | 路由、依赖注入、生命周期入口 | 已提交 |
| CORS | 配置化来源白名单；禁止通配符与 credentials 同时启用 | 当前工作区 |
| RequestContextMiddleware | 生成/透传 `X-Request-ID`、访问日志、耗时 | 已提交 |

### 3.2 API 层

| 路由 | 职责 | 认证 |
|---|---|---|
| `POST /api/auth/register` | 创建账号并返回初始 JWT | 公开 |
| `POST /api/auth/login` | 校验密码并返回 JWT | 公开 |
| `GET /api/health` | 健康检查 | 公开 |
| `POST /api/documents/upload` | 校验、落盘、注册、入队索引（202） | 必须 |
| `GET /api/documents` | 当前用户文档分页列表 | 必须 |
| `GET /api/documents/{id}` | 当前用户文档详情，索引进度也看这里 | 必须 |
| `DELETE /api/documents/{id}` | 删除向量、文件、关系记录；索引中返回 409 | 必须 |
| `POST /api/documents/{id}/reindex` | 删除旧向量并入队重建（202） | 必须 |
| `POST /api/chat/` | 检索、回答、持久化消息 | 必须 |
| `POST /api/chat/stream` | 同一流程的 SSE 流式版本（ADR-003） | 必须 |
| `GET /api/chat/` | 当前用户会话分页列表（侧栏） | 必须 |
| `GET /api/chat/{id}` | 当前用户会话历史 | 必须 |
| `PATCH /api/chat/{id}` | 重命名会话（1–60 字符） | 必须 |
| `DELETE /api/chat/{id}` | 删除会话与消息 | 必须 |
| `GET /api/chat/conversation/{id}` | 兼容别名 | 必须 |
| `GET /api/documents/list` | 兼容别名 | 必须 |

路由只负责参数转换、错误映射和调用服务；认证通过 `get_current_user` 依赖完成。

### 3.3 应用服务层

| 服务 | 职责 | 当前边界 |
|---|---|---|
| `AuthService` | 注册、密码验证、邮箱规范化 | 不负责 JWT 编解码 |
| `DocumentService` | 文档注册、状态机、分页、删除、重建索引的入队准备 | 不在请求内解析；实际索引由队列执行 |
| `IndexQueue` | 进程内线程池：按 `document_id` 去重、独立 session、启动回收残留任务 | 进程重启丢任务，多 worker 无全局上限（ADR-005） |
| `DocumentProcessor` | 解析、分块、embedding、Chroma 写入/查询/删除 | 直接依赖 ChromaDB，尚未抽 `VectorStore` 协议 |
| `ConversationService` | 会话创建、历史读取、消息原子写入 | 按 `owner_id` 查询 |
| `RAGService` | 查询改写、检索、上下文编号拼装、模型回退、结构化引用、流式 token | 批量与流式共用 `retrieve` / `_build_prompt`；返回 `SourceChunk`，`[n]` 与数组下标同源生成。provider 顺序由 `LLM_PROVIDER_ORDER` 决定（默认 `deepseek,gemini,openai`），DeepSeek 走 OpenAI 协议但独立建客户端——它没有 embedding 端点 |

### 3.4 领域与解析层

- `Parser` 是协议，`ParserRegistry` 按后缀路由。
- PDF 页号和空白页由解析器给出。
- DOCX 只有一个逻辑页，`page_number=None`。
- 分块器只接收 `PageText`，不允许猜测页码。
- `chunk_index` 是文档内连续编号，不是页内编号。
- 解析错误被映射为：
  - 未知后缀：400。
  - `.doc`：415。
  - MIME/文件签名不匹配：415。
  - 文件过大：413。
  - 损坏文件：422。
  - 无可提取文本：400。

### 3.5 数据层

当前 ORM 模型：

```text
users
  id PK
  email unique
  password_hash
  role: member | admin
  created_at

documents
  id PK
  owner_id FK -> users.id, code currently non-null
  original_filename
  stored_filename
  file_path
  file_size_bytes
  page_count
  chunk_count
  status: processing | ready | failed
  error_message
  summary
  created_at
  updated_at

conversations
  id PK
  owner_id FK -> users.id, code currently non-null
  document_id FK -> documents.id, nullable
  title
  created_at
  updated_at

chat_messages
  id PK
  conversation_id FK -> conversations.id
  role: user | assistant
  content
  sources_json  # JSON 数组：SourceChunk（document_id/name/page/chunk_index/text_snippet）
  created_at
```

关系：

```text
User 1 --- N Document
User 1 --- N Conversation
Document 1 --- N Conversation
Conversation 1 --- N ChatMessage
```

约束：

- 主键为应用生成的 UUID 字符串。
- 时间戳使用 `datetime.now(UTC)`。
- SQLite 连接启用 `PRAGMA foreign_keys=ON`。
- 文档删除时先删 Chroma、再删文件、最后删数据库记录。
- 会话和消息通过 ORM/外键级联清理。

数据库生命周期风险：

- `create_all` 只创建缺失表，不修改已有列、约束或外键。
- 从 S3 升级到当前 S4 模型需要迁移旧 `documents.owner_id` 和 `conversations.owner_id`。
- 当前没有 Alembic 或手写迁移目录。
- 旧数据无法自动分配所有者；需要产品决策：清空开发库、导入到指定管理员，或保留只读归档。

### 3.6 向量与文件存储

Chroma 当前 chunk metadata：

```json
{
  "document_id": "uuid",
  "filename": "policy.pdf",
  "chunk_index": 0,
  "upload_date": "2026-11-23T00:00:00+00:00",
  "page_number": 1
}
```

`page_number` 只在解析器提供真实页码时存在。

当前缺失：

- `owner_id`。
- `embedding_model`。
- `embedding_dim`。
- `page_start/page_end`。
- `content_hash`。
- 显式 cosine metric。

本地文件：

- 原始上传目录由 `UPLOAD_DIR` 配置。
- 磁盘文件名是 UUID 加规范化后缀。
- 原始文件名只写入数据库。
- 数据库默认文件为 `backend/data/knowflow.db`。

## 4. 核心数据流

### 4.1 注册与登录

```text
POST /api/auth/register
  -> 速率限制
  -> 规范化邮箱
  -> 检查重复
  -> scrypt 哈希密码
  -> 写 users
  -> 签发 HS256 JWT
  -> 返回 access_token + user
```

```text
Authorization: Bearer <token>
  -> HTTPBearer
  -> PyJWT 校验签名/exp/sub
  -> DB 加载 User
  -> 路由使用 current_user
```

JWT 当前未实现 issuer、audience、jti、刷新令牌或撤销列表。

### 4.2 文档上传与索引

```text
POST /api/documents/upload
  -> JWT 认证
  -> 用户级上传限流
  -> basename 与后缀校验
  -> MIME 声明校验
  -> 创建 processing 文档记录
  -> 分块读写文件，同时检查大小和 magic bytes
  -> 202 Accepted {status: "processing"}
  -> IndexQueue.submit(document_id)                       # ADR-005
       -> ParserRegistry 选择解析器
       -> 页级分块
       -> 逐 chunk 生成 embedding
       -> 写入 Chroma
       -> 数据库更新 ready/page_count/chunk_count
```

失败路径：

- 写入失败、超大、签名错误：删除半成品文件，记录 `failed`，请求本身返回 413/415（同步可知）。
- 解析失败、空文本、索引异常：任务把行标成 `failed` 并写可读原因，**请求已返回 202**；前端轮询读到后显示在侧栏，完整堆栈只进日志。
- 服务重启：lifespan 把遗留的 `processing` 行标成 `failed`，提示用户 Reindex。

请求线程只做校验、落盘和入队，因此大文档不会再拖住 worker 或触发浏览器超时；代价是错误从 HTTP 状态码搬到文档状态（ADR-005）。

### 4.3 文档生命周期

- 列表：按 `owner_id` 过滤，按 `created_at desc, id desc` 分页。
- 详情：用户不拥有时返回 404。
- 删除：先清 vector chunks，再删文件，再删数据库；会话随文档级联删除。
- 重建索引：要求原文件存在；先删除旧 chunks，再重新解析和索引。

风险：

- 外部存储不参与数据库事务。
- 如果删除向量后数据库提交失败，记录可能仍是 `ready` 但没有向量。
- 重建索引解析失败时旧向量已经被删除。

### 4.4 聊天与会话

```text
POST /api/chat/
  -> JWT 认证
  -> 若有 document_id，校验文档属于当前用户
  -> conversation_id 存在时加载归属当前用户的历史
  -> 文档绑定冲突返回 409
  -> 组装最近 N 条历史
  -> RAG 检索与生成
  -> 记录 user/assistant 消息
```

流式版本复用同一套校验（`_prepare_chat`），差异只在响应与持久化时机：

```text
POST /api/chat/stream
  -> 相同的认证、归属与 409 校验
  -> 先提交会话行，start 事件携带 conversation_id
  -> start -> sources -> token* -> close
  -> 生成结束后用独立会话落库，close 返回 message_id
  -> 客户端断开：落库已产出的部分答案；零产出则删除新建会话
```

会话管理（P3-04）：

```text
GET    /api/chat/?limit&offset   -> 当前用户的会话摘要 + 总数，updated_at 倒序
PATCH  /api/chat/{id}            -> 重命名（1–60 字符，空白折叠），越权 404
DELETE /api/chat/{id}            -> 204，级联删除消息
```

列表用 `outerjoin` + `count` 一次取出消息数，避免 N+1；`selectinload` 预载文档名，摘要里不需要额外查询。

前端把当前会话放进地址栏（`/chat/{id}?doc={document_id}`），刷新与深链由 `GET /api/chat/{id}` 恢复；打开会话与 New Chat 用 `pushState`（前进/后退可用），流式回答新建会话时用 `replaceState`（不堆历史）。

当前 RAG：

```text
query
  -> 基于关键词调整检索数量
  -> DocumentProcessor.search_documents
  -> 始终带 owner_id 过滤；有 document_id 时再与它取交集
  -> 距离阈值过滤
  -> 无结果时读取前 10 个 chunk 作为 fallback（同样带 owner_id）
  -> prompt 拼装（摘录标记为不可信数据，并以 [End of Document Content] 收尾）
  -> 按 LLM_PROVIDER_ORDER 依次尝试（默认 DeepSeek → Gemini → OpenAI）
     DeepSeek 与 OpenAI 共用 openai SDK，只是 base_url 不同
  -> Offline Mode
```

已修复的关键缺陷：无 `document_id` 时的全库检索和 generic query 的二次查询都带 `owner_id`（KF-001）；文档内指令在 prompt 中被显式声明为数据，前端渲染再做 DOMPurify 净化（KF-020）。

### 4.5 删除级联

```text
DocumentService.delete_document
  -> get_document(owner_id)
  -> DocumentProcessor.delete_document_chunks
  -> unlink file
  -> DB delete document
  -> cascade conversations/chat_messages
```

SQLite 必须启用外键才可依赖级联，当前 engine 已监听连接执行 `PRAGMA foreign_keys=ON`。

## 5. 请求与错误边界

| 条件 | 当前响应 |
|---|---|
| 无/无效 Bearer Token | 401 + `WWW-Authenticate: Bearer` |
| JWT 密钥未配置 | 503 |
| 邮箱已注册 | 409 |
| 登录失败 | 401，统一错误文案 |
| 文档不存在或不属于当前用户 | 404 |
| 会话不存在或不属于当前用户 | 404 |
| 同一会话切换到另一文档 | 409 |
| 超限 | 429 + `Retry-After` |
| 未知后缀 | 400 |
| `.doc` | 415 |
| MIME 或 magic bytes 不匹配 | 415 |
| 超大文件 | 413 |
| 上传时签名/MIME 不符 | 415 |
| 解析失败或无可提取文本 | 202 + 文档 `failed`（原因在 `error_message`） |
| 索引中重复重建 | 409 |
| 索引中删除 | 409（避免索引任务在级联删除后又写回向量） |
| 队列已关闭（进程正在退出） | 503 + 文档 `failed` |
| 聊天/索引意外异常 | 500 通用文案（仅同步阶段），详细堆栈只进日志 |

## 6. 并发与性能边界

- `POST /api/chat/` 与 `POST /api/chat/stream` 的检索与生成都通过 `run_in_threadpool` 执行，不再阻塞事件循环；回归测试用 `asyncio.get_running_loop()` 探针断言这一点。
- `POST /api/chat/stream` 的检索、token 迭代与持久化都在线程池执行；每个活跃流占用一个 worker 线程与一个短生命周期数据库会话。
- `POST /api/documents/upload` 只做校验、落盘与入队，响应时间与文件大小线性相关，与索引时长无关。
- 索引在 `IndexQueue` 的 `INDEX_WORKERS` 个线程里跑（默认 2），同一文档不会重复入队；文档被删除后排队任务自动跳过。
- Sentence Transformer 首次加载、DeepSeek/OpenAI/Gemini 调用、Chroma 写入仍然是同步调用，只是不再占用请求线程与事件循环。
- 模型调用没有设置超时或重试策略，沿用 openai SDK 默认值（600s 超时、2 次重试）；provider 长时间挂起会把整条 SSE 请求一起拖住。
- 单 worker 下可通过；多 worker 时每个进程各有一个索引池，没有全局并发上限。
- 限流器是进程内 `dict + deque + Lock`，不适用于多实例。
- 有排队与状态查询，但没有取消、优先级或断点续跑（ADR-005 §5）。

## 7. 部署拓扑

### 7.1 本地开发

```text
React dev server :3000
  -> REACT_APP_API_BASE_URL
FastAPI :8000
  -> backend/data/knowflow.db
  -> backend/chroma_db
  -> backend/uploads
  -> external model APIs
```

### 7.2 Docker Compose

```text
Browser :80
  -> frontend Nginx
     -> static SPA
     -> /api -> backend:8000
Backend
  -> /app/data
  -> /app/chroma_db
  -> /app/uploads
```

Compose 挂载：

- `./backend/data:/app/data`
- `./backend/chroma_db:/app/chroma_db`
- `./backend/uploads:/app/uploads`

未验证项：

- `docker compose config`
- 镜像构建
- 容器间 DNS
- 健康检查依赖
- Nginx `/api` 代理
- 卷权限与非 root 运行

## 8. 目标架构

根目录 `ARCHITECTURE.md` 仍是长期目标架构的完整说明。目标主线为：

```text
Browser
  -> Nginx/TLS
  -> React SPA
  -> FastAPI Auth/Rate Limit
  -> Document Service / Chat Service
  -> Task Queue + Worker
  -> Parser / Embedding / VectorStore protocol
  -> PostgreSQL + Chroma/Qdrant/pgvector + Object Storage
  -> Hybrid Retrieval + Rerank
  -> LLM Provider Abstraction
  -> Logs / Metrics / Tracing
```

当前实现与目标之间的主要距离：

- 没有任务层。
- 没有真正的 VectorStore/Retriever 协议。
- 没有 provider abstraction 的独立接口层。
- SSE 事件协议（P2-06）、结构化引用（P2-04）与前端流式消费（P3-02）均已落地；会话侧栏与文档管理在前端拆成 `Sidebar` / `MessageList` / `Composer` / `Markdown` / `data.js` 五个模块。
- 没有检索评估。
- 没有生产数据库、对象存储和分布式限流。
- 前端有 React Testing Library 单测与 Playwright 浏览器冒烟，但 Playwright 用例目前打桩 `/api/**`，还不算全栈 E2E，也没有进入 CI。

## 9. 关键架构约束

所有后续 Agent 必须遵守：

1. 用户资源查询必须以 `owner_id` 为条件；新增向量检索必须同时具备用户边界。
2. chunk metadata 变更必须提供重建索引方案。
3. 更换 embedding 模型必须记录模型版本和维度，并拒绝混用查询。
4. 页码只能来自解析器。
5. 不允许路由直接操作 ChromaDB、SQL 或 provider SDK。
6. 不允许引入裸 `except`、静默失败或把异常详情返回客户端。
7. 新增长阻塞操作不得继续放在事件循环内。
8. 数据库结构变化必须提供迁移，不可只依赖 `create_all`。
9. 上传、外部 URL、模型调用和文档内提示注入必须有安全测试。
10. 新基础设施或重大替换必须先新增 ADR。

## 10. ADR 与架构文档

- [重要决策记录](important_decisions.md): 区分已接受 ADR、当前临时实现和仍未决的取舍。

- [ADR-001](adr/ADR-001-vector-store-and-retrieval-stack.md): 保留 Chroma + 自建检索协议，不引入 FAISS/LangChain。
- [ADR-004](adr/ADR-004-document-conversation-data-model.md): 文档、会话、消息与用户数据模型。
- [ADR-003](adr/ADR-003-streaming-answer-protocol.md): SSE 流式回答协议，`start`/`sources`/`token`/`error`/`close`。
- [ADR-005](adr/ADR-005-background-indexing.md): 后台索引，文档行即任务记录，202 + 轮询。
- 待写：ADR-002 混合检索与重排。
- 待写：ADR-006 对象存储与文档安全。
- 新发现的用户级向量隔离缺口应优先补 ADR-004 或新增 ADR，不得只改查询参数后静默上线。

## 11. 维护触发条件

出现以下变化时必须更新本文档：

- 新增/删除 API。
- 修改认证、所有权或限流边界。
- 修改数据库模型或迁移策略。
- 修改 chunk metadata、向量库或 embedding 模型。
- 修改上传处理、异步任务或部署拓扑。
- 引入新外部服务、存储、队列或监控组件。
