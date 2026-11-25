# KnowFlow AI 重要决策记录

> 快照: 2026-11-24（Asia/Shanghai）
> 用途: 解释项目为什么采用当前方案，哪些决策已经接受，哪些只是当前工作区实现，哪些仍未决
> 权威顺序: 用户最新要求 > 当前代码与测试 > 已接受 ADR > 本文件 > 其他规划文档

## 1. 阅读规则

本文件记录的是“决策”和“决策边界”，不等于功能已经完成。判断一个能力是否可用，必须回到当前源码、测试结果和 `docs/current_progress.md`。

状态含义：

| 状态 | 含义 |
|---|---|
| Accepted | 已通过 ADR 或项目负责人明确接受，后续实现应遵守 |
| Provisional | 当前工作区已有实现或明确方向，但尚未通过完整验收 |
| Open | 关键取舍尚未决定，不能在实现中默默假设 |
| Planned | 已写入路线图，尚无实现 |
| Rejected | 已比较并明确不采用 |

## 2. 决策总表

| ID | 决策主题 | 状态 | 证据/约束 | 对当前工作的影响 |
|---|---|---|---|---|
| ADR-001 | 保留嵌入式 ChromaDB，自建检索协议，不引入 FAISS/LangChain | Accepted | [ADR-001](adr/ADR-001-vector-store-and-retrieval-stack.md) | 后续 cosine、模型版本和检索抽象必须按 ADR 落地；当前仍未完成 |
| ADR-004 | SQLAlchemy 2.x、SQLite 开发库、UUID 主键、UTC 时间、文档三态 | Accepted | [ADR-004](adr/ADR-004-document-conversation-data-model.md) | S2/S3 已按此实现；S4 的 `owner_id` 变更需要迁移 |
| FRONT-001 | 保留 React SPA，不合并 Jinja2 SSR 模板 | Accepted（计划层面） | `DEVELOPMENT_PLAN.md` 1.3、根 `ARCHITECTURE.md` 3.2 | 前端仍应走 React；认证和组件化在其内完成 |
| WORKFLOW-001 | 按纵向切片推进，测试先行，切片结束同步文档 | Accepted（工程约定） | `AGENTS.md`、`DEVELOPMENT_PLAN.md` 19 | 不允许一次改多个无关模块，也不允许未跑门禁就标 Done |
| AUTH-001 | 使用 scrypt 哈希密码、HS256 JWT 和 Bearer 认证 | Provisional | 当前工作区 `security.py`、`auth_service.py`、`dependencies.py`、`frontend/src/auth.js` | 前端已接通（2026-11-24）；迁移、RBAC 与跨 worker 限流仍未收口，不能写成已验收能力 |
| AUTH-002 | 前端令牌存 `localStorage`，统一客户端注入 Bearer，401 即清空会话 | Provisional（2026-11-24） | `frontend/src/auth.js`、`frontend/src/AuthPanel.js`、3.4 节 | 接受 XSS 可读令牌的代价；P3-02 渲染 Markdown 前必须净化或禁用原始 HTML |
| SEC-001 | 用户资源必须在 SQL 查询中按 `owner_id` 隔离 | Accepted（2026-11-23） | 文档、会话路由与服务；`document_processor.chunk_scope` | 关系数据与 Chroma chunk 均按 `owner_id` 过滤，回归见 `test_vector_isolation.py` |
| SEC-002 | 无 `document_id` 的聊天也必须限制在安全检索范围 | Accepted（2026-11-23） | `chunk_scope`、`RAGService.retrieve` | `owner_id` 为必填关键字参数，fallback 与检索同范围 |
| SEC-003 | 上传必须做扩展名、MIME、magic bytes 和大小四道校验 | Provisional | 当前工作区上传路由与测试 | 已有代码，但示例配置、前端和完整门禁未同步 |
| RATE-001 | 单进程内存限流可用于开发基线，生产多实例需重新决策 | Provisional | `rate_limit.py`、`docs/known_issues.md` KF-010 | 不得把当前限流描述为分布式或代理感知限流 |
| JOB-001 | 索引在进程内线程池执行，`documents` 行即任务记录 | Accepted（2026-11-25，ADR-005） | [ADR-005](adr/ADR-005-background-indexing.md)、`app/services/index_queue.py` | 上传/重建返回 202，失败落到文档状态；进程重启会丢任务，启动时回收为 failed；多 worker 需重评 |
| ROUTE-001 | 当前会话由 URL 承载：`/chat/{id}?doc={document_id}` | Accepted（2026-11-25） | `frontend/src/routing.js`、`App.js` | 刷新、深链、前进后退都依赖它；托管必须把未知路径回退到 `index.html` |
| CI-001 | CI 与本地门禁执行同一组命令，后端覆盖率下限 85% | Accepted（2026-11-25） | `.github/workflows/ci.yml`、`scripts/check.ps1`、`scripts/check.sh` | 3.11/3.13 双版本；E2E 在 CI 用 `E2E_CHANNEL=bundled` |
| LLM-001 | 生成优先用 DeepSeek（OpenAI 兼容协议），provider 顺序由 `LLM_PROVIDER_ORDER` 决定 | Accepted（2026-11-25） | `app/core/config.py`、`RAGService._batch_generators` / `_stream_providers` | 批量与流式共用同一顺序，未配置的 provider 自动跳过；DeepSeek 没有 embedding 端点，接入它不解开 KF-007、也不能替代 KF-021 |
| VECTOR-001 | cosine、embedding model/dimension 必须显式治理 | Accepted（方向）+ 未实现 | ADR-001、`DEVELOPMENT_PLAN.md` P1-07 | 当前 Chroma 未显式配置 cosine，零向量兜底违反 ADR |
| REF-001 | 来源最终升级为结构化引用，页码只能来自解析器 | Accepted（2026-11-24，P2-04） | `app/models/schemas.py` `SourceChunk` | DOCX 页码保持 `null`，历史字符串来源映射为 `document_name` |
| STREAM-001 | 流式回答采用 Starlette 原生能力，事件语义为 `start/sources/token/error/close` | Accepted（2026-11-24，P2-06） | [ADR-003](adr/ADR-003-streaming-answer-protocol.md) | 不引入 sse-starlette；事件模型单测；断开时落库部分答案 |
| MIGRATION-001 | 数据库结构变更必须提供迁移，不得用 `create_all` 冒充迁移 | Accepted（工程约束） | ADR-004、`AGENTS.md` 7/9 | S4 非空 `owner_id` 目前没有旧库迁移，见 KF-004 |

