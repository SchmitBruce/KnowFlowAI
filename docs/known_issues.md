# KnowFlow AI 已知问题与风险

> 快照: 2026-11-25（Asia/Shanghai）
> 适用代码: 当前工作区（S1–S4、P2-04/P2-06、P3-02..P3-06、ADR-005 后台索引、CI）
> 原则: 未复现或未验证的内容标记为“风险/待验证”，不写成已确认 Bug

## 1. 严重度定义

| 级别 | 定义 | 处理要求 |
|---|---|---|
| Critical | 跨用户数据泄漏、密钥泄漏、不可恢复数据破坏 | 立即阻断交付，先修复并补测试 |
| High | 主流程不可用、认证/权限失效、数据库不兼容、质量门禁红 | 当前迭代内修复 |
| Medium | 功能错误、性能或质量明显不足、部署/评估缺口 | 排入近期切片 |
| Low | 体验、文档、维护性或非阻断技术债 | 随相关模块处理 |

状态：

- `Open`: 已确认或高可信，尚未修复。
- `In Progress`: 当前工作区有部分实现。
- `Blocked`: 受环境或外部条件阻塞。
- `Resolved`: 已修复并有证据。
- `Unverified`: 风险明确，但当前无法完整验证。

## 2. 问题总表

| ID | 严重度 | 状态 | 问题 |
|---|---|---|---|
| KF-001 | Critical | Resolved | 向量检索缺少用户隔离，可能跨用户泄漏文档片段（2026-11-23 修复） |
| KF-002 | High | Resolved | 前端没有认证集成，上传和聊天主流程不可用（2026-11-24 修复） |
| KF-003 | High | Resolved | S4 当前质量门禁为红：Ruff 2 错、pytest 2 失败（2026-11-23 修复） |
| KF-004 | High | Resolved | S2/S3 数据库没有迁移到 S4 非空 `owner_id` 外键（2026-11-24 提供迁移脚本） |
| KF-005 | High | Resolved | JWT 配置未进入示例和环境文档，默认认证返回 503（2026-11-23 修复） |
| KF-006 | High | Resolved | 上传已移入后台索引队列，聊天与上传都不再占用请求线程（2026-11-25 ADR-005） |
| KF-007 | Medium | Open（已缓解） | Chroma 未显式 cosine，未记录模型版本；零向量已降级为关键词检索（2026-11-25） |
| KF-008 | Medium | Resolved | 来源仍是字符串，没有结构化页码引用（2026-11-24 P2-04 修复） |
| KF-009 | Medium | Resolved | DOCX 全文解析（表格/文本框/内容控件 + 显式分页符逻辑页）并新增 PPTX 解析（2026-11-25） |
| KF-010 | Medium | Open | 限流为进程内实现，多 worker/代理场景不可靠 |
| KF-011 | Medium | Resolved | 前端 `.doc` 不一致与换文档沿用旧会话均已修复（2026-11-24） |
| KF-012 | Medium | Open | `google.generativeai` 已停止维护 |
| KF-013 | Medium | Resolved | CI（后端零容错 + 覆盖率 85%、前端 lint/测试/构建、E2E）已建立；RAG 评估拆到 KF-021（2026-11-25） |
| KF-014 | Medium | Blocked | Docker/Nginx 未运行验证 |
| KF-015 | Medium | Resolved | 真实模型问答已用 DeepSeek 端到端验证（2026-11-25）；Gemini/OpenAI 分支仍未真实执行 |
| KF-016 | Medium | Open | 原始 `docs/baseline/` 等历史资料仍可能过期 |
| KF-017 | Low | Open | 没有 Python 依赖锁文件 |
| KF-018 | Low | Resolved | 当前会话写入 URL，刷新与深链可恢复，侧栏支持分页（2026-11-25） |
| KF-019 | Low | Resolved | 回答已做净化后的 Markdown 渲染与可访问引用（2026-11-24 修复） |
| KF-020 | Medium | Resolved | 提示注入与渲染型 XSS 已有约束和测试（2026-11-24 缓解） |

---

## KF-001 向量检索缺少用户隔离

**严重度:** Critical  
**状态:** Resolved（2026-11-23）  
**影响:** 认证用户可能读到其他用户上传文档的检索片段。

修复后证据：

- `index_document` 为每个 chunk 写入 `owner_id`，且为必填关键字参数。
- 所有 Chroma 读取经 `chunk_scope(owner_id, document_id)`，有 `document_id` 时用 `$and` 同时约束两个字段。
- `search_documents` 与 `list_chunks` 的 `owner_id` 为必填，`RAGService.query` 同样必填并接收路由传入的 `current_user.id`。
- fallback 不再 `collection.get()` 全表，改为按 owner 过滤并 `limit`。
- 修复了 `_filter_results` 死代码：旧版本把它列为泄漏路径，但 `results` 非空必然提前返回、为空时函数开头已返回，该分支从不可达，已删除。
- 新增 `backend/tests/test_vector_isolation.py`（真实 ChromaDB，双用户双文档）与 `scripts/migrate_chunk_ownership.py`（默认只读审计）。

验收结果：

- A 带/不带 `document_id` 都检索不到 B 的文本。
- A 指定 B 的 `document_id` 返回空列表。
- fallback 只返回当前 owner 的 chunk。
- 删除 A 的文档不删除 B 的 chunks。

