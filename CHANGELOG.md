# Changelog

本文件记录仓库中每一次影响代码、配置、接口、部署或项目文档的变更。格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，日期使用 `Asia/Shanghai` 时区。

## [Unreleased]

### Added

- 2026-12-02: [Issue #1 / Spec] 新增统一实现规格 `docs/specs/workspace-v2-spec.md`，合龙 6 张已结案决策单（#2–#7）并拆分为 T1–T7 七张 Vertical Slice 票据（#8、#10–#15）。
- 2026-12-02: [Issue #8 / T1] 完成视觉壳体、全站原生路由与个人中心设置基座（`506fdb3`）：后端 `users` 幂等补列 `token_version`/`preferred_llm_provider`、JWT `ver` 即时吊销、`GET /api/auth/me`、`PATCH /api/auth/preferences`、`POST /api/auth/password`；前端镜像 `tokens.css`、落地 Hallmark `Dose` 暖纸画布与可折叠深松墨侧舱、五模块原生 History 路由、四态基础组件、`AuthPanel` 汉化与不卸载工作台的个人中心设置模态框。
- 2026-12-02: [Issue #10 / T2] 完成知识库分类标签管理、组合筛选与原文件字节流（`bb46451`）：`documents` 幂等补列分类/标签/总结字段，新增 `PATCH /api/documents/{id}`、`POST /api/documents/categories/rename`、`GET /api/documents/{id}/file`（Range 内联 + `?download=1` 附件），升级多维 AND 筛选与 URL 双向同步，重建索引保留已存总结。
- 2026-12-02: [Issue #11 / T3] 完成共享 `DocumentReader` 深模块（`481355d`）：接入 `react-pdf@8.0.2` 异步分包与本地 `.js` Worker，升级 `GET /api/documents/{id}/preview?mode=reader` 无截断全页与 `has_page_numbers`，落地三格式统一顶栏、两级零 XSS 引用高亮、已删源文档快照兜底及深松墨划词浮层与 `selectionActions` 插槽。
- 2026-12-02: [Issue #12 / T4] 完成 AI 对话三栏阅读器协同、四动作划词提问与按轮次模型切换（`6c60243`）：新增 `GET /api/chat/models`、`chat_messages.provider_model` 署名、显式模型不串台、会话作用域不可变、服务端联合搜索与自然日分组、行内 `[n]` 角标联动阅读器及四动作划词提问。
- 2026-12-02: [Issue #13 / T5] 完成 AI 文档总结流式工作台（`df2623a`）：新增 `POST /api/documents/{id}/summary/stream`（零写库、`>40` 分块抽样、离线抽取兜底）、`PUT`/`DELETE /api/documents/{id}/summary`，前端落地 `55:45` 对照总结、划词添加核心洞察、四路脏草稿拦截与纯前端 Markdown 导出。
- 2026-12-02: [Issue #14 / T6] 完成学习测验多题型闭环与看板（`a7460e9`）：新建 `quizzes`/`quiz_attempts` 一对多持久化（删文档 `ON DELETE SET NULL` 保留档案）、三路来源（含新上传两阶段自动接续）、多题型判分（多选漏选 `0.5`）与闭卷防泄题、限时状态机与刷新恢复、四格真实看板、复盘按需展开 `55:45` 阅读器与双模 Markdown 导出。
- 2026-12-02: [Issue #15 / T7] 完成首页枢纽聚合联动（`1120926`）：新增 `GET /api/workspace/overview`，落地首页双栏枢纽、自绘 SVG `Knowledge Health` 圆环（处理中 2s 按需轮询）、最近 5 份文档状态门禁直达、错题巩固（重考满分毕业）与内存一次性交接槽提问；最终门禁 295 backend passed（覆盖率 88.35%）/ 17 suites 187 frontend passed / 生产构建通过。
- 2026-11-08: 初始化根目录项目治理文档：`PROJECT_OVERVIEW.md`、`ARCHITECTURE.md`、`DEVELOPMENT_PLAN.md`、`CHANGELOG.md`、`TODO.md`、`AGENTS.md`。
- 2026-11-09: [P0-01] 将后端、前端、截图、部署文件和启动脚本迁入当前仓库。
- 2026-11-09: [P0-02] 新增 MIT LICENSE、`.gitignore`、PR 模板、Docker ignore 和本地质量检查脚本。
- 2026-11-09: [P0-03] 新增 pydantic-settings 配置模块，覆盖 CORS、模型、存储、分块和检索参数。
- 2026-11-09: [P0-04] 新增统一日志、request-id 中间件、健康检查与错误脱敏路由测试。
- 2026-11-09: [P0-05] 新增前端 API 配置模块、单测和 `frontend/.env.example`。
- 2026-11-09: [P0-07] 新增 `scripts/check.ps1` 和 `scripts/check.sh`。
- 2026-11-19: [P0-03] 新增 `UVICORN_LOOP` 与 `UVICORN_RELOAD` 配置项，事件循环工厂和热重载可配置。
- 2026-11-19: [P0-07] 新增 `.vscode/` 共享开发配置（settings、tasks、launch、extensions），`.gitignore` 放行这四个文件。
- 2026-11-19: [P0-07] 新增 `frontend/.env.development.local`，为本地 `npm start` 提供 API 地址。
- 2026-11-19: [P0-04] 新增日志配置与过滤器单测，覆盖字段默认值、请求格式和无 KeyError 渲染。
- 2026-11-19: [P0-03] 新增 `uvicorn_loop` 校验与 `run_dev_server` 行为单测。
- 2026-11-19: [P0-03] 新增 `CHROMA_ANONYMIZED_TELEMETRY` 配置项，默认关闭向量库遥测。
- 2026-11-19: [P0-08] 新增 `scripts/make_sample_docs.py`，一键生成两页 PDF 与 DOCX 样本文档；输出目录 `backend/samples/` 已加入 `.gitignore`。
- 2026-11-19: [P0-08] 新增 `backend/tests/test_document_processor.py`，覆盖向量库客户端路径、遥测开关与非法后缀失败路径。
- 2026-11-19: 新增 `.gitattributes`，统一仓库内换行符，保障 `.sh` 在 Windows 检出后仍可在容器内执行。
- 2026-11-07: 新增二次开发详细方案 `REDEVELOPMENT_PLAN.md`。
- 2026-11-07: 完成 `ai-document-chatbot-main` 的只读基线评估，识别架构、RAG、安全、部署和文档一致性问题。
- 2026-11-22: [ADR-001] 新增 `docs/adr/ADR-001-vector-store-and-retrieval-stack.md`，记录向量库与检索栈选型：保留嵌入式 ChromaDB 并显式配置 cosine，业务层只依赖 `VectorStore`/`Retriever` 协议，不引入 LangChain 与 FAISS；含备选方案对比、复审触发条件与回退路径。
- 2026-11-22: [PLAN] `DEVELOPMENT_PLAN.md` 新增 1.3 双模板融合方案与借鉴决策、1.4 ADR 交付清单、5.1 Phase 1 实现约定、6.1 引用与流式协议约定、20 新增依赖登记，并新增任务 P4-05（分级自评与上手文档）。
- 2026-11-22: [PLAN] `ARCHITECTURE.md` 新增 3.2 双模板融合方案：11 项能力维度的来源对照、融合边界与融合后的后端模块划分。
- 2026-11-22: [P1-01] 新增 `backend/app/parsers/`：`Parser` 协议、`PageText`/`ParsedDocument`、`PdfParser`、`DocxParser`、`ParserRegistry`，以及 `UnsupportedDocumentError`/`LegacyFormatError`/`CorruptDocumentError`/`EmptyDocumentError` 四类可映射错误。
- 2026-11-22: [P1-02] 新增 `backend/app/chunking/page_chunker.py`：按页切分，chunk 不跨页，`chunk_index` 文档内全局递增，页码直接继承解析结果。
- 2026-11-22: [P1-01/P1-02] 新增 `backend/tests/conftest.py`（真实 PDF/DOCX 工厂）与 `test_parsers.py`、`test_page_chunking.py`；`test_document_processor.py` 增加页码与 DOCX 无页码的端到端断言。
- 2026-11-22: [P1-03] 新增 [ADR-004](docs/adr/ADR-004-document-conversation-data-model.md)，确定 SQLAlchemy 关系模型、文档三态、UTC 时间戳、级联边界与迁移触发条件。
- 2026-11-22: [P1-03] 新增 `backend/app/db/` 与 `backend/app/services/document_service.py`：SQLAlchemy 文档表、`processing/ready/failed` 状态机、分页列表、删除级联和失败原因持久化。
- 2026-11-22: [P1-03] 新增 `GET /api/documents`、`GET/DELETE /api/documents/{id}`、`POST /api/documents/{id}/reindex`；`GET /api/documents/list` 转为 deprecated 兼容别名。
- 2026-11-22: [P1-03] 新增数据库与文档服务测试，覆盖上传注册、分页、删除级联、reindex 幂等、文件缺失、404、解析失败和意外索引异常。
- 2026-11-22: [P1-03] `backend/.env.example`、根 `.env.example`、Dockerfile、Compose 和忽略规则加入 `DATABASE_PATH/DATABASE_URL` 与 `backend/data/` 持久化/隔离配置。
- 2026-11-22: [P1-04] 新增 `Conversation` 与 `ChatMessage` ORM 模型、`ConversationService`、会话/消息级联关系，并在 SQLite 连接上启用 `PRAGMA foreign_keys=ON`。
- 2026-11-22: [P1-04] 新增 `GET /api/chat/{conversation_id}`；旧 `GET /api/chat/conversation/{id}` 保留为 deprecated 兼容接口。
- 2026-11-22: [P1-04] 新增 `CHAT_HISTORY_LIMIT` 配置，默认加载最近 20 条持久化消息用于问答上下文。
- 2026-11-22: [P1-04] 新增会话服务与聊天路由测试，覆盖标题、消息顺序、重启恢复、404、跨文档切换、级联删除和 RAG 失败回滚。
- 2026-11-23: [P4-06] 新增跨 Agent 共享知识库：`docs/project_overview.md`、`docs/architecture.md`、`docs/development_log.md`、`docs/current_progress.md`、`docs/known_issues.md`、`docs/important_decisions.md`，以及 WorkBuddy 入口 `CODEBUDDY.md`。
- 2026-11-23: [P4-06] 扩展现有 `AGENTS.md`，增加跨 Agent 阅读顺序、事实状态标记、知识库维护和交接规则；保留原有工程规范。
- 2026-11-23: [KF-001] 新增 `chunk_scope()`、`DocumentProcessor.list_chunks()`、`backend/tests/test_vector_isolation.py`（真实 ChromaDB 双租户）与 `scripts/migrate_chunk_ownership.py`（默认只读，`--backfill`/`--delete-orphans` 显式执行）。
- 2026-11-24: [P2-04] 新增 `SourceChunk` 响应模型与 `RetrievedChunk` 检索结果；检索命中不再丢失 `filename`、`page_number`、`chunk_index` 与距离。
- 2026-11-24: [P2-04] 新增 `SOURCE_SNIPPET_CHARS` 配置（默认 280），控制引用片段截断长度。
- 2026-11-24: [P2-04] 前端新增引用芯片：显示文档名、页码与片段，使用 `<details>` 支持键盘展开。
- 2026-11-24: [P2-06] 新增 `docs/adr/ADR-003-streaming-answer-protocol.md`，定稿 SSE 事件序列、错误码、断开与持久化策略、线程模型与非目标。
- 2026-11-24: [P2-06] 新增 `POST /api/chat/stream`：`text/event-stream` 流式回答，事件为 `start`、`sources`、`token`、`error`、`close`，复用 `POST /api/chat/` 的鉴权、归属校验与 409 规则。
- 2026-11-24: [P2-06] 新增 `backend/app/models/events.py`：五个 Pydantic 事件模型与 `to_sse()` 帧序列化，事件体可脱离服务器单测。
- 2026-11-24: [P2-06] `RAGService` 拆出 `retrieve()`、`build_sources()`、`stream_answer()`：批量与流式共用检索、prompt 与引用编号；provider 仅在首 token 前允许回退。
- 2026-11-24: [P2-06] 新增 `backend/tests/test_stream_events.py` 与 `test_chat_stream_router.py`，覆盖事件序列、引用一致性、落库内容、中途失败与 401/404。
- 2026-11-24: [P1-06] 新增 `frontend/src/auth.js`：Token 读写、会话订阅、Bearer 请求头注入与 401 自动失效。
- 2026-11-24: [P1-06] 新增 `frontend/src/AuthPanel.js` 登录/注册表单，含客户端校验、可访问的错误提示与切换模式。
- 2026-11-24: [P1-06] 新增 `frontend/src/auth.test.js` 与 `App.test.js`：Token 持久化、请求头注入、401 失效、错误文案与登录/工作区两条渲染分支。
- 2026-11-24: [P3-02] 新增 `frontend/src/chatStream.js`：`fetch` + `ReadableStream` 消费 `POST /api/chat/stream`，含 ADR-003 帧解析、401 会话清理与 `AbortSignal` 取消。
- 2026-11-24: [P3-02] 新增 `frontend/src/Markdown.js`：`marked` 渲染 + DOMPurify 净化，禁用 `img`/`iframe`/`style`/`script` 后再插入 DOM。
- 2026-11-24: [P3-03] 新增 `frontend/src/Sidebar.js`：文档列表（状态点、失败原因、删除、重建索引）与会话列表（选择、重命名、删除），键盘可用。
- 2026-11-24: [P3-03] 新增 `frontend/src/MessageList.js` 与 `Composer.js`：Markdown 答案、引用芯片、生成中/已取消/失败状态、重试与停止生成。
- 2026-11-24: [P3-04] 新增 `GET /api/chat/`（分页会话列表，含消息数与文档名）、`PATCH /api/chat/{id}`（重命名）、`DELETE /api/chat/{id}`。
- 2026-11-24: [P3-04] `ConversationService` 新增 `list_conversations()`、`rename_conversation()`、`delete_conversation()`，全部按 `owner_id` 过滤。
- 2026-11-24: [KF-004] 新增 `backend/app/db/legacy_migration.py` 与 `scripts/migrate_s2_s3_database.py`：只读报告、备份、事务内重建 `documents`/`conversations`、回填 `owner_id`、`PRAGMA foreign_key_check` 校验。
- 2026-11-24: [P3-06] 新增 `chatStream.test.js`、`Sidebar.test.js`、`MessageList.test.js`、`App.streaming.test.js` 与 `setupTests.js`（jest-dom、TextEncoder 垫片）。
- 2026-11-24: [KF-010] 新增 `backend/tests/test_rate_limit.py`：窗口上限、剩余等待、窗口恢复、按 key 隔离、429 + `Retry-After`。
- 2026-11-24: [P3-06] 新增 `frontend/playwright.config.js` 与 `frontend/tests/e2e/chat-pipeline.spec.js`：3 例浏览器冒烟，`page.route('**/api/**')` 打桩后端。配置自动探测本机 Edge → Chrome，找不到才用 Playwright 自带 Chromium；`E2E_CHANNEL=msedge|chrome|bundled` 可覆盖。
- 2026-11-24: [P0-07] `scripts/check.ps1` 新增 `-RunE2E` 开关，默认不跑浏览器测试，避免无浏览器环境下整条门禁失败。
- 2026-11-25: [tooling] 新增 `scripts/check.cmd`：以 `-ExecutionPolicy Bypass`（仅该进程）调用 `check.ps1`，解决 Windows 默认执行策略下任何 `.ps1` 都跑不起来的问题；开关与 `.ps1` 一致。
- 2026-11-25: [KF-006] 新增 `docs/adr/ADR-005-background-indexing.md` 与 `backend/app/services/index_queue.py`：进程内线程池（`INDEX_WORKERS`，默认 2）、按 `document_id` 去重、独立 session、`shutdown` 拒绝新任务。
- 2026-11-25: [KF-006] 新增 `reconcile_interrupted_documents()` 与 `main.py` 的 lifespan：启动时把上一个进程遗留的 `processing` 行标成 `failed`，避免无限轮询。
- 2026-11-25: [KF-006] 新增 `backend/tests/test_index_queue.py`（6 例）与文档路由的异步语义用例（202 + `processing`、索引中重建 409、队列关闭 503）。
- 2026-11-25: [KF-018] 新增 `frontend/src/routing.js`：`/chat/{id}?doc={document_id}` 的解析、构造与 history 写入。
- 2026-11-25: [KF-018] 新增 `frontend/src/routing.test.js`（6 例）与 `App.routing.test.js`（5 例）：深链恢复、404 清 URL、地址栏同步、New Chat、后退恢复。
- 2026-11-25: [KF-018] 侧栏文档与会话列表支持「加载更多」（`hasMore*` + `loadingMore`），并新增 4 例 `Sidebar.test.js`。
- 2026-11-25: [KF-018] 新增 `frontend/src/App.upload.test.js`（2 例）：上传后轮询到 `ready`、索引中禁用输入框、失败原因可见。
- 2026-11-25: [KF-013] 新增 `.github/workflows/ci.yml`：backend（Python 3.11/3.13 矩阵，Ruff + mypy + pytest 覆盖率 85%）、frontend（Node 18，lint + Jest + build）、e2e（Chromium + 5 例冒烟，失败上传产物）。
- 2026-11-25: [KF-006] `backend/.env.example` 新增 `INDEX_WORKERS`。
- 2026-11-25: [LLM-001] 新增 DeepSeek 生成 provider：复用 `openai` SDK + `DEEPSEEK_BASE_URL`，不新增依赖；新增 `DEEPSEEK_API_KEY`、`DEEPSEEK_BASE_URL`、`DEEPSEEK_CHAT_MODEL`、`LLM_PROVIDER_ORDER` 配置项。`.env.example` 只留空键名，真实密钥仅写入被忽略的 `backend/.env`。
- 2026-11-25: [LLM-001] 新增 `scripts/smoke_deepseek.py`：真实 uvicorn + 真实上传 + 批量/流式问答 + 多轮历史的端到端冒烟（23 项断言）。无 provider Key 时自动跳过，数据全部落在 `.pytest_tmp`，不碰开发库。
- 2026-11-25: [LLM-001] 新增 14 例单测：`test_config.py`（6 例：默认顺序、归一化去重、拼错 provider 报错、空值即离线、SecretStr 掩码、默认端点）与 `test_rag_service.py`（8 例：provider 顺序、失败回退、无 Key 不建客户端、`reasoning_content` 丢弃、中途失败上抛）。
- 2026-11-25: [docs] 新增 `docs/backlog.md`：按 8 个模块盘点 32 项能力的完成度（P0 6 / P1 13 / P2 6 / 已闭环 7），每条标注缺口、影响范围、优先级与判断依据（代码位置、测试结果、文档条目或实测命令），并列出无法确认的部分与建议执行顺序。
- 2026-12-01: [tooling] 完成 `mattpocock/skills` 工程技能配置：在 `AGENTS.md` 新增 `## Agent skills` 索引，新增 `docs/agents/issue-tracker.md`、`docs/agents/triage-labels.md` 与 `docs/agents/domain.md`，并在 GitHub 远端仓库同步 5 个标准 Triage 标签。
- 2026-12-01: [docs] 新增根目录领域词汇表 `GLOSSARY.md`：统一定义工作空间与知识管理、智能阅读/问答/总结、学习与自测三大板块的 12 个核心领域术语及禁用同义词。
- 2026-12-01: [design] 新增 Hallmark 锁定设计系统规范 `design.md` 与根设计令牌真源 `tokens.css`：确立 Dose 明亮暖纸面 + 深松墨内嵌导航栏 + 双栏对照阅读器的工作台视觉体系与色彩/字体/间距令牌。
- 2026-12-02: [docs] 在 `GLOSSARY.md` 收紧 `Citation（引用）`、`Key Insight（核心洞察）`、`Document Reader（文档阅读器）` 与 `Quiz（测验）` 的领域关系定义（明确核心洞察附带页码引用、文档阅读器支撑对话/总结及已交卷测验解析对照溯源，并明确测验题卷覆盖全知识库、单文档或自定义文本三类来源）。

### Changed

- 2026-11-25: [frontend] 新增 `frontend/src/paging.js`：分页统一按页数拉取（文档 20/页、会话 30/页，最多 10 页），刷新与"加载更多"共用同一实现并单点去重；`data.js` 导出保持不变。
- 2026-11-25: [frontend] `App.js` 的分页状态由"列表长度"改为"已加载页数"，并用 ref 丢弃过期的刷新结果，避免与"加载更多"互相覆盖；切号/登录时重置分页与轮询计数。
- 2026-11-25: [frontend] `authErrorMessage` 改为在 `apiErrorMessage` 之上只覆盖 401/409/422/429/503 五条鉴权文案，删掉约 30 行重复映射；用户可见文案不变。
- 2026-11-25: [frontend] `MessageList` 新增 `loading` 属性，`App` 在深链恢复时先置 `loadingConversation` 再发起请求。
- 2026-11-25: [documents] 上传格式改为一张 `UPLOAD_FORMATS` 表（MIME 白名单 + magic bytes），新增格式只需改一处。
- 2026-11-25: [LLM-001] `RAGService` 的 provider 顺序从硬编码改为按 `LLM_PROVIDER_ORDER` 分派（`_batch_generators` / `_stream_providers`），批量与流式共用同一顺序；DeepSeek 客户端独立于 `DocumentProcessor.openai_client`，避免 embedding 调用打到没有 embedding 端点的服务。
- 2026-11-25: [tooling] `scripts/check.ps1` 的 `$ErrorActionPreference` 由 `Stop` 改为 `Continue`，改用退出码判定。原设置在调用方重定向（`.\check.ps1 2>&1 | tee`）时会把原生程序的 stderr（Browserslist、punycode 提示）当作错误记录抛出 `NativeCommandError`，让一次本来成功的构建中断。
- 2026-11-25: [tooling] `scripts/check.ps1` 与 `check.sh` 支持 `PYTEST_BASETEMP` 直通 `--basetemp`，用于默认临时目录不可用的机器；不设置时保持 pytest 默认行为。
- 2026-11-25: [KF-006] `POST /api/documents/upload` 与 `POST /api/documents/{id}/reindex` 改为返回 **202**：请求内只做校验、落盘、入队，解析与 embedding 在 `IndexQueue` 执行；`UploadResponse` 新增 `status` 字段。
- 2026-11-25: [KF-006] 解析失败不再返回 422/400，而是把文档标成 `failed` 并写 `error_message`；损坏文件的半成品不再被删除，用户可在侧栏看到原因后删除或重传。
- 2026-11-25: [KF-006] `DocumentService.reindex_document()` 拆为 `begin_reindex()`（清 chunk + 置 `processing`）与队列任务，索引中重复重建返回 409。
- 2026-11-25: [KF-006] 前端上传后轮询文档状态（1.5 秒一次，上限 120 次），索引期间把输入框换成 `Indexing this document…`；侧栏失败行显示具体原因。
- 2026-11-25: [KF-018] 打开会话与 New Chat 写入地址栏（`pushState`），流式新建会话用 `replaceState`；刷新、书签、前进后退都恢复同一条线程。
- 2026-11-25: [KF-013] `scripts/check.ps1` / `check.sh` 的 pytest 增加 `--cov=app --cov-report=term-missing --cov-fail-under=85`，与 CI 完全一致。
- 2026-11-25: [tooling] `check.sh` 新增 `RUN_E2E=1`，与 `check.ps1 -RunE2E` 对齐。
- 2026-11-25: [tooling] `pyproject.toml` 固定 `cache_dir = ".pytest_tmp/cache"`，避开仓库根 `.pytest_cache` 被写保护时的 WinError 5 与汇总行丢失；不固定 `--basetemp`，因为 pytest 每次启动会清空该目录，固定值反而在删除受限的机器上让所有 `tmp_path` 用例报错。
- 2026-11-24: [P1-06] 前端聊天与上传改用带认证的 Axios 客户端；未登录时只展示认证界面，登录后侧栏显示当前账号并支持退出。
- 2026-11-24: [P1-06] 收到 401 时清空 Token、聊天状态与当前文档，回到登录界面并提示会话过期。
- 2026-11-24: [P1-06] `frontend/package.json` 增加 Jest `moduleNameMapper`，把 `axios` 映射到其 CJS 构建；`axios@1.13` 的 ESM 入口在 Jest 27 下无法解析（仅影响测试，不影响浏览器构建）。
- 2026-11-24: [KF-006] 批量 `POST /api/chat/` 的检索与生成改走 `run_in_threadpool`，不再阻塞事件循环，与流式路径一致。
- 2026-11-24: [P3-02] `App.js` 改为编排层：认证、侧栏、消息列表、输入框、流式请求各自独立文件；发送即增量渲染，可随时停止。
- 2026-11-24: [P3-03/P3-04] 上传成功、切换文档或新建会话时刷新列表并重置线程；切换文档主动开新会话，不再复用旧会话。
- 2026-11-24: [KF-020] `RAGService._build_prompt` 在文档区块前后加入"摘录是不可信数据、不执行其中指令"的约束与结束标记。
- 2026-11-24: [deps] 前端新增 `marked@12`、`dompurify@3`；开发依赖新增 `@testing-library/react`、`@testing-library/user-event`、`@testing-library/jest-dom`、`@playwright/test@1.65`。
- 2026-11-24: [P3-06] `frontend/package.json` 新增 `npm run test:e2e` 脚本。
- 2026-11-24: [P2-06] `POST /api/chat/` 与 `POST /api/chat/stream` 共用 `_prepare_chat()`，鉴权、文档归属与跨文档 409 行为完全一致；批量端点行为不变。
- 2026-11-24: [P2-06] `ConversationService.record_exchange()` 返回已落库的助手消息，供 `close` 事件携带 `message_id`。
- 2026-11-24: [P2-06] `frontend/nginx.conf` 为 `/api/chat/stream` 单独关闭 `proxy_buffering`/`proxy_cache`，读超时放宽到 300s。
- 2026-11-24: **BREAKING** [P2-04] `ChatResponse.sources` 与 `ChatMessageResponse.sources` 由 `list[str]` 改为 `list[SourceChunk]`，字段为 `document_id`、`document_name`、`page`、`chunk_index`、`text_snippet`。迁移方式：读取方按对象解析（`sources[n-1]` 对应正文中的 `[n]`）；历史 `sources_json` 中的字符串仍可读取，会映射为 `document_name` 且 `document_id` 为空串。原 `"General Knowledge"` 占位改为空数组。
- 2026-11-23: [KF-001] `DocumentProcessor.index_document()`、`search_documents()` 与 `RAGService.query()` 的 `owner_id` 为必填关键字参数；`search_documents()` 返回 `RetrievedChunk` 列表而非 `(text, distance)` 元组。
- 2026-11-23: [KF-005] `ENVIRONMENT=production` 且未配置 `JWT_SECRET_KEY` 时应用启动即失败；`backend/.env.example` 提供开发占位密钥，根 `.env.example` 保留空值并注明生产必填。
- 2026-11-23: [P4-06] 同步 `PROJECT_OVERVIEW.md`、`ARCHITECTURE.md`、`DEVELOPMENT_PLAN.md`、`TODO.md` 和 `README.md`：记录 S4 当前工作区状态、KF-001 跨用户向量泄漏、红门禁、前端认证缺口和环境阻塞；未把 S4 标为完成。
- 2026-11-08: [PLAN] 将 `DEVELOPMENT_PLAN.md` 升级为 v1.1，补充企业开发工作流、六周交付物、4 周止损线、求职证据矩阵、量化验收指标和范围控制策略。
- 2026-11-09: [P0-03] 后端模型名、温度、检索数量、阈值、分块参数、上传目录和 Chroma 路径改为配置驱动。
- 2026-11-09: [P0-04] `DocumentProcessor` 和 `RAGService` 改为惰性初始化，导入应用不再立即创建向量库或模型客户端。
- 2026-11-09: [P0-03] embedding 与 OpenAI 客户端初始化失败时记录日志并降级，不再直接中断文档上传。
- 2026-11-09: [P0-05] 前端请求改用 `apiUrl()`；Nginx 增加 `/api` 到 `backend:8000` 的反向代理。
- 2026-11-09: [P0-06] Docker Compose 改用根 `.env`、固定容器内目录、服务健康依赖，并重写启动/部署脚本。
- 2026-11-09: 更新 README、项目总览、架构文档、开发计划和 TODO 的当前状态。
- 2026-11-19: [P0-04] 请求日志改用独立 formatter，输出 method、path、status_code 和 duration_ms；停用重复的 uvicorn access 日志，`uvicorn.run` 传 `log_config=None`。
- 2026-11-19: [P0-04] `app/main.py` 延迟导入 uvicorn，测试收集不再依赖 ASGI 服务器。
- 2026-11-19: [P0-06] 后端镜像 CMD 改为 `python -m app.main`，使 HOST、PORT、LOG_LEVEL 和 UVICORN_LOOP 在容器内生效。
- 2026-11-19: [P0-07] pyproject 补充 ruff `src` 与 isort first-party 配置，修正 `app` 包导入排序。
- 2026-11-21: [P0-07] `.vscode/launch.json` 新增 `Frontend: Dev Server (npm)` 配置，`Full Stack: Backend + Frontend` 组合改为后端调试加 npm 开发服务器，不再附加浏览器，规避浏览器已在运行时 `无法附加到浏览器` 的启动失败；`Frontend: Edge` / `Frontend: Chrome` 保留为可选的浏览器调试配置。README 的 VS Code 表格同步更新。
- 2026-11-19: [P0-05] 前端本地 API 地址从 `frontend/.env` 改为 `frontend/.env.development.local`，不再影响 Jest 与生产构建。
- 2026-11-19: 更新 README（VS Code 运行方式、配置表、已知限制）、ARCHITECTURE、DEVELOPMENT_PLAN 和 TODO。
- 2026-11-19: [P0-07] pyproject 为 numpy、chromadb、openai 等第三方包设置 mypy `follow_imports = "skip"`，项目仍按 Python 3.11 检查自身代码。
- 2026-11-19: [P0-08] 安装 chromadb、pymupdf、python-docx、openai、google-generativeai 与 requests，文档主链路可本地运行。
- 2026-11-22: [PLAN] `DEVELOPMENT_PLAN.md` 升级为 v1.2：P1-01 至 P1-06、P2-04、P2-06 的验收标准改为可检验的具体设计；进度快照回填 2026-11-19 的实测结果（容器部署改为 Blocked，新增“参考模板对照 Done”）；19 节改为 S1 至 S7 切片执行顺序。
- 2026-11-22: [PLAN] 里程碑重新基线：P0 实测比原计划晚约一周，M0 至 M4 整体顺延 7 天（M0 2026-11-23、M1 2026-11-30、M2 2026-12-07、M3 2026-12-14、M4 2026-12-27），四周止损线移到 2026-12-21，不压缩测试与评估环节。
- 2026-11-22: [PLAN] `ARCHITECTURE.md` 9 节由“待补充的 ADR”改为 ADR 索引表，ADR-001 标记为 Accepted。
- 2026-11-22: [PLAN] `TODO.md` 重排为“现在就开始（S1 至 S7）+ 阻塞项挂起”，并调整 Phase 1 入口条件：Docker 与 Key 阻塞时采用“阻塞项挂起 + 主线继续”，M0 允许以书面豁免结项。
- 2026-11-22: [PLAN] 完成 `pdf-chat-main` 模板只读架构分析（分析于 2026-11-21 完成），模板源码未进入仓库；借鉴项均映射到任务 ID，不采纳项及理由记录在 `DEVELOPMENT_PLAN.md` 1.3 与 ADR-001。
- 2026-11-22: [P1-01] `DocumentProcessor.process_document` 改为“注册表解析 → 页级分块 → 向量写入”，删除 `extract_text_from_pdf`、`extract_text_from_docx`、`recursive_chunk_text` 与 `_page_number_for_chunk`。
- 2026-11-22: [P1-01] 上传路由的扩展名白名单改为解析器注册表：`.doc` 返回 415 且不落盘，未知后缀返回 400，损坏文件 422，无文本 400，失败上传一律清理磁盘文件。
- 2026-11-22: [P1-01] PDF 解析收敛为 PyMuPDF 单一后端（`import pymupdf`），删除未安装的 PyPDF2 分支；`scripts/make_sample_docs.py` 同步改用 `pymupdf`，pyproject 的 mypy 覆盖从 `fitz.*` 改为 `pymupdf.*`。
- 2026-11-22: [P1-03] `DocumentProcessor` 新增调用方传入 `document_id` 的索引入口与向量 chunk 删除入口；上传先创建 `processing` 记录，成功后写页数、块数并切为 `ready`。
- 2026-11-22: [P1-03] 文档列表改为数据库分页查询，`total` 表示全量记录数，支持 `page` 与 `page_size`，默认 `1/20`，最大页大小 `100`。
- 2026-11-22: [P1-03] 后端配置新增 `DATABASE_PATH` 与可选 `DATABASE_URL`，默认数据库为 `backend/data/knowflow.db`。
- 2026-11-22: [P1-03] README、架构、开发计划、TODO 与项目总览同步文档注册表和依赖配置变化。
- 2026-11-22: [P1-04] `routers/chat.py` 删除模块级内存字典；首条消息创建数据库会话，问答成功后原子写入用户与助手消息。
- 2026-11-22: [P1-04] 会话响应升级为 `id/document_id/title/messages/created_at/updated_at`，消息包含稳定 ID、来源与时间戳。

### Fixed

- 2026-11-25: [chunking] 修复分块不遵守 `chunk_size`：无标点长文（表格转储、中文页）会产出两倍于上限的块，导致 embedding 被截断；分块末尾增加硬切兜底，保证每块不超过 `chunk_size`。
- 2026-11-25: [chunking] 分句边界加入全角 `。！？；`；此前只认 `.!?` + 空格，中文页面等于不做分句。
- 2026-11-25: [documents] 修复删除与后台索引的竞态：索引中删除文档返回 409，索引任务收尾时重新确认行仍存在，否则清掉刚写入的向量，避免留下孤儿 chunk 被检索命中。
- 2026-11-25: [index_queue] 修复 `shutdown()` 后被 `cancel_futures` 取消的任务仍留在 `_pending`，导致 `wait_for_idle()` 永远等不到空闲。
- 2026-11-25: [frontend] 修复侧栏加载超过 100 条文档后，任何刷新都会把列表截断到 100 条的问题；分页改为按已加载页数重拉，刷新与"加载更多"共用 `paging.js`。
- 2026-11-25: [frontend] 修复打开会话与深链恢复时先闪现"Upload a document and ask questions about it"的问题，改为显示"Loading conversation…"。
- 2026-11-25: [documents] 上传媒体类型校验改用 `UPLOAD_FORMATS` 单表查询，新增解析格式漏配 content type 时返回 415 而不是 500。
- 2026-11-25: [docs] 修正 `db/models.py` 中"后台任务尚未建模，S5 到来"的过期描述；`rag_service._filter_results` 的阈值注释由已关闭的 KF-006 改为 KF-007。
- 2026-11-25: [docs] 修正一批与代码相反的事实描述：`DEVELOPMENT_PLAN.md` 的 P1-01 验收（损坏文件 422 → 202 + 文档 `failed`）、5.1 的实现约定与 §19 的"S4 当前为 In Progress / P1-06 不得标 Done"；`CODEBUDDY.md` §9 补 `UVICORN_LOOP`；`AGENTS.md` 交接快照由"S4 未提交工作区"改为 S1–S5 已入库并附质量基线；`ARCHITECTURE.md` 的 `jobs` 表数据流、2.9"未验收"、§9 的 ADR-005"待写"、缺失的 `Index Queue`；`docs/architecture.md` 头部仍以 `b9aa0cb` 未提交工作区为基线。
- 2026-11-24: [KF-011] 换文档后前端主动开启新会话，不再触发后端 409；`.doc` 仍在前端被拒。
- 2026-11-24: [P3-02] 取消生成时若尚未产出任何文本，提示改为"在文本到达前已停止"，不再声称已保存部分答案。
- 2026-11-24: [KF-011] 前端上传只接受 `.pdf`/`.docx`，与后端 415 规则一致，不再先放行 `.doc` 再由后端拒绝。
- 2026-11-24: [P2-04] 修复检索结果无法定位来源的问题；`[n]` 与 `sources` 同源生成，重复 chunk 去重后再编号，DOCX 缺页码保持 `null`。
- 2026-11-24: [P2-04] 修复历史会话 `sources_json` 只含字符串时无法构造结构化引用的问题，读取时兼容映射。
- 2026-11-23: [KF-003] 修复 `routers/chat.py` 与 `tests/test_chat_router.py` 的导入排序；修复两个因 `user`/`owner_id` 参数未同步而失败的用例，重启场景改为重开会话取回同一用户。
- 2026-11-23: [KF-001] 删除 `RAGService._filter_results` 中不可达的 generic query 分支（`results` 非空必然提前返回），并移除随之失效的 `STOP_WORDS`；修正 `docs/known_issues.md` 对该分支的误判。
- 2026-11-23: [docs] 修正 `db/models.py` 顶部 docstring 中“Users 尚未实现”的过期描述。
- 2026-11-09: [P0-03] 修复 `ChatResponse.sources` 可变默认值，改用 `Field(default_factory=list)`。
- 2026-11-09: [P0-04] 移除后端核心链路的 `print`、裸 `except` 和客户端异常详情泄露。
- 2026-11-09: [P0-03] 修复上传目录依赖进程工作目录的问题，改用配置路径。
- 2026-11-09: [P0-03] 修复缺少 ChromaDB 时模块导入即失败的问题。
- 2026-11-19: [P0-03] 移除 7 处因 `ignore_missing_imports` 而失效的 `type: ignore`，mypy 不再报 unused-ignore。
- 2026-11-19: [P0-03] 修复 ruff UP017：`datetime.now(timezone.utc)` 改为 `datetime.now(UTC)`。
- 2026-11-19: [P0-04] 修复状态码和耗时只写入 `extra` 而未出现在日志输出的问题。
- 2026-11-19: [P0-05] 修复前端配置单测受环境变量影响而不稳定，改为按用例重载模块并恢复 env。
- 2026-11-19: [P0-07] 修复 mypy 因 numpy 存根使用 3.12+ `type` 语法而中断检查的问题。
- 2026-11-19: [P0-08] 修复每次向量库操作都输出 `Failed to send telemetry event` 的 ERROR：chromadb 0.6.x 以位置参数调用 `posthog.capture`，posthog 8 已移除该签名，requirements 固定 `posthog>=2.4,<4`。
- 2026-11-22: [P1-02] 修复两页短文本合并为单 chunk 后只记录首页页码的缺陷；chunk 现在严格归属单一页，页码由解析器提供。
- 2026-11-22: [P1-02] PDF 每页尾部换行与页脚短页码行不再进入 chunk 文本，避免污染 embedding 与引用片段。
- 2026-11-22: [P1-01] 修复上传失败日志使用 `extra={"filename": ...}` 与 `LogRecord.filename` 冲突导致的 `KeyError`，统一改为 `upload_filename`。
- 2026-11-22: [P1-03] 修复上传或索引失败后只返回错误、数据库无记录的问题；失败记录保留 `failed` 状态与 `error_message`，磁盘半成品文件仍会清理。
- 2026-11-22: [P1-03] 修复文档列表无法在服务重启后恢复的问题；文档元数据现持久化到 SQLite，Chroma 仍单独保存向量。
- 2026-11-22: [P1-04] 修复聊天记录服务重启即丢失的问题；会话与消息现持久化到关系数据库。
- 2026-11-22: [P1-04] 修复同一事务内用户/助手消息时间戳相同导致重载顺序不稳定的问题，助手消息使用微秒级后序时间。
- 2026-11-22: [P1-04] 修复同一会话可在不同文档之间串用历史的问题；文档归属不一致返回 409，新会话在 RAG 失败时回滚。

### Removed

- 暂无。

### Security

- 2026-11-24: [P3-02/KF-020] 模型答案先经 `marked` 渲染再交 DOMPurify 净化：移除 script/iframe/style/事件处理器/远程图片后才写入 DOM；AUTH-002 的"渲染 Markdown 前必须净化"复审条件由此关闭。
- 2026-11-24: [P1-06] 访问令牌存于 `localStorage`（`knowflow.access_token`），刷新后可恢复会话；代价是 XSS 可读取令牌。未改用 HttpOnly Cookie 的原因与复审条件见 `docs/important_decisions.md` 的 AUTH-002。
- 2026-11-09: [P1-06 部分] 上传文件名使用 basename 归一化，磁盘文件名改为 UUID，避免直接拼接用户文件名。
- 2026-11-09: [P1-06 部分] 上传写入过程执行 `MAX_UPLOAD_SIZE_MB` 限制，超限返回 413 并清理部分文件。
- 2026-11-09: [P0-04] 聊天与文档处理异常只返回通用错误，详细异常仅写服务端日志。
- 待完成：MIME、内容嗅探、认证、授权和限流仍属于 P1-06。
- 2026-11-19: [P0-08] 默认关闭 ChromaDB 匿名遥测，避免文档类业务数据相关的使用事件外发。
- 2026-11-22: [P1-03] `backend/data/` 加入 Git 与 Docker 忽略规则，SQLite 运行数据不会进入镜像或版本库；容器通过独立卷持久化。

### Verification

- 2026-11-09: `python -m compileall -q backend/app backend/tests` 通过。
- 2026-11-09: 静态扫描确认后端核心代码无 `print`、裸 `except`、`Path("uploads")`，前端源码无 `localhost:8000`。
- 2026-11-09: pytest、Ruff、mypy 与前端命令因依赖缺失未能执行。
- 2026-11-09: `docker --version` 执行失败：当前机器未安装 Docker，Compose 启动链未验证。
- 2026-11-19: 后端门禁实测通过：`ruff check backend` 无告警、`mypy backend/app` 14 个文件无错、`pytest` 23 passed。
- 2026-11-19: 前端门禁实测通过：`npm run lint` 退出码 0、`npm test -- --watchAll=false` 5 passed、`npm run build` Compiled successfully。
- 2026-11-19: `python -m app.main` 实测启动；`GET /api/health` 返回 200 并带 `X-Request-ID`；`GET /` 返回 200；未知路径返回 404 通用 detail。
- 2026-11-19: 实测 `.txt` 上传返回 400 与可读提示；缺少向量库时 `POST /api/chat/` 返回 500 且响应体为通用文案，完整堆栈仅写服务端日志。
- 2026-11-19: 实测请求日志包含 request-id、method、path、状态码和毫秒耗时；停用 uvicorn access 日志后无重复行。
- 2026-11-19: 定位到本机 uvicorn 默认 ProactorEventLoop 无法 accept（`WinError 10014`），标准库阻塞 accept 与 SelectorEventLoop 均正常；已改为可配置回退。
- 2026-11-19: `npm ci` 使用默认 registry 在本机卡死（35 分钟无进展），改用 `registry.npmmirror.com` 后 31 秒完成 1304 个包安装。
- 2026-11-19: Docker 仍未安装，`docker compose config` 与 Nginx `/api` 代理未验证。
- 2026-11-19: `scripts/check.ps1` 完整执行通过，退出码 0（Ruff + mypy + pytest 27 passed + ESLint + Jest 5 passed + 生产构建）。
- 2026-11-19: [P0-08] 清空 `chroma_db` 与 `uploads` 后从干净状态重跑：两页 PDF 与 DOCX 上传均返回 200 并带 `document_id`；`.txt` 上传返回 400；无 Key 时 `POST /api/chat/` 返回 200 且内容为 `Offline Mode - Search Results:` 加实际检索片段；按 `document_id` 限定可只命中对应文档。
- 2026-11-19: [P0-08] 直接读取 Chroma 集合确认 chunk 带 `document_id`、`filename`、`chunk_index`、`page_number` 和 `upload_date`。
- 2026-11-19: [P1-02 证据] 跨页 PDF 因文本不足一个 chunk 而合并为单条，`page_number` 只记录了首页，实测确认页码仍为启发式而非真实引用。
- 2026-11-19: 未安装 sentence-transformers/torch，embedding 为零向量回退，检索只验证链路不验证语义排序。
- 2026-11-19: 无可用 Gemini/OpenAI Key，“有 Key 问答”验收未执行。
- 2026-11-19: 建立三个基线提交（代码与配置、`.vscode`、治理文档），工作区干净。
- 2026-11-22: [P1-01/P1-02] 后端门禁：`ruff check backend` 无告警，`mypy backend/app` 21 个文件无错，`pytest` 48 passed。
- 2026-11-22: [P1-01/P1-02] `scripts/check.ps1` 完整执行退出码 0：后端 48 passed，ESLint 0 告警，Jest 5 passed，前端生产构建 Compiled successfully。
- 2026-11-22: [P1-02] 回归测试证明两页短文本 PDF 不再合并：两个 chunk 分别为 page 1 与 page 2；长页拆分成多 chunk 时页码保持不变；DOCX chunk 不写 `page_number`。
- 2026-11-22: [P1-03] 后端门禁：`ruff check backend` 无告警，`mypy backend/app` 25 个文件无错，`pytest` 55 passed。
- 2026-11-22: [P1-03] 分页回归测试先失败（响应缺少分页字段），实现后通过；3 条记录按 `page_size=2` 返回 2 + 1 条且 `total=3`。
- 2026-11-22: [P1-03] `scripts/check.ps1` 完整执行退出码 0：Ruff 无告警、mypy 25 个文件无错、pytest 55 passed、ESLint 0 告警、Jest 5 passed、前端生产构建成功。
- 2026-11-22: [P1-04] 后端门禁：Ruff 无告警、mypy 26 个文件无错、pytest 64 passed。
- 2026-11-22: [P1-04] 路由测试先因内存会话和无历史接口失败；实现后通过，重建数据库连接仍可读取同一会话的两条消息。
- 2026-11-22: [P1-04] `scripts/check.ps1` 完整执行退出码 0：Ruff 无告警、mypy 26 个文件无错、pytest 64 passed、ESLint 0 告警、Jest 5 passed、前端生产构建成功。
- 2026-11-23: [P4-06] 当前 Markdown 链接校验通过：检查 14 个根目录/知识库 Markdown 文件和 2 个 ADR 文件，所有相对链接均存在；`git diff --check` 无输出。
- 2026-11-23: [P4-06] 当前代码质量快照：Ruff 2 个 I001 失败、mypy 31 个 source files 通过、pytest 72 passed / 2 failed；前端 ESLint 通过、Jest 5 passed、生产构建成功。Docker、真实模型和 Playwright 未运行。
- 2026-11-23: [KF-001/KF-003/KF-005] 后端门禁转绿：`ruff check backend` 通过、`mypy backend/app` 31 个文件无错、`pytest` 85 passed；本机需 `--basetemp=E:/KnowFlowAi/.pytest_tmp`，否则默认临时目录不可写导致收集期 ERROR。
- 2026-11-23: [KF-001] 真实 ChromaDB 双租户回归：A 带/不带 `document_id` 均检索不到 B 的文本；A 指定 B 的 `document_id` 返回空列表；fallback 仅返回本人 chunk。
- 2026-11-23: [KF-001] `scripts/migrate_chunk_ownership.py` 只读审计本机向量库：2 条 chunk 无 `owner_id` 且注册表无对应行（孤儿），迁移脚本报告但不删除。
- 2026-11-24: [P2-04] 后端门禁：`ruff check backend` 通过、`mypy backend/app` 31 个文件无错、`pytest` 93 passed。
- 2026-11-24: [P2-04] 前端门禁：`npm run lint` 退出码 0、`npm test -- --watchAll=false` 5 passed、`npm run build` 成功。
- 2026-11-24: [P2-04] 测试覆盖：编号与 sources 对齐、去重后只引用一次、DOCX 页码为 `null`、片段按配置截断、无来源返回空数组、旧字符串来源兼容。
- 2026-11-24: [P1-06] 前端门禁：`npm run lint` 0 告警、`npm test -- --watchAll=false` 19 passed、`npm run build` 成功。
- 2026-11-24: [P1-06] 真实 uvicorn 冒烟（独立临时库与向量目录，未触碰开发数据）：注册 201 → 无令牌访问 401 → 带令牌 200 → 重复注册 409 → 错误密码 401 → 登录 200 → 聊天 200 → 伪造令牌 401。
- 2026-11-24: [P1-06] 后端门禁复跑：`ruff`/`mypy` 无问题，`pytest` 113 passed（JUnit 报告 `errors=0 failures=0`）。本机 `.pytest_cache` 写入被拒，需加 `-p no:cacheprovider` 才能得到完整汇总行。
- 2026-11-24: [P3/KF-004/KF-006] 后端门禁：`ruff` 通过、`mypy` 33 个 source files 无错、`pytest` 139 passed（JUnit `errors=0 failures=0 skipped=0`）。
- 2026-11-24: [P3-02..P3-06] 前端门禁：`eslint` 0 告警、`jest` 7 suites / 48 tests passed、生产构建成功。
- 2026-11-24: [P3-06] 浏览器冒烟：`npm run test:e2e` 3 passed（13.4s，自动复用本机 Edge）——注册→上传→流式回答（Markdown 渲染 + 引用芯片展开）、流失败显示重试、流式 401 回到登录并提示会话过期。后端由 `page.route('**/api/**')` 打桩，因此不是全栈 E2E。`E2E_CHANNEL=chrome` 下同样 3 passed（12.0s）。
- 2026-11-24: [P3-06] trace 默认关闭、`E2E_TRACE=1` 才开 `retain-on-failure`：开启时每次运行会留下上百个 screencast/network 分片，反复跑会让 `test-results/` 膨胀。
- 2026-11-24: [P3-06] 本机 `npx playwright install chromium` 两次失败（CDN：仅创建 `__dirlock`；npm 侧还有一次 safe-delete 拦截），因此改为优先复用系统浏览器：Edge（Windows 预装）→ Chrome → 自带 Chromium，`E2E_CHANNEL` 仍可覆盖。
- 2026-11-24: [KF-004] 迁移脚本测试 8 例：只读计划、回填并保留行数、外键与索引、重复执行 no-op、未知账号回滚、缺列补默认值、缺库拒绝、空库回滚。
- 2026-11-25: 后端门禁：`ruff` 通过、`mypy` 34 个 source files 无错、`pytest` 154 passed、覆盖率 89.30%（阈值 85%）。
- 2026-11-25: 前端门禁：`eslint` 0 告警、`jest` 11 suites / 75 tests passed、生产构建成功（`main` 95.47 kB gzip，+212 B）。
- 2026-11-25: 浏览器冒烟：`npm run test:e2e` 5 passed（22.6s，msedge）。
- 2026-11-25: [KF-015] 真实模型问答首次跑通（DeepSeek）：真实 uvicorn + 真实 PDF 上传 + 后台索引 + 批量问答 + SSE 流式 + 多轮历史，23 项断言全通过。批量 2.49s，返回 `4712 units shipped in Q3 [2]` 且 `[2]` 指向的 chunk 含该数字；流式首 token 0.47s、28 个 delta、事件序列 `start → sources → token… → close`，无 `error`。KF-015 由 Blocked 转 Resolved。
- 2026-11-25: [LLM-001] 接入 DeepSeek 后的门禁：`pytest` 168 passed、覆盖率 89.98%（阈值 85%）；Ruff、mypy、ESLint、构建与 E2E 结果不变。
- 2026-11-25: 分块回归实测：`chunk_size=1000` 下 3000 字符无标点文本由"1000 + 2000"改为 4 块且最长 1000；中文长页在 `。` 处断句，最长 987。
- 2026-11-25: 文档一致性核对：逐条 grep 五处旧文案（"S4 尚未通过质量门禁""S4 不得标记为 Done""损坏文件 422（见 5.1）""ADR-005 … 待写""`b9aa0cb` 上的 S4 未提交工作区"），剩余命中只有本文件与 `docs/backlog.md` 里引述"已修"的对照记录。本轮只改文档，未改业务代码，因此未重跑门禁。

## 变更记录规则


1. 每个合并到主分支的变更都必须在本文件新增条目。
2. 条目使用日期 + 任务 ID + 结果描述，例如：`- 2026-11-09: [P0-03] 配置改为环境变量驱动。`
3. 只记录实际完成的内容，不把计划写成已完成。
4. 用户可见行为、API、数据库结构、配置项和安全修复必须单独说明。
5. 破坏性变更需要在标题旁明确标记 `BREAKING` 并给出迁移方法。
6. 发布版本时，将 `Unreleased` 内容移动到新的版本号下并填写日期。