## 3. 已接受决策

### 3.1 ADR-001：ChromaDB + 自建检索层

**决策：** 继续使用嵌入式 ChromaDB，在业务层定义 `VectorStore` 和 `Retriever` 协议；显式配置 cosine；记录 `embedding_model` 和 `embedding_dim`；不引入 FAISS、LangChain 或 LCEL。

**原因：**

- 当前是单人、低运维成本的开发项目，嵌入式 Chroma 不需要额外服务。
- Chroma 的 metadata `where` 可以把 `document_id`、用户范围和页码过滤下推到向量库。
- FAISS + LangChain 会引入较大的依赖面和后过滤命中率问题，且参考模板依赖私有属性和 pickle 反序列化。
- 通过协议抽象保留迁移 Qdrant/pgvector 的出口。

**当前差距：**

- 代码仍直接依赖 `DocumentProcessor` 和 Chroma 客户端，`retrieval/` 协议尚未落地。
- 集合未显式设置 `hnsw:space=cosine`。
- 没有记录 embedding 模型和维度。
- 未安装本地 embedding 模型时会写入零向量，ADR 明确不允许静默这样做。

**后续实现顺序：** 先做 S6 的 cosine、模型/维度 metadata 和零向量策略，再做混合检索；任何检索接口变更都要补用户范围测试。

### 3.2 ADR-004：关系数据模型

**决策：** 使用 SQLAlchemy 2.x ORM；开发期 SQLite；主键为应用生成 UUID；时间戳使用 `datetime.now(UTC)`；文档状态为 `processing/ready/failed`；关系数据通过服务层和级联边界管理。