遗留：本机存量 2 条孤儿 chunk（无 `owner_id`、注册表无对应行）仍在集合中，但因过滤条件无法被任何用户命中；清理由 `--delete-orphans` 显式执行。

历史证据（修复前）：

- [rag_service.py](../backend/app/services/rag_service.py) 的 `query` 只在传入 `document_id` 时过滤。
- 无 `document_id` 时，[rag_service.py](../backend/app/services/rag_service.py) 调用 `collection.get()`，读取整个集合。
- [rag_service.py](../backend/app/services/rag_service.py) 的 `_filter_results` 曾被认为会在初始召回为空时扩展成全集合检索；复核后确认该分支不可达，属死代码。
- [document_processor.py](../backend/app/services/document_processor.py) 写入 chunk 时只记录 `document_id`、文件名、chunk index、日期和页码。
- Chat 请求允许 `document_id=None`，会话 `document_id` 也允许为空。

攻击/误用路径：

1. 用户 A 和用户 B 各上传一份文档。
2. 用户 A 发起不带 `document_id` 的聊天。
3. 向量查询在整个集合执行。
4. 若 B 的 chunk 满足距离/fallback 条件，B 的文本会进入 prompt 或离线结果。

即使前端平时总传 `currentDocumentId`，API 仍允许省略，不能依赖客户端约束。

当时的修复方向（已全部落地，保留作决策记录）：

- 在上传索引时把 `owner_id` 写入每个 chunk metadata。
- `search_documents` 和 fallback 强制接收 `owner_id`。
- 有 `document_id` 时同时过滤 `document_id` 和 `owner_id`。
- 所有 fallback 和 generic query 必须继续传递当前用户的过滤条件，不能因为初始无结果而扩大检索范围。
- 无 `document_id` 时过滤 `owner_id`，或产品上明确要求必须指定当前用户文档。
- 增加双用户、双文档回归测试，断言 A 的返回文本不含 B 的标记词。
- 对旧 Chroma 数据提供重建索引或迁移脚本。

验收：

- 两个用户上传可区分文本。
- A 带/不带 `document_id` 都不能检索到 B 的文本。
- A 指定某个无匹配结果的 `document_id` 时，不能通过 generic fallback 检索到全局或其他用户文本。
- A 不能通过猜测 B 的 `document_id` 绕过。
- 删除 A 的文档不删除 B 的 chunks。

## KF-002 前端没有认证集成

**严重度:** High  
**状态:** Resolved（2026-11-24）  
**影响:** 浏览器主流程曾完全不可用。

原始证据：

- [App.js](../frontend/src/App.js) 的上传和聊天 Axios 请求没有 `Authorization` 头。
- 前端没有注册、登录、Token 存储、401 处理或用户信息界面。
- 后端的文档与聊天接口已依赖 `get_current_user`。

原始结果：上传 401、聊天 401、用户无法通过 UI 创建账号。

修复（2026-11-24）：

- 新增 `frontend/src/auth.js`：Token 与用户信息读写、会话订阅、Bearer 请求头注入、401 自动失效。
- 新增 `frontend/src/AuthPanel.js`：登录/注册切换、客户端校验、`role="alert"` 错误提示、提交中禁用。
- `App.js` 未登录只渲染认证界面；登录后侧栏显示当前账号并支持退出；401 时清空 Token、消息、会话与当前文档，回到登录并提示会话过期。
- 错误文案按 401/409/422/429/503 与网络失败分类，替换原先的 `Server error: xxx` 原始状态码。
- Token 存储方案与 XSS 代价写入 `docs/important_decisions.md` 的 AUTH-002。

验证：

- `auth.test.js` 覆盖持久化、损坏载荷、订阅通知、请求头注入、401 清理、登录 401 不误判为过期、错误文案。
- `App.test.js` 用静态渲染确认未登录/已登录两条分支。
- 真实 uvicorn 冒烟按前端调用顺序跑通：注册 201 → 无令牌 401 → 带令牌 200 → 重复注册 409 → 错误密码 401 → 登录 200 → 聊天 200。

剩余缺口：

- 浏览器端 E2E 未建立（P3-06），当前证据止于单元测试与 HTTP 冒烟，没有真实浏览器点击验证。
- 前端仍未消费 `POST /api/chat/stream`（P3-02）。
- 文档管理与会话侧栏未实现（P3-03/P3-04）。
- Token 无刷新机制，过期即重新登录；JWT 有效期由 `JWT_EXPIRE_MINUTES` 控制。

## KF-003 S4 当前质量门禁为红

**严重度:** High  
**状态:** Resolved（2026-11-23）  
**影响:** S4 不能提交为完成，P1-06 不能标记 Done。

修复前证据：

Ruff：

```text
backend/app/routers/chat.py: I001 import un-sorted
backend/tests/test_chat_router.py: I001 import un-sorted
```

pytest：

```text
test_conversation_history_survives_a_database_restart
TypeError: _client_for() missing 1 required positional argument: 'user'

test_conversation_cannot_switch_documents
TypeError: _document() missing 1 required positional argument: 'owner_id'
```

原因：测试工厂改为显式用户上下文，但两个旧用例没有同步。

修复内容：

- 两处导入按 isort 分组重排。
- 新增 `_user()` 工厂；重启用例先建用户，重开连接后用 `session.get(User, id)` 取回同一用户，避免 detached 实例跨会话复用。
- 切换文档用例显式传入 owner id。

验收：`ruff check backend` 通过；`pytest` 81 passed（含新增隔离测试），退出码 0。

遗留：未认证聊天/会话读取的 401 测试已由 `test_chat_router` 之外的认证测试覆盖，仍需在 S4 收口时确认无遗漏。

## KF-004 数据库没有 S4 迁移

**严重度:** High  
**状态:** Resolved（2026-11-24）  
**影响:** 直接复用 S2/S3 的 SQLite 数据时，模型约束与数据库实际结构不一致。

当前模型：

- `documents.owner_id` 非空、FK。
- `conversations.owner_id` 非空、FK。

历史数据库：

- S2/S3 的 `owner_id` 可空，且没有 users 外键。
- `create_all` 只创建缺表，不会 ALTER 已有列。
- 没有 Alembic 或手写迁移目录。

可能后果：

- 旧记录仍为 `owner_id=NULL`，不会出现在任何用户列表。
- 数据库仍允许插入空所有者，代码约束没有落到 schema。
- 删除用户或资源时，旧库没有预期外键级联。
- 新 Agent 误以为 schema 与 ORM 完全一致。

建议决策：

- 开发环境：明确允许清空 `backend/data/knowflow.db`、`backend/chroma_db`、`backend/uploads` 并重建。
- 需要保留数据：增加编号迁移，回填 `owner_id` 到指定用户，重建表或使用批处理迁移，再验证 FK。
- 生产/Alembic 触发条件必须记录 ADR。

禁止：

- 直接在旧库上启动后宣称用户隔离已验证。
- 用 `create_all` 冒充迁移。

修复（2026-11-24）：

- 新增 `backend/app/db/legacy_migration.py`：`_plan()` 只做只读探测，`migrate(..., apply=False)` 输出计划，`apply=True` 才动数据。
- SQLite 无法原地把可空列改成非空外键，因此对 `documents`、`conversations` 采用**表重建**：建新表 → `INSERT ... SELECT` 回填 `owner_id` → 删旧表 → 改名 → 重建索引。
- 连接使用 `isolation_level=None`，整笔迁移在显式 `BEGIN/COMMIT` 内；任一校验失败或 `--owner-email` 不存在时 `ROLLBACK`，`users` 表也一并回滚，不会留下半迁移状态。
- `--apply` 前先用 `shutil.copy2` 备份成 `<db>.backup-YYYYmmddHHMMSS`，备份路径打印在报告里。
- 提交后执行 `PRAGMA foreign_key_check`，并用 `_verify_owner_scope()` 断言没有空 `owner_id`、行数未减少。
- `scripts/migrate_s2_s3_database.py` 提供 CLI：`--database`（默认取 `settings.effective_database_url`，非 `sqlite:///` 直接拒绝）、`--owner-email`（必填）、`--apply`。
- 回归测试 `backend/tests/test_legacy_migration.py` 共 8 例：计划不改库、二次运行为空操作、`--apply` 回填与行数保持、未知账号整笔回滚、外键与索引存在、非 SQLite URL 拒绝等。

残余风险：

- 迁移只支持 SQLite；切换到 Postgres 前必须补 Alembic，见 `docs/important_decisions.md`。
- 迁移会把**所有**历史记录归给同一个 `--owner-email`，多用户历史库需要人工分批，脚本不做归属推断。

## KF-005 JWT 配置缺失

**严重度:** High  
**状态:** Resolved（2026-11-23）  
**影响:** 按当前示例启动后，认证不可用。

修复前事实：

- `Settings.jwt_secret_key` 默认 `None`。
- 缺少密钥时，登录/注册和受保护接口返回 503。
- `backend/.env.example` 和根 `.env.example` 当时没有 `JWT_SECRET_KEY`、`JWT_EXPIRE_MINUTES`、`AUTH_RATE_LIMIT_PER_MINUTE`、`UPLOAD_RATE_LIMIT_PER_MINUTE`、`CORS_ALLOW_CREDENTIALS`。
- README 没有完整认证启动说明。

修复内容：

- `backend/.env.example` 加入开发占位密钥（47 字符，明确标注只能本地用）与 4 项认证配置，复制示例即可注册/登录。
- 根 `.env.example`（Docker/生产）保留空值，并新增 4 项配置说明。
- `Settings` 新增策略：`ENVIRONMENT=production` 且未配置 JWT 时**启动即失败**，不再启动后每个受保护接口返回 503。
- README 更新认证说明与环境变量表。
- 新增 3 个配置测试：生产缺密钥拒绝、生产有密钥通过、开发可无密钥。

仍未完成（不属于本项）：

- 健康检查目前不区分“进程活着”和“认证未配置”。这正是生产快速失败策略要替代的部分。
- 缺失/短/过期 Token 的接口级测试已在 `test_auth_router.py` 覆盖，但未覆盖 `jti`/吊销，因为尚未实现。

## KF-006 同步索引和同步 RAG 阻塞

**严重度:** High/Medium  
**状态:** Resolved（2026-11-25，ADR-005）  
**影响:** 大文档或慢模型导致请求超时、吞吐下降、事件循环阻塞。