**原因：**

- 文档、会话和消息需要服务重启后恢复。
- 向量库和磁盘无法参与数据库事务，必须明确删除顺序和补偿边界。
- UUID 和 UTC 为后续 PostgreSQL 迁移保留空间。

**当前差距：**

- ADR-004 写的是“S4 前 `owner_id` 可空，S4 迁移后非空”；当前工作区 ORM 已把 `owner_id` 写成非空，但没有把旧 S2/S3 数据库迁移过去。
- S4 引入了 `users` 和认证表，ADR-004 的原始表说明需要在新 ADR 或修订版中同步。
- 当前没有 `backend/app/db/migrations/` 实现。

### 3.3 React SPA 决策

**决策：** 保留当前 React 18 + Create React App 单页应用，不接受参考模板的 Jinja2 SSR 路线。后续在 React 内拆组件、增加认证、引用渲染、会话侧栏和可访问性。

**原因：**

- 现有代码、构建链、Jest 配置和部署文件都围绕 SPA。
- 当前目标是渐进产品化，不是替换前端运行时。
- 认证 Token、API 代理和前端状态可以在 SPA 内演进，不需要 SSR 才能解决。

**边界：** “保留 React SPA”不等于当前 UI 已达到产品化标准；目前仍是单文件 `App.js`（认证逻辑已拆到 `auth.js` 与 `AuthPanel.js`），没有组件化拆分、RTL 单测或 E2E，会话恢复仍只覆盖当前标签页内的上下文。

### 3.4 AUTH-002：前端 Token 存储与失效

**决策（2026-11-24）：** 前端把访问令牌与用户摘要放在 `localStorage`（键 `knowflow.access_token`、`knowflow.user`），请求统一由 `frontend/src/auth.js` 的 Axios 实例注入 `Authorization: Bearer`；任何带令牌的请求返回 401 时清空会话并回到登录界面。不实现刷新令牌。

**原因：**

- 后端只有 60 分钟有效期的 Bearer JWT，没有 Cookie 会话或 refresh 端点；前端若只放内存，刷新页面即登出，文档问答场景不可接受。
- `sessionStorage` 的 XSS 暴露面与 `localStorage` 相同（同样可被脚本读取），只是多标签不共享，没有换来实际安全收益。
- 改 HttpOnly Cookie 需要后端新增 Cookie 签发、CSRF 防护与 CORS 凭据策略，属于认证模型变更，超出 P1-06 的范围。

**接受的代价：**

- XSS 可读取令牌。P3-02 引入 Markdown 渲染后，渲染路径固定为 `marked` → `DOMPurify.sanitize` → `dangerouslySetInnerHTML`，并禁用 `img`/`iframe`/`form`/`input`/`style`/`link`/`meta`/`object`/`embed`（见 4.5）。风险从"必然可执行"降为"依赖净化器配置不退化"，但未消失：净化器自身漏洞、放宽 `FORBID_TAGS` 或改用 `dangerouslySetInnerHTML` 直接塞原始 HTML 都会重新打开这条路径。
- 令牌无法在服务端主动吊销，只能等过期；登出仅清理本地状态。

**复审触发条件（任一满足即重评）：**

- 上线公网或引入第三方脚本，或渲染路径出现"未经净化"的 HTML 注入点。
- 需要跨标签强制登出、设备管理或服务端吊销。
- 后端提供 refresh token 或迁移到 Cookie 会话。
- 需要满足禁止浏览器持久化令牌的合规要求。

## 4. 当前工作区方向性实现

以下不是正式 Accepted ADR，而是当前工作区的事实。接手者必须先验收再决定是否固化为 ADR。

### 4.1 JWT 与用户资源所有权

当前工作区的方向是：

- 用户注册、登录，密码使用 `scrypt` 哈希。
- JWT 使用配置中的密钥，带 `sub`、`iat`、`exp`。
- 受保护路由通过 Bearer 依赖加载用户。
- 文档和会话查询带 `owner_id`。
- 越权访问按 404 处理，避免泄露资源是否存在。