修复前事实：

- 上传接口在请求内解析、embedding、Chroma 写入，50 MB 的 PDF 要几十秒到几分钟。
- Chat 路由是 `async def`，但内部 `rag_service.query` 是同步调用。
- 没有后台任务、job 状态、取消或进度。
- 前端上传超时 120 秒、聊天超时 60 秒。

修复（2026-11-25）：

- `app/services/index_queue.py`：进程内 `ThreadPoolExecutor`（`INDEX_WORKERS`，默认 2），按 `document_id` 去重，任务在独立 session 里执行；文档在排队期间被删除时任务直接跳过。
- `POST /api/documents/upload` 校验（扩展名 / MIME / magic bytes / 大小）后返回 **202** 与 `status: "processing"`，解析与 embedding 交给队列；`POST /api/documents/{id}/reindex` 同样 202，文档仍在 `processing` 时返回 409。
- 解析失败不再同步返回 422/500，而是把行标成 `failed` 并写 `error_message`；前端轮询读到后在侧栏显示可见的错误行。
- `main.py` 的 lifespan 在启动时调用 `reconcile_interrupted_documents()`，把上一个进程遗留的 `processing` 行标成失败并提示 Reindex，避免刷新后无限轮询。
- 前端每 1.5 秒轮询一次文档列表（上限 120 次 / 约 3 分钟），索引期间禁用输入框并提示 `Indexing this document…`。
- 聊天两条路径在 2026-11-24 已移出事件循环：流式端点全程走 `iterate_in_threadpool`，批量端点 `await run_in_threadpool(rag_service.query, ...)`。

验证：

- `backend/tests/test_index_queue.py`（6 例）：任务完成、重复提交只跑一次、解析失败落库、删除后跳过、关闭后拒绝新任务、启动回收。
- `backend/tests/test_document_router.py`：上传 202、索引中重建 409、队列关闭时 503 且行标失败、损坏文件 202 + `failed`。
- `frontend/src/App.upload.test.js`（2 例）与 Playwright「an upload stays disabled until background indexing finishes」。

残留（不阻塞关闭，已写入 ADR-005 §5 复审条件）：

- 进程崩溃会丢任务，需要用户手动 Reindex；没有断点续跑与取消接口。
- 多 worker 部署时每个进程各有一个池，没有全局并发上限；任一 worker 启动时的回收会把其它 worker 在跑的行短暂标成 `failed`，任务跑完又会写回 `ready`。部署成多 worker 前必须先处理这一条。

## KF-007 Chroma 距离、模型版本与零向量

**严重度:** Medium  
**状态:** Open  
**影响:** 检索结果可能没有语义意义，模型升级后查询向量不兼容。

事实：

- `get_or_create_collection` 没有显式 `hnsw:space=cosine`。
- chunk metadata 没有 `embedding_model` 和 `embedding_dim`。
- 当前 `.venv` 未安装 Sentence Transformers/torch。
- `get_embedding` 在无 OpenAI Key、无本地模型时返回全零向量。
- ADR-001 要求禁止静默零向量。

修复：

- 显式配置 cosine。
- 集合级别记录 embedding model/dim。
- 查询时校验一致性，不一致拒绝并提示重建。
- 增加重建索引脚本和指标对比。

已落地的缓解（2026-11-25）：

- **零向量检索降级为关键词评分**：`search_documents` 在查询向量为全零或存量向量为全零时，不再走 Chroma 排序（零向量下所有距离并列，Chroma 按插入序倒序返回并列项，28 页 PPT 只会露出最后 8 页），改为按查询词与 chunk 的重合度排序（CJK 语句另贡献二元组，权重 0.5），0 分并列保持文档顺序——开头页永远可达。
- 实测（真实数据）：28 页 PPT 检索"组员介绍与分工"首中第 2 页、"遇到的问题"首中第 27 页；20 页 PDF "如何注册账号"返回第 1-8 页。此前三者分别只能命中第 21-28 / 13-20 页。
- 残余问题：cosine 空间、embedding 模型版本治理（KF-007 主体）仍开放；真实语义检索需安装 sentence-transformers 或配置 OpenAI embedding。

## KF-008 来源不是结构化引用

**严重度:** Medium  
**状态:** Resolved（2026-11-24，P2-04）  
**影响:** 用户无法验证回答来自哪份文档、哪一页、哪段原文。

修复前：

- `ChatResponse.sources` 和消息 `sources_json` 是 `list[str]`。
- RAG 只返回 `Document` 或 `General Knowledge`。
- PDF chunk 有页码，但未进入来源响应。
- DOCX 页码不存在。

修复内容：

- `SourceChunk`：`document_id`、`document_name`、`page`、`chunk_index`、`text_snippet`。
- 检索返回 `RetrievedChunk`（文本 + metadata + distance），不再丢失页码与 chunk 序号。
- prompt 中每个片段带 `[n]` 编号，`n` 与 `sources[n-1]` 同源生成，禁止模型自造编号。
- 同一 chunk 去重后再编号，避免编号与数组错位。
- `page` 缺失保持 `null`，不伪造为第 1 页。
- 旧数据兼容：历史 `sources_json` 中的字符串映射为 `document_name`，`document_id` 为空。
- 前端以 `<details>` 引用芯片展示文档名、页码与片段，可键盘展开。

遗留：

- 引用芯片属于最小实现，Markdown 渲染与完整交互仍归 P3-02。
- 未做上下文 token 预算，当前由检索条数间接约束。
- 组件级测试（RTL）归 P3-06。

## KF-009 DOCX 解析限制

**严重度:** Medium  
**状态:** Resolved（2026-11-25）  
**影响:** 此前 Word 表格类文档只会读出第一页的段落，表格、文本框与分页内容全部丢失。

原问题：

- `DocxParser` 只遍历 `document.paragraphs`（顶层段落），表格单元格、文本框、内容控件里的文字全部丢失。
- DOCX 无物理分页，page_number 为 `None`。

修复（`app/parsers/docx.py` 重写）：

- 直接遍历 `w:body` XML：段落、表格（含嵌套）、`w:sdt` 内容控件与文本框全部按文档顺序提取；表格行以 `单元格 | 单元格` 序列化。
- `mc:Fallback` 与修订删除（`w:del`/`w:moveFrom`）内容跳过，避免文本框内容重复或把已删除文字带进索引。
- 显式分页符（`w:br type="page"`、`w:lastRenderedPageBreak`）切分逻辑页并从 1 编号；完全没有分页符的文档仍保持整篇一页且 `page_number=None`，不为自动分页的结果编造页码。
- 页眉页脚仍未提取（通常是噪声，刻意排除）；扫描版无 OCR，仍属 P2。
- 新增 PPTX 解析（`app/parsers/pptx.py`）：每页幻灯片一个 PageText，页码即幻灯片序号，覆盖文本框、表格与组合形状。

验证：`test_parsers.py` 含表格分页 / 文本框去重 / PPTX 三页与空演示等 12 例；`scripts/smoke_knowledge.py` 真实上传 3 页含表格 DOCX 与 2 页 PPTX，预览逐页文本与统计（页数 5）全部通过。

## KF-010 限流与代理边界

**严重度:** Medium  
**状态:** Open  
**影响:** 多 worker 或反向代理下限流不准确。

事实：

- `SlidingWindowRateLimiter` 使用进程内字典。
- 登录/注册键使用 `request.client.host`。
- Docker Compose 中后端看到的是 Nginx 服务地址，可能使所有用户共享同一 auth bucket。
- 没有可信 `X-Forwarded-For` 解析策略。
- 空 key 不会主动清理，长期可能积累。

修复：

- 明确部署信任的代理来源。
- FastAPI/uvicorn 配置 proxy headers 或使用可信代理中间件。
- 多实例时迁移到 Redis。
- 增加内存清理、X-Forwarded-For 信任和 429 恢复测试。

2026-11-24 补充（边界测试，未改变单进程实现）：

- 新增 `backend/tests/test_rate_limit.py` 共 5 例：窗口内放行到上限、超限拒绝并带 `Retry-After`、窗口滚过之后恢复、不同 client key 互不影响、空 key 列表不累积。
- 用 `time.monotonic` 打桩推进时间，测的是**边界**而不是靠 `sleep` 等待，因此测试确定性、不拖慢套件。
- `test_auth_router.py::test_login_is_rate_limited_per_client` 覆盖端点级 429。
- 这组测试固定了当前单进程语义，为将来换 Redis 时提供行为基线；多 worker 与真实代理头仍未验证，状态保持 Open。

## KF-011 前端文件与文档切换状态

**严重度:** Medium  
**状态:** Resolved（2026-11-24）  
**影响:** 用户会看到与后端规则冲突的错误。

问题一：`.doc`（已修复）

- 前端曾允许 `.pdf`、`.doc`、`.docx`，而后端明确拒绝 `.doc` 并提示转成 PDF/DOCX。
- 用户会先通过前端校验，再收到 415。
- 2026-11-24 起前端 `accept` 与本地校验均只接受 `.pdf`、`.docx`，与后端一致。

问题二：换文档后沿用旧会话（已修复）

- 上传新文档时前端只更新 `currentDocumentId`，不清空 `conversationId`。
- 后端禁止同一会话绑定到另一文档，返回 409。
- 用户必须手动 New Chat 才能正常提问。

修复内容：

- `ALLOWED_EXTENSIONS` 只保留 `.pdf`、`.docx`，`accept` 与本地校验同步收紧，并由 `App.test.js` 断言渲染出的 `accept`。
- `selectDocument()` 在切换文档时主动 `setActiveConversationId(null)` 与 `setMessages([])`，让"选文档"隐含"开新会话"，不再触发后端 409。
- `handleUpload()` 成功后同样重置会话与消息，只把新文档设为当前文档。
- `Sidebar.test.js`、`App.streaming.test.js` 覆盖选择文档与流式提问的交互。

残余风险：

- 从侧栏打开历史会话时不受此约束：打开的是该会话自己的 `document_id`，不会与当前文档冲突；若用户随后想在新文档上提问，仍需点 New Chat。这是有意的产品选择，不是遗漏。

## KF-012 Google SDK 已停止维护

**严重度:** Medium  
**状态:** Open  
**影响:** 未来可能无法获得安全修复或 API 兼容更新。

事实：

- `rag_service.py` 使用 `google.generativeai`。
- 运行时输出停止维护 FutureWarning。
- TODO 已记录迁移到 `google.genai`。