这解决了关系数据越权问题；2026-11-23 起向量检索层也已按 `owner_id` 隔离（见 4.3），2026-11-24 起前端已接入 Bearer 认证（见 3.4）：

- 不要把当前实现描述为“多用户安全已完全交付”，RBAC、跨 worker 限流与数据库迁移仍未完成。
- 向量隔离在数据层强制，不依赖路由是否已校验所有权；新增调用方必须传 `owner_id`。

### 4.2 上传安全与限流

当前工作区已经尝试：

- 后缀白名单。
- MIME 声明白名单。
- PDF/DOCX magic bytes。
- 大小限制、UUID 文件名和失败清理。
- 单进程滑动窗口限流。

未完成：

- 现有旧数据库没有迁移。
- 限流不跨 worker，也没有可信代理策略。
- 限流客户端键使用 `request.client.host`，经反向代理后所有用户会共享同一认证桶。

已完成（2026-11-23）：`.env.example` 与 README 已补 JWT、限流、CORS credentials；门禁转绿。

已完成（2026-11-24）：前端认证接入（登录/注册、Bearer 注入、401 清理），见 3.4 与 `docs/known_issues.md` KF-002。

### 4.3 结构化引用（P2-04）

2026-11-24 的实现方向：

- `SourceChunk` 是 API 契约：`document_id`、`document_name`、`page`、`chunk_index`、`text_snippet`。
- 检索层返回 `RetrievedChunk`（text + metadata + distance），不再只返回文本。
- `[n]` 编号与 `sources[n-1]` 由同一个去重后列表生成，模型只被要求复用编号，不允许自造。
- `page` 缺失保持 `null`，不伪造为 1。
- `sources` 从 `list[str]` 改为对象数组属于 BREAKING；历史 `sources_json` 字符串在读取时映射为 `document_name`。
- 上下文 token 预算尚未实现，当前由检索条数间接约束，属于后续 RAG 质量任务。

### 4.4 流式回答（P2-06）

详见 [ADR-003](adr/ADR-003-streaming-answer-protocol.md)。要点：

- 新端点 `POST /api/chat/stream`，复用 `POST /api/chat/` 的请求体、鉴权与 409 规则；旧端点保持不变。
- 事件序列 `start → sources → token* → close`，失败时 `error → close`；`close` 是终止符，不用 `[DONE]`。
- provider 只在“尚未产出 token”时回退；中途失败直接 `error`，避免一条回答里混两种模型措辞。
- 流式生成器不复用请求作用域 `Session`：FastAPI 0.106 起 `yield` 依赖在响应体发送前清理，改用同一 `Engine` 开短生命周期会话。
- 断开时落库已产出的部分答案；零产出则删除本次新建的空会话，避免“有标题无内容”的历史。
- 非目标：心跳帧、断点续传、多 worker 广播。前端流式渲染已于 P3-02 落地（见 4.5）。

### 4.5 前端流式消费与渲染净化（P3-02/P3-06）

**事实：**

- `EventSource` 不能带 `Authorization` 头，也不能发 JSON body，因此前端用 `fetch` + `ReadableStream` 自行解析 SSE 帧（`frontend/src/chatStream.js`）。
- 分帧规则按 ADR-003：边界是空行；CRLF 统一成 LF；读到一半的残帧留在 buffer 里等下一块；流结束时若仍有内容则补一个边界再解析。
- 401 单独处理：`streamAnswer` 自己检查状态码并 `clearSession('expired')`，因为 Axios 拦截器看不到 `fetch`。
- 渲染链固定为 `marked.parse` → `DOMPurify.sanitize`（`frontend/src/Markdown.js`），`FORBID_TAGS` 显式禁用 `img`、`iframe`、`form`、`input`、`style`、`link`、`meta`、`object`、`embed`。
- 不再使用 `react-markdown`：它是 ESM-only，与 CRA 5 自带的 Jest 27 冲突（`exports` 字段、`vfile` 的 `#minpath` 私有导入都解析失败），强行配置 `transformIgnorePatterns` 只能逐个补依赖。`marked` + `dompurify` 都提供 CJS 入口。