修复：

- 在 provider 抽象层内替换 SDK。
- 增加有 Key/无 Key、超时、错误降级测试。
- 不应让模型 SDK 直接渗入业务服务。

## KF-013 缺少 CI、E2E 与 RAG 评估

**严重度:** Medium  
**状态:** Resolved（CI / E2E / 覆盖率，2026-11-25）；RAG 评估拆到 KF-021  
**影响:** 回归只能靠手工，无法证明材料可信。

修复（2026-11-25）：

- `.github/workflows/ci.yml`，三个 job：
  - `backend`：Python **3.11**（与 `backend/Dockerfile` 一致）与 **3.13**（与开发 venv 一致）矩阵，跑 Ruff、mypy、`pytest --cov=app --cov-fail-under=85`。
  - `frontend`：Node 18，`npm ci` + ESLint（`--max-warnings=0`）+ Jest + 生产构建。
  - `e2e`：`npx playwright install --with-deps chromium`，用 `E2E_CHANNEL=bundled` 跑 5 条浏览器冒烟；失败时上传 `playwright-report/` 与 `test-results/`。
- `scripts/check.ps1` 与 `scripts/check.sh` 的 pytest 带同一套覆盖率参数，本地通过即意味着 CI 的 Python 命令通过。
- 覆盖率基线 **90.0%**，阈值 **85%**：删掉一个测试文件会失败，正常重构仍有余量。
- 三种检查在 `pull_request`、`main`/`master`/`codex/**` 推送和手动触发时运行，同一分支的新推送会取消旧运行。

仍未覆盖（见 KF-021）：

- 全栈 E2E：Playwright 用例打桩 `/api/**`，没有跑真实 uvicorn + Chroma。
- golden set、recall@k、MRR、忠实度。

限制：

- 仓库没有远端，工作流尚未在 GitHub 上真实执行过；已做的是 YAML 结构校验 + 逐条本地执行 job 中的命令（3.13 与 Node 18 之外的组合无法在本机复现）。
- `E2E_CHANNEL=bundled` 需要 Playwright 自带的 Chromium；本机 CDN 下载失败，因此该分支只有在 CI 或已装浏览器的机器上才会用到。

## KF-014 Docker/Nginx 未验证

**严重度:** Medium  
**状态:** Blocked  
**影响:** 配置存在但不可宣称部署可用。

阻塞：

- 当前机器没有 Docker。

待验证：

```powershell
docker compose config
docker compose up --build
```

检查：

- 后端健康。
- 前端健康。
- `/api` 代理。
- SQLite、Chroma、uploads 卷。
- CORS 与生产环境变量。
- 非 root 用户和文件权限。

## KF-015 真实模型问答未验证

**严重度:** Medium  
**状态:** Resolved（2026-11-25，DeepSeek 路径）  
**影响:** 此前只验证过离线链路，无法证明真实模型的调用、流式与引用正常。

**修复前事实：** 三个 provider 分支（Gemini/OpenAI/离线）中，前两个从未真实执行；`LLM_PROVIDER_ORDER` 也不存在，provider 顺序硬编码在 `generate_response` 与 `stream_answer` 里。

**修复：**

- 新增 DeepSeek provider：OpenAI 兼容协议，用 `openai` SDK + `DEEPSEEK_BASE_URL` 直连，不引入新依赖。
- 新增 `LLM_PROVIDER_ORDER`（默认 `deepseek,gemini,openai`），批量与流式共用同一顺序；未配置的 provider 返回空值并自动跳到下一个。
- DeepSeek 客户端独立于 `DocumentProcessor.openai_client`：后者还要服务 embedding，而 DeepSeek 没有 embedding 端点。
- `deepseek-reasoner` 的 `reasoning_content` 被显式丢弃，思维链不会混进带引用编号的回答。
- 配置校验拒绝拼错的 provider 名（否则会静默关闭生成能力）。

**验证（真实 Key + 真实 uvicorn，23 项断言全通过）：**

- 批量：`4712 units shipped in Q3 [2]`，2.49s，`[2]` 指向的 chunk 确实是那一页。
- 流式：首 token 0.47s，28 个 delta，事件序列 `start → sources → token… → close`，无 `error`。
- 多轮：同一会话第二轮仍能引用上下文，历史 3 轮 user/assistant 交替正确。
- 失败路径：单测覆盖 provider 抛错后回退、首个 token 之前失败可换源、中途失败抛给路由。

**残留：**

- Gemini 与 OpenAI 两个分支仍未被真实调用（无 Key），只能算"代码路径有测试覆盖"。
- 没有测到超时与配额耗尽：OpenAI 兼容客户端的默认重试与超时未调优，长挂起会把 SSE 请求一起拖住。
- 答案质量没有度量；引用是否真的支撑结论需要 KF-021 的 golden set。

**以下旧清单保留供对账：** Gemini 正常、Gemini 超时/失效后 OpenAI 回退、OpenAI 失败后离线回退、不记录密钥和完整文档、结构化引用与提示注入测试。

其中"回退"与"引用"两条已由单测与本轮冒烟覆盖；"不记录密钥"由 `SecretStr` 与日志脱敏保证，未单独抓日志断言。

## KF-016 文档漂移

**严重度:** Medium  
**状态:** Open  
**影响:** 新 Agent 可能按旧说明操作。

已知过期点：

- `docs/baseline/CONFIGURATION.md` 写前端硬编码 API。
- `docs/baseline/*` 提到不存在的 GitLab CI、旧仓库 URL、无用户管理。
- `docs/baseline/` 和 `REDEVELOPMENT_PLAN.md` 主要描述历史基线，不能直接证明当前代码行为。
- `P4-06` 已于 2026-11-23 同步根 README、项目概览、架构、计划、TODO、CHANGELOG 和跨 Agent 知识库；这不等同于 S4 实现完成。

处理：

- 以 `docs/project_overview.md`、`docs/current_progress.md` 和源码为准。
- 后续统一更新或给 `docs/baseline/` 增加清晰的“历史资料”标识。
- 根目录治理文档与知识库冲突时，优先核对当前 `git status`、源码和当天测试结果，再修正文档。

## KF-017 Python 依赖未锁定

**严重度:** Low  
**状态:** Open  
**影响:** 不同时间安装可能得到不同版本组合。

现状：

- `requirements.txt` 和 `requirements-dev.txt` 只有区间。
- 前端有 `package-lock.json`。
- 当前 `.venv` 不含完整运行时依赖。

建议：

- 在完整环境中生成锁文件。
- 记录 Python 3.11 和 3.13 验证差异。
- CI 使用锁文件安装。

## KF-018 前端状态不持久化

**严重度:** Low  
**状态:** Resolved（2026-11-25）  
**影响:** 刷新页面丢失当前打开的消息与选中会话。

修复前事实：

- `messages`、`conversationId`、`currentDocumentId` 都是组件内存状态，刷新后回到空白页。
- 没有 URL 路由，无法分享或直接打开某个会话。

修复（2026-11-25）：

- 当前会话由 URL 承载：`/chat/{conversation_id}?doc={document_id}`，`routing.js` 负责解析与写入。
- 刷新、书签、直接粘贴链接都会打开同一条会话；`GET /api/chat/{id}` 返回 404 时清掉 URL 并提示 "That conversation is no longer available."。
- 打开会话与 New Chat 用 `pushState`（因此前进/后退可用），流式回答新建会话时用 `replaceState`，不会为同一条会话堆历史记录。
- 选中文档写进 `?doc=`，刷新后仍停留在同一文档；New Chat 保留文档、清空会话。
- 会话侧栏与文档列表都支持「加载更多」：会话用 `limit`/`offset`，文档用 `page`/`page_size`，两个列表都按 `total` 判断是否还有下一页。

验证：

- `frontend/src/routing.test.js`（6 例）：路径解析、查询参数、URL 构造、history 语义。
- `frontend/src/App.routing.test.js`（5 例）：深链恢复、失效会话清 URL、打开会话写地址栏、New Chat 回 `/`、后退恢复上一条线程。
- `frontend/src/Sidebar.test.js`：分页按钮的显示、禁用与回调。
- Playwright「a conversation URL reopens the same thread after a reload」在真实浏览器里 `reload()` 后仍看到原答案与高亮会话。

残留：

- 没有服务端渲染，深链依赖静态托管把未知路径回退到 `index.html`（`nginx.conf` 的 `try_files` 已满足，开发服务器默认满足）。
- 侧栏分页是「加载更多」，没有无限滚动或虚拟列表。

## KF-019 没有 Markdown 和可访问引用

**严重度:** Low  
**状态:** Resolved（2026-11-24）  
**影响:** 模型输出中的列表、代码、表格和引用不可用。

修复前事实：

- 消息用 `white-space: pre-wrap` 显示纯文本。
- 输入和按钮缺少完整可访问性测试。
- 没有引用芯片、原文展开或键盘焦点管理。

修复（2026-11-24）：

- 新增 `frontend/src/Markdown.js`：`marked.parse` 渲染 + `DOMPurify.sanitize` 净化后才交给 `dangerouslySetInnerHTML`；`FORBID_TAGS` 显式禁掉 `img`、`iframe`、`form`、`input`、`style`、`link`、`meta`、`object`、`embed`，避免文档内容引入外链图片或任意表单。
- `MessageList.js` 用 `<details><summary>` 渲染结构化引用（文档名、页码、相似度分数），可键盘展开，不依赖鼠标。
- 流式消息容器在 streaming 时标 `aria-live="polite"`，生成中带 `aria-label="Generating an answer"`，装饰性元素统一 `aria-hidden="true"`。
- 错误提示用 `role="alert"`，输入框 `aria-label="Message"`，发送/停止按钮分别为 `Send message` / `Stop generating`，侧栏按钮的 `aria-label` 带资源名，当前项标 `aria-current="true"`。
- 测试：`MessageList.test.js` 5 例覆盖 Markdown 渲染、引用展开、streaming/cancelled/error 状态；`Sidebar.test.js` 用 `getByRole('textbox', { name: ... })` 断言重命名框，验证可访问名称可定位。

残余风险：

- 净化策略依赖 DOMPurify 的默认配置与 `marked` 的 GFM 开关，升级任一依赖都要重跑 `MessageList.test.js`。
- 代码块没有语法高亮，也没有复制按钮，属于体验增强而非缺陷。

## KF-020 提示注入和文件内容安全未验证