**代价与约束：**

- 自己维护分帧逻辑，必须靠 `chatStream.test.js` 的 11 个用例守住（CRLF、跨块残帧、非法 JSON 帧、401、取消）。
- 升级 `marked` 或 `dompurify` 都要重跑净化相关测试，不能只看构建通过。

### 4.6 提示注入边界（KF-020）

- 检索到的摘录在 prompt 里被标注为"从上传文件复制的不可信数据"，并以 `[End of Document Content]` 收尾，让模型能区分"数据结束、规则继续"。
- 这是提示词层缓解，不是强隔离；没有对抗样本评测集，也没有输出侧过滤。
- 若将来引入外部 URL 抓取或新的解析器，必须补 SSRF 防护与注入测试，不能沿用当前结论。

### 4.7 后台索引（ADR-005，KF-006）

**事实：**

- `app/services/index_queue.py` 是进程内 `ThreadPoolExecutor`，并发由 `INDEX_WORKERS`（默认 2）控制，按 `document_id` 去重。
- 任务只带 `document_id`，在独立 session 里重新读取文档并调用 `DocumentService.index_document`；文档已删除则直接跳过。
- `POST /api/documents/upload` 与 `POST /api/documents/{id}/reindex` 返回 **202**；解析失败不再走 HTTP 错误，而是写 `status=failed` + `error_message`。
- `main.py` 的 lifespan 在启动时回收上一次进程遗留的 `processing` 行，避免刷新后无限轮询。
- 前端轮询文档列表（1.5 秒一次，最多 120 次），索引期间禁用输入框。

**代价与约束：**

- 调用方必须理解"202 + 查状态"，不能再用上传响应的状态码判断解析是否成功。
- 进程崩溃会丢任务，只能靠启动回收 + 用户点 Reindex；没有断点续跑、取消或优先级。
- 多 worker 部署时每个进程各有一个池，没有全局并发上限。

### 4.8 会话 URL 与 CI 门禁（KF-018 / KF-013）

- 当前会话写在地址栏：`/chat/{conversation_id}?doc={document_id}`。打开会话与 New Chat 用 `pushState`，流式回答新建会话时用 `replaceState`，因此前进/后退可用且不堆历史。
- 浏览器状态不再另存一份：URL 是唯一真源，服务端是会话内容的唯一真源。刷新即重新拉取，没有本地缓存漂移。
- CI 的三个 job 与 `scripts/check.*` 执行同一组命令，后端覆盖率下限 85%（当前 90.0%），前端 ESLint 零告警、Jest、生产构建，E2E 用 Playwright 自带 Chromium。


### 4.9 生成用 DeepSeek（LLM-001）

- DeepSeek 的 chat 接口是 OpenAI 协议，因此直接用已装的 `openai` SDK，只换 `base_url`。不新增依赖，也不引入第二个 SDK 的错误模型。
- 客户端**不放进** `DocumentProcessor.openai_client`：那个客户端还负责 embedding，而 DeepSeek 没有 embedding 端点，混用会让 embedding 调用打到 DeepSeek 并失败。
- provider 顺序从代码里拿出来变成 `LLM_PROVIDER_ORDER`：三个 provider 各自「未配置就返回空」，调度层只负责按序尝试。这样换主供应商是改配置，不是改代码路径。
- 拼错的 provider 名在启动时直接报错。默认值里的未配置 provider 是正常的（返回空后继续），但写错的类型永远是配置事故，静默降级会让"AI 不回答"变成难查的问题。
- `deepseek-reasoner` 的 `reasoning_content` 不进入回答流：思维链混进带 `[n]` 引用的正文会破坏引用编号，也会把内部推理暴露给终端用户。
- 代价：仍然只有一条生成路径的实测，Gemini/OpenAI 分支没有 Key，等于「代码有测试、行为未验证」。模型调用没有超时设置，长挂起会拖住 SSE，见 `docs/architecture.md` 6。

## 5. 尚未决的关键取舍

### 5.1 向量用户隔离如何做

候选方案：

1. 每个 chunk 写 `owner_id`，所有检索强制按当前用户过滤。
2. 每个用户独立 Chroma collection。
3. 聊天必须绑定已校验的 `document_id`，暂不支持无文档全局检索。
4. 引入外部向量库的 tenant/RBAC 能力。

**已选定方案 1（2026-11-23）**：chunk metadata 写 `owner_id`；`chunk_scope()` 统一构造过滤；`search_documents`/`list_chunks`/`RAGService.query` 的 `owner_id` 为必填关键字参数；不带 `document_id` 时按 `owner_id` 过滤而非全库读取。

放弃方案 2 的理由：collection 数量随用户增长，运维与迁移成本高。放弃方案 3 的理由：产品需要"不指定文档也能问答"，且它不能防御猜测 `document_id`。方案 4 留给生产向量库升级时评估。

### 5.2 旧数据库是否保留（已决）

候选方案：

- 开发环境明确清空 `backend/data/knowflow.db`、Chroma 和 uploads 后重建。
- 编写编号迁移，把历史 `owner_id=NULL` 回填给指定管理员。
- 做只读归档，再建立新的用户数据库。

**已选定方案 2（2026-11-24）**：提供显式迁移脚本而非只写"重建策略"。

- `python scripts/migrate_s2_s3_database.py --owner-email <email>` 只打印计划，不改数据；加 `--apply` 才执行。
- SQLite 无法原地把可空列改成非空外键，因此重建 `documents`、`conversations` 两张表并回填 `owner_id`，再重建索引与 `PRAGMA foreign_key_check`。
- `--apply` 前自动拷贝备份 `<db>.backup-YYYYmmddHHMMSS`；未知账号整笔 `ROLLBACK`。
- 开发环境仍允许直接删库重建（方案 1）；两种做法都要在事后跑 `PRAGMA foreign_key_check`，不能只靠 `create_all`。

放弃方案 3 的理由：当前没有归档存储，只读库会带来第二套读取路径。多用户历史库的归属需要人工分批，脚本不做推断。

### 5.3 同步任务如何演进（已决）

2026-11-25 已选定"进程内线程池 + 文档行即任务记录"，详见 [ADR-005](adr/ADR-005-background-indexing.md) 与 4.7。结论是：不引入 Celery/RQ，不建 `jobs` 表，进度由 `GET /api/documents/{id}` 承担；进程重启丢任务的代价由启动回收 + 手动 Reindex 兜住。此条不再属于未决项。

### 5.4 JWT 存储与前端会话（已决）

2026-11-24 已选定 `localStorage` + 统一 Bearer 注入 + 401 清理，理由、代价与复审条件见 3.4 AUTH-002。此条不再属于未决项。

### 5.5 零向量回退

ADR-001 要求二选一：拒绝索引并返回明确错误，或降级为关键词检索。当前代码仍在无模型/无 Key 时回退零向量，属于已知未决实现偏差，不能当作最终方案。

## 6. 决策变更流程

1. 先确认问题、约束和可替代方案，不先写实现。
2. 影响组件边界、数据模型、接口或部署的决策，新增或更新 ADR。
3. 小范围的历史补充写入本文件；正式取舍链接到 ADR。
4. 更新 `DEVELOPMENT_PLAN.md` 的任务状态、`CHANGELOG.md` 和 `TODO.md`。
5. 如果实现与决策冲突，先记录冲突和风险，再选择修复实现、修订决策或明确豁免。
6. 测试未通过、迁移未验证或环境阻塞时，状态只能是 `In Progress`、`Blocked` 或 `Unverified`。

## 7. 不应从本文件推断的内容

- 本文件不是发布说明，不保证任何能力已部署。
- “Accepted”表示应遵守的方向，不代表对应任务已经标为 Done。
- 当前工作区的 JWT、限流、所有权代码不代表 S4 已完成。
- 没有写出的历史对话、用户偏好和未保存到仓库的决定，不应凭猜测补写。
- Docker、真实模型和 E2E 未运行的结论不能从配置存在推断为已验证。