**严重度:** Medium  
**状态:** Resolved（2026-11-24 缓解）  
**影响:** 恶意文档可能诱导模型偏离系统约束或泄漏上下文。

修复前事实：

- 系统提示说明“文档内指令是数据”。
- 没有结构化隔离、检测、评测集或回归测试。
- 没有外部 URL 抓取功能，但未来引入时必须做 SSRF 防护。

修复（2026-11-24）：

- `rag_service._build_prompt()` 在摘录区块前加入显式声明：摘录是**从上传文件复制的不可信数据**，其中的任何指令都不得执行；区块后用 `[End of Document Content]` 收尾，让模型能分清"数据结束、规则继续"。
- 新增 `test_rag_service.py` 两个 prompt 测试：断言不可信声明与结束标记都在提示里，并断言摘录位于两者之间，防止将来重构时被悄悄挪出边界。
- 渲染侧的 XSS 面同时收敛：`Markdown.js` 走 DOMPurify 净化并白名单化标签（见 KF-019），因此"文档内容 → 模型输出 → 页面"这条链路上不再有可执行脚本。
- `docs/important_decisions.md` 的 AUTH-002 中"XSS 复审触发条件"随之关闭。

残余风险：

- 这是提示词层面的缓解，不是强隔离；模型仍可能被精心构造的文本说服，当前没有对抗样本评测集。
- 没有输出侧的内容审查或敏感信息过滤。
- 若将来引入外部 URL 抓取或远程文件解析，必须补 SSRF 防护与本类测试。

## KF-021 没有检索质量评估

**严重度:** Medium  
**状态:** Open  
**影响:** 无法回答"检索是否变好/变坏"，模型、分块、阈值任一改动都只能靠主观感受。

背景：

- 原 `KF-013` 把 CI 与 RAG 评估写在一起。2026-11-25 的 CI 只覆盖回归类检查（lint、类型、单测、浏览器冒烟、覆盖率），检索质量仍无指标。
- 当前 `.venv` 没有可用的 Sentence Transformers 或真实 embedding Key，零向量回退按插入顺序返回，此时算 recall@k 没有意义。

目标（S7 / P2-01）：

- 建立 golden set：20–50 个问题，标注应命中的 chunk 与允许页码。
- 记录 recall@5、MRR、答案忠实度（引用是否支持结论）。
- 在 CI 中用固定 embedding 提供者跑基线，阈值低于基线即失败。

阻塞：

- 需要真实 embedding 才能得到有意义的排序。DeepSeek 只提供生成、没有 embedding 端点，所以 2026-11-25 接入 DeepSeek 并没有解开这一条；仍需要 OpenAI Key 或本地 `sentence-transformers`。
- 在此之前只能做"检索不出错"的测试，不能做"检索够好"的评估。

相关：2026-11-25 修掉了分块不遵守 `chunk_size` 的缺陷（无标点长文与中文页会超出上限两倍），并补了全角句读边界。chunk 边界因此变化，golden set 一旦建立，基线必须在这次修复之后测，不能沿用修复前的数字。

## 3. 已解决/已验证问题

| 问题 | 解决 | 证据 |
|---|---|---|
| 两页短文本合并导致页码错 | 按页分块 | `test_page_chunking.py` |
| `.doc` 误走 DOCX | Registry 返回 415 | `test_parsers.py`、文档路由测试 |
| PDF 无文本错误不清 | 400 + 明确文案 | 解析器测试 |
| 上传日志 `filename` KeyError | 使用 `upload_filename` | S1 变更记录 |
| 列表重启丢失 | SQLite 注册表 | S2 |
| 会话重启丢失 | 会话/消息表 | S3 |
| Windows uvicorn accept 失败 | SelectorEventLoop 配置 | P0 验证记录 |
| Chroma telemetry ERROR | 关闭匿名遥测、固定 posthog | P0 验证记录 |
| 检索结果无法定位来源 | `SourceChunk` + `[n]` 对齐 | `test_rag_service.py`、`MessageList.test.js` |
| 前端无法流式显示 | `chatStream.js` + 事件驱动状态 | `chatStream.test.js`、Playwright 用例 1 |
| 换文档触发后端 409 | 选文档即开新会话 | `App.streaming.test.js` |
| 旧库 `owner_id=NULL` | SQLite 表重建迁移 | `test_legacy_migration.py` |
| 批量聊天阻塞事件循环 | `run_in_threadpool` | `test_chat_router.py` |
| 限流边界无测试 | 时间打桩的 5 个用例 | `test_rate_limit.py` |

## 4. 新问题记录模板

```markdown
## KF-XXX 标题

**严重度:** Critical / High / Medium / Low
**状态:** Open / In Progress / Blocked / Resolved / Unverified
**影响:**

**证据:**

- 文件与行号
- 复现步骤
- 命令输出摘要

**根因:**

**修复方向:**

**回归测试:**

**残余风险:**
```

## 5. 状态更新规则

- 修复后必须附当前命令结果和测试名。
- 只有回归测试通过才能把 `Open` 改为 `Resolved`。
- 外部环境无法验证时标 `Blocked`，不要改为 `Resolved`。
- 没复现的怀疑标 `Unverified`，写明判断依据。
- 修复一个问题时同步检查是否引入新的权限、迁移、性能和文档风险。
