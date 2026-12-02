# KnowFlow AI 开发计划与进度

> 文档状态: 执行中 | 最后更新: 2026-11-23 | 当前阶段: Phase 0 收尾 + Phase 1 安全切片 S4（In Progress）
> 计划版本: v1.2 | 执行周期: 6 周（单人全职，2026-11-21 重新基线） | 定位: 企业工程实践 + 求职作品集

## 1. 计划使用方式

- 本文档是任务、进度和验收标准的唯一执行视图。
- [REDEVELOPMENT_PLAN.md](REDEVELOPMENT_PLAN.md) 保留完整背景与详细方案。
- [TODO.md](TODO.md) 只列当前可执行任务，避免与全量计划重复。
- 任务状态：`Todo`、`In Progress`、`Blocked`、`Done`、`Deferred`。
- 每完成一项任务，同时更新本文档、`TODO.md` 和 `CHANGELOG.md`。

### 1.1 双目标交付策略

项目同时服务两个目标，但使用同一条实现主线：

- 企业目标：先建立可信、可运维的文档问答服务，再扩展并发、权限和知识库运营能力。
- 求职目标：每个阶段都产出可展示的证据，包括指标、测试、ADR、缺陷复盘和演示环境。

实施时采用“纵向切片”而不是一次性重写：

1. 先完成“上传 -> 解析 -> 检索 -> 引用回答”的可信闭环。
2. 再补文档生命周期、会话持久化和安全基线。
3. 然后通过混合检索、重排和评估提升 RAG 质量。
4. 最后做前端体验、CI/CD、可观测性和可选企业能力。

### 1.2 范围优先级

| 优先级 | 内容 | 原因 |
|---|---|---|
| Must | 可运行基线、页码引用、文档生命周期、会话持久化、测试、CI、Docker | 决定项目是否可信、可交付 |
| Should | 混合检索、重排、评估、流式回答、认证、指标 | 决定项目是否有差异化竞争力 |
| Could | 多用户 RBAC、Qdrant、S3、知识库运营、多跳问答 | 前两档稳定后再做 |
| Won't（本轮） | 计费、移动原生端、Kubernetes、复杂 Agent 编排 | 投入大，不能显著提升当前作品价值 |

范围控制原则：如果时间不足，优先保证 Must 和至少一项 Should 完整闭环，不保留大量半成品功能。

### 1.3 双模板融合方案与借鉴决策（2026-11-21）

项目现有两份参考模板，均只做只读分析，模板源码不进入本仓库。融合思路是把两者已验证的强项合到一条实现主线，而不是选一个模板重写：基线提供 React SPA 与 Chroma 检索栈，`pdf-chat-main` 提供持久化数据模型、页级引用与流式协议。能力对照矩阵与融合后的模块边界见 `ARCHITECTURE.md` 3.2，本节只记录取舍与归属。

| 模板 | 技术形态 | 对本项目的价值 |
|---|---|---|
| `ai-document-chatbot-main` | FastAPI + React SPA + ChromaDB + Gemini/OpenAI，已迁入本仓库作为基线 | 当前实现主线；结构问题清单见 `ARCHITECTURE.md` 2.2 |
| `pdf-chat-main` | FastAPI + Jinja2 SSR + 原生 JS，SQLAlchemy/SQLite + FAISS + LangChain 0.3 LCEL，SSE 流式 | 提供持久化数据模型、页级分块、结构化引用与流式协议的成熟设计 |

借鉴与不采纳的边界，每项都必须落到任务 ID，不做无归属的“参考”：

| 模板设计 | 决策 | 落到任务 |
|---|---|---|
| 按页切分，chunk metadata 携带精确 `page` | 采纳 | P1-02 |
| `documents` 表：三态 `status`、`error_message`、`page_count`、`chunk_count`、`summary`、级联删除 | 采纳数据模型，不采纳请求内同步索引 | P1-03 |
| `conversations` + `chat_messages` 持久化，首条用户消息自动生成标题 | 采纳 | P1-04 |
| 上传做 magic bytes（`%PDF-`）与扩展名双重校验 | 采纳，并扩展到 DOCX | P1-06 |
| `SourceChunk`（document_id/name/page/chunk_index/text_snippet）结构化引用 | 采纳 | P2-04 |
| SSE 事件序列 `start` / `sources` / `token` / `error` / `close` | 采纳协议语义，实现改用 Starlette `StreamingResponse` + 自有事件模型 | P2-06 |
| `INSTRUCTION.md`（零基础上手）与 `PROJECT_REVIEW.md`（按严重度分级自评） | 采纳文档形态 | P4-05 |
| FAISS 单索引 + LangChain LCEL 检索链 | 不采纳，理由见 [ADR-001](docs/adr/ADR-001-vector-store-and-retrieval-stack.md) | P1-07 |
| 用 `vs.docstore._dict` 判断索引是否为空 | 不采纳，依赖第三方私有属性 | P1-07 |
| 请求线程内同步完成解析与索引 | 不采纳，违反 `AGENTS.md` 4 的异步约束 | P1-05 |
| `datetime.utcnow()`、CORS `*` 叠加 credentials、无认证、未使用的 SECRET_KEY | 不采纳，属于模板自评已记录的缺陷 | P1-06 |

模板对照新增的任务：

| ID | 任务 | 优先级 | 状态 | 验收标准 |
|---|---|---|---|---|
| P4-05 | 分级自评报告与零基础上手文档 | P1 | Todo | 缺陷按 Critical/Major/Minor 分级并关联修复任务 ID；新人只按文档即可从零启动项目 |

### 1.4 ADR 交付清单

| ADR | 主题 | 关联任务 | 状态 |
|---|---|---|---|
| [ADR-001](docs/adr/ADR-001-vector-store-and-retrieval-stack.md) | 向量库与检索栈选型：Chroma + cosine，不引入 FAISS/LangChain | P1-07、P2-02 | Accepted（2026-11-21） |
| ADR-002 | 混合检索与重排策略 | P2-02、P2-03 | 待写，进入 P2 前完成 |
| [ADR-003](docs/adr/ADR-003-streaming-answer-protocol.md) | 流式回答协议 | P2-06 | Accepted（2026-11-24） |
| [ADR-004](docs/adr/ADR-004-document-conversation-data-model.md) | 文档、会话与用户数据模型 | P1-03、P1-04 | Accepted（2026-11-22） |
| [ADR-005](docs/adr/ADR-005-background-indexing.md) | 后台索引：进程内线程池，文档行即任务记录 | P1-05 | Accepted（2026-11-25） |
| ADR-006 | 对象存储与文档安全 | P1-06、P4-01 | 待写 |

ADR 编号沿用 `ARCHITECTURE.md` 9 的预留顺序，新增决策往后追加编号，不复用已废弃编号。

## 2. 当前进度快照

| 项目 | 状态 | 说明 |
|---|---|---|
| 基线源码只读评估 | Done | 已完成架构、缺陷、部署与界面分析 |
| 二次开发方案 | Done | `REDEVELOPMENT_PLAN.md` 已建立 |
| 根目录项目文档 | Done | 六份治理文档已初始化 |
| 源码迁入当前仓库 | Done | 后端、前端、截图和部署文件已迁入 |
| 配置与日志治理 | Done | pydantic-settings 与 request-id 访问日志 2026-11-19 实测通过 |
| 前端与反向代理 | In Progress | API 地址已外置，Jest 5 例与生产构建通过；Nginx `/api` 仍缺 Docker 验证 |
| 可运行基线 | In Progress | 后端实测启动，离线主链路跑通；有 Key 问答缺密钥未验证 |
| 自动化测试 | In Progress | 2026-11-24 后端 93 passed、Ruff 0 错、mypy 31 文件通过；前端 ESLint/Jest 5/构建通过；E2E 尚未建立 |
| 结构化引用 | Done | P2-04：`SourceChunk`、`[n]` 对齐、引用芯片，2026-11-24 门禁 93 passed |
| 容器部署 | Blocked | Compose 与启动链路已修复；本机未安装 Docker |
| 参考模板对照 | Done | `pdf-chat-main` 只读分析完成，借鉴项已映射到任务 ID，见 1.3 与 ADR-001 |
| 页级解析与分块 | Done | S1 重构完成：解析器注册表 + 按页分块 + 页码回归测试，2026-11-22 门禁全绿 |
| 文档注册表 | Done | S2 完成：SQLAlchemy 文档表、分页 list/get/delete/reindex、状态机与级联删除，2026-11-22 后端门禁全绿 |
| 会话持久化 | Done | S3 完成：会话/消息落库、标题生成、最近历史、重启恢复与级联删除，2026-11-22 后端测试通过 |
| 跨 Agent 知识库 | Done | P4-06 文档层完成：六份 `docs/*.md`、`CODEBUDDY.md`、`AGENTS.md` 和根目录状态文档；S4 实现仍未验收 |
| Workspace v2 全站五大模块升级（T1–T7 / #8, #10–#15） | Done | 2026-12-02：Hallmark 壳体与设置（T1）、知识库元数据与原件流（T2）、共享 `DocumentReader`（T3）、AI 对话三栏与切模型（T4）、流式文档总结（T5）、多题型测验与看板（T6）、首页枢纽聚合（T7）全部入库；295 backend passed（88.35%）/ 17 suites 187 frontend passed / build 通过（Playwright E2E 待复跑） |

## 3. 阶段路线图

| Phase | 目标 | 预计 | 状态 | 完成标准 |
|---|---|---|---|---|
| P0 | 仓库治理与可运行基线 | 0.5 周 | In Progress | 后端与前端门禁实测通过，主链路离线验证完成；仅剩 Docker 验证、有 Key 问答与 Python 锁文件 |
| P1 | 正确性、安全与持久化 | 1 周 | In Progress | 已知缺陷有回归测试，核心资源可管理 |
| P2 | RAG 质量与评估 | 1-1.5 周 | Todo | 混合检索、引用、流式与评估基线完成 |
| P3 | 前端产品化 | 1 周 | Todo | 主链路 E2E 通过，核心交互可用 |
| P4 | 基础设施与可观测性 | 0.5-1 周 | Todo | CI/CD、指标、备份恢复可验证 |
| P5 | 企业级扩展 | 可选 | Deferred | 至少完成一项扩展及其 ADR |

## 4. Phase 0 任务

| ID | 任务 | 优先级 | 状态 | 验收标准 |
|---|---|---|---|---|
| P0-01 | 将基线源码迁入仓库并建立目录结构 | P0 | Done | 后端、前端、文档、测试、基础设施目录清晰 |
| P0-02 | 补 LICENSE、分支规范、PR 模板与 Git 配置 | P0 | Done | 新贡献可按规范提交 |
| P0-03 | 使用 pydantic-settings 重构配置 | P0 | Done | 配置单测通过；`python -m app.main` 实测读取 `backend/.env` 的 host、port 与事件循环 |
| P0-04 | 统一日志并添加 request-id | P0 | Done | 实测响应带 `X-Request-ID`，访问日志含方法、路径、状态码和耗时，异常详情只进服务端日志 |
| P0-05 | 外置前端 API 地址并配置 nginx `/api` 代理 | P0 | In Progress | 前端配置单测与生产构建通过；Nginx 代理仍缺 Docker 验证 |
| P0-06 | 修复 Docker Compose 环境变量与启动链路 | P0 | Blocked | 根 `.env`、健康检查和启动脚本已对齐；本机未安装 Docker |
| P0-07 | 建立依赖锁、lint 与基础检查命令 | P0 | In Progress | `scripts/check.ps1` 实测退出码 0（Ruff + mypy + pytest 27 + ESLint + Jest 5 + build）；Python 锁文件仍缺 |
| P0-08 | 导入样本文档并验证上传、问答主链路 | P0 | In Progress | 无 Key 离线路径已实测复现（上传、解析、入库、检索、错误边界、日志）；有 Key 问答缺密钥，未执行 |

## 5. Phase 1 任务

| ID | 任务 | 优先级 | 状态 | 验收标准 |
|---|---|---|---|---|
| P1-01 | 解析器注册表与文件校验 | P0 | Done | `Parser` 协议 + 后缀注册表；PDF/DOCX 正确；`.doc` 返回 415；大小写兼容；损坏文件 **202 + 文档 `failed`**（ADR-005 起，见 5.1） |
| P1-02 | 页级解析与 chunk 页跨度 | P0 | Done | 按页切分且 chunk 不跨页；页码只来自解析结果；跨页合并缺陷已有回归测试（见 5.1） |
| P1-03 | 文档注册表与 list/delete/reindex | P0 | Done | 文档表 + 三态 status + `error_message` + 分页；删除级联清理 DB、Chroma 与磁盘（见 5.1） |
| P1-04 | 会话与消息持久化 | P0 | Done | 会话与消息落库；重启后可恢复；首条消息自动生成标题（见 5.1） |
| P1-05 | 上传与索引任务异步化 | P0 | Done | 上传/重建 202 入队，进度看 `GET /api/documents/{id}`；ADR-005；6 例队列测试 + 前端轮询（见 5.1） |
| P1-06 | 认证、限流、MIME 与文件名安全 | P0 | Done | 认证、上传校验、限流、前端认证与旧库迁移脚本（KF-004）全部落地；门禁 139 backend / 48 frontend |
| P1-07 | Chroma 距离度量与模型版本治理 | P0 | Todo | cosine 显式配置，跨模型查询被阻止 |
| P1-08 | 修复当前文档切换与会话历史串扰 | P1 | Done | 选择/上传新文档即开新会话，不再向后端发跨文档请求（应用层规避；后端仍以 409 兜底） |

### 5.1 Phase 1 关键任务的实现约定

以下约定来自基线缺陷复现（`ARCHITECTURE.md` 2.5）与 `pdf-chat-main` 模板对照，实现时按此验收，测试先行。

**P1-01 解析器注册表与文件校验**

- 抽出 `Parser` 协议：`supports(suffix)` 与 `parse(path) -> ParsedDocument`；`ParsedDocument` 含 `pages: list[PageText]`、`page_count`、`full_text`。
- PDF 用 PyMuPDF 且改为 `import pymupdf`（`import fitz` 已废弃并告警）；DOCX 用 python-docx。
- `.doc` 不再静默走 DOCX 解析，直接返回 415 与可读提示，或明确记录需外部转换器的降级路径。
- 解析失败抛出具体异常类型，由路由映射为 4xx 或 5xx，禁止裸 `except`。**ADR-005 起改为后台索引**：解析失败不回 4xx/5xx，而是把可读原因写到文档 `failed` 状态（上传本身仍是 202）。
- 测试覆盖：多页 PDF、DOCX、空文档、损坏文件、`.doc`、大写后缀 `.PDF`。

**P1-02 页级解析与 chunk 页跨度**

- 分块以页为单位：先按页切，再在页内递归切块，chunk 不跨页（模板 `chunk_document` 的做法）。
- metadata 固定为 `document_id`、`filename`、`chunk_index`（文档内全局递增）、`page_number`（真实页码）、`upload_date`；需要跨页合并时额外写 `page_span`。
- 删除 `_page_number_for_chunk` 的片段猜测逻辑，页码只来自解析结果。
- 已复现缺陷必须转成回归测试：两页短文本 PDF 合并为单 chunk 时页码只记首页。
- 验收：样本文档每个 chunk 的页码与人工核对一致；页码命中率进入 P2-05 指标口径。

**P1-03 文档注册表与 list/delete/reindex**

- 引入 SQLAlchemy 2.0 + SQLite（`backend/app/db/`），字段参考模板 `models.py`：`id`、`original_filename`、`stored_filename`、`file_path`、`file_size_bytes`、`page_count`、`chunk_count`、`status`、`error_message`、`summary`、`created_at`、`updated_at`。
- `status` 三态 `processing`、`ready`、`failed`；失败必须写 `error_message`，不得只回 500。
- 时间戳统一 `datetime.now(UTC)`，不使用模板的 `datetime.utcnow()`。
- 接口对齐 `ARCHITECTURE.md` 6：`GET /api/documents`、`GET /api/documents/{id}`、`DELETE /api/documents/{id}`、`POST /api/documents/{id}/reindex`；现有 `GET /api/documents/list` 保留一个兼容期后删除。
- 删除必须级联：DB 记录、Chroma 中该 `document_id` 的全部 chunk、磁盘文件；任一步失败需补偿并记日志。
- 测试覆盖：列表排序与分页、删除级联、reindex 幂等、失败文档可见 `error_message`。

**P1-04 会话与消息持久化**

- 表：`conversations(id, document_id nullable, title, created_at, updated_at)`、`chat_messages(id, conversation_id, role, content, sources_json, created_at)`，级联删除。
- 首条用户消息自动生成标题并截断到 60 字符，与模板一致；重命名放到 P3-04。
- `sources_json` 存 P2-04 的结构化引用，P1 阶段允许为空数组。
- 替换 `routers/chat.py` 的模块级 `conversations` 字典；检索上下文的最近 N 轮从 DB 读取，N 走配置。
- 验收：重启后端后 `GET /api/chat/{conversation_id}` 仍返回完整历史。

**P1-05 上传与索引任务异步化**

- 上传接口只做落盘、写 `processing` 记录与入队，立即返回 `document_id` 与状态。
- 首版用进程内线程池（`INDEX_WORKERS`，默认 2），不引入 Celery/RQ；ADR-005 已接受该方案。
- 进度由 `GET /api/documents/{id}` 的 `status`/`error_message`/`page_count`/`chunk_count` 承担，原计划的 `jobs` 表与 `/api/jobs/{id}` 经 ADR-005 判定为多余。
- 明确不采纳模板在请求内同步索引的做法。

状态：2026-11-25 完成（ADR-005、`IndexQueue`、启动回收、前端轮询与 6 例队列测试）。残留：进程重启丢任务需手动 Reindex，多 worker 无全局并发上限，均写入 ADR-005 §5 复审条件。

**P1-06 认证、限流、MIME 与文件名安全**

- 上传四道校验：扩展名白名单、MIME 声明、magic bytes（PDF `%PDF-`，DOCX `PK\x03\x04`）、大小上限；不一致返回 400 或 415。
- 存储名继续用 UUID，原始文件名只入库，不参与磁盘路径拼接。
- JWT 认证加依赖注入式权限校验；`/api/health` 保持免认证；CORS 收敛为配置白名单，禁止 `*` 与 `allow_credentials=True` 并存。
- 登录与上传分别限流；slowapi 与自实现令牌桶二选一，结论记入 CHANGELOG 与 20 节依赖登记。
- 安全回归测试：路径穿越文件名、伪造扩展名、超大文件、越权访问他人文档、无效或过期令牌。

## 6. Phase 2 任务

| ID | 任务 | 优先级 | 状态 | 验收标准 |
|---|---|---|---|---|
| P2-01 | 建立 golden set 与基线评估 | P0 | Todo | 输出 recall@k、MRR、忠实度基线 |
| P2-02 | 混合检索和 RRF 融合 | P0 | Todo | 与向量基线相比有可量化提升 |
| P2-03 | Cross-encoder 重排 | P1 | Todo | 报告重排前后指标和延迟 |
| P2-04 | 结构化引用与上下文组装 | P0 | Done | `sources` 升级为结构化对象，`[n]` 标记与数组下标对齐（见 6.1） |
| P2-05 | 查询理解与页码过滤 | P0 | Todo | 页码类问题命中率达到验收值 |
| P2-06 | SSE 流式回答 | P1 | Done（P95 未验证） | `start`、`sources`、`token`、`error`、`close` 事件序列有单测；首 token P95 小于 2 秒（见 6.1） |
| P2-07 | 评估进入 CI | P0 | Todo | 指标回退超过阈值时阻断合入 |

### 6.1 P2-04 与 P2-06 的协议约定

**P2-04 结构化引用**

- `ChatResponse.sources` 从字符串数组升级为对象数组：`document_id`、`document_name`、`page`、`chunk_index`、`text_snippet`；截断长度走配置。
- 回答正文用 `[n]` 标记，`n` 与 `sources` 下标一致；上下文拼装时在 prompt 中显式编号，禁止让模型自造编号。
- 属于破坏性接口变更：与前端引用芯片（P3-02）同批发布，并在 CHANGELOG 标注 Breaking。
- 测试覆盖：编号与 sources 对齐、无来源时返回空数组、页码缺失时为 `null` 而不是 `0`。

实现记录（2026-11-24，P2-04 Done）：

- 后端：`SourceChunk` + `RetrievedChunk`；prompt 编号与 `sources` 同源生成；同 chunk 去重后再编号；`source_snippet_chars` 可配置；旧字符串来源映射为 `document_name` 兼容。
- 前端：最小引用芯片（`<details>`，显示文档名 / 页码 / 片段，可键盘展开），未做 Markdown 渲染。
- 偏差：计划原要求与 P3-02“同批发布”，实际先发布最小芯片以满足引用可见性；Markdown、代码高亮与完整交互仍留在 P3-02。
- 未做：上下文 token 预算，当前由检索条数间接约束；组件级测试归 P3-06。

**P2-06 SSE 流式回答**

- 事件序列固定：`start`（含 conversation_id）、`sources`、多个 `token`、`close`；异常先发 `error` 再发 `close`。
- 用 Starlette `StreamingResponse`（`media_type="text/event-stream"`）实现；事件体用 Pydantic 模型定义并单测序列化，不新增框架依赖。
- 处理客户端断开与生成器资源释放；阻塞的模型调用放线程池，事件循环内不做同步 IO。
- 指标口径沿用 17 节：首 token P95 小于 2 秒，完整回答 P95 小于 8 秒，由 P4-03 暴露。
- 协议定稿前补 ADR-003。

实现记录（2026-11-24，P2-06 Done）：

- 协议：[ADR-003](docs/adr/ADR-003-streaming-answer-protocol.md)；端点 `POST /api/chat/stream`，请求体与 `POST /api/chat/` 一致。
- 事件模型：`app/models/events.py` 五个 Pydantic 模型，`to_sse()` 负责帧序列化，测试断言字节帧。
- 生成：`RAGService.stream_answer()` 按 `LLM_PROVIDER_ORDER` 依次尝试（2026-11-25 起默认 DeepSeek → Gemini → OpenAI → 离线）；只有“尚未产出 token”才允许换 provider，中途失败抛给路由发 `error`。
- 并发：检索与 token 迭代都走 `run_in_threadpool` / `iterate_in_threadpool`；持久化使用独立会话（FastAPI 0.106 起 `yield` 依赖在响应体发送前清理）。
- 断开：客户端断开时落库已产出的部分答案；零产出则删除本次新建的空会话。两条分支已用真实 uvicorn + 中途断开验证。
- 部署：Nginx 为 `/api/chat/stream` 单独关闭 `proxy_buffering` 并放宽读超时。
- 未做：心跳帧、断点续传、首 token 指标（P4-03）。前端流式消费已在 P3-02 完成。
- 未验证：首 token P95 小于 2 秒——本机无可用模型 Key，只有离线/桩数据；延迟口径待 P4-03 采集。

## 7. Phase 3 任务

| ID | 任务 | 优先级 | 状态 | 验收标准 |
|---|---|---|---|---|
| P3-01 | React 组件化与请求状态管理 | P1 | Done | `App.js` 只做编排；`Sidebar`/`MessageList`/`Composer`/`Markdown`/`chatStream`/`data` 各自独立，均可在测试中单独渲染 |
| P3-02 | Markdown、代码块与引用芯片 | P0 | Done | `marked` 渲染 + DOMPurify 净化，代码块/表格/引用芯片可用，原始 HTML 与远程图片被剥离 |
| P3-03 | 文档管理界面 | P1 | Done | 列表、状态点、失败原因、删除、重建索引、上传后自动选中并开新会话 |
| P3-04 | 会话侧栏与恢复 | P1 | Done | 列表（消息数/文档名）、重命名、删除、点击恢复消息与引用；后端 `GET/PATCH/DELETE /api/chat/{id}` |
| P3-05 | 错误处理、重试、取消与可访问性 | P1 | Done | 无 `alert` 裸错误（删除用确认框）；停止生成、失败重试、aria-label/role=alert、键盘重命名 |
| P3-06 | RTL 单测与 Playwright E2E | P0 | Done | RTL 覆盖认证/侧栏/消息/流式（7 suites / 48 tests）；Playwright 3 例浏览器冒烟通过（注册→上传→流式→引用、流失败重试、令牌过期回登录），见 §7.1 |

### 7.1 P3-06 浏览器冒烟的边界（2026-11-24）

```text
frontend/playwright.config.js           baseURL 127.0.0.1:3100，webServer 起 CRA dev server
frontend/tests/e2e/chat-pipeline.spec.js 3 例，`page.route('**/api/**')` 打桩全部后端调用
```

跑法：

```powershell
cd frontend
npm run test:e2e                              # 自动用本机 Edge（无则 Chrome），不下载
$env:E2E_CHANNEL="msedge"; npm run test:e2e   # 指定浏览器：msedge | chrome
$env:E2E_CHANNEL="bundled"; npm run test:e2e  # 强制用 Playwright 自带 Chromium（CI 用）
```

`playwright.config.js` 的探测顺序是 Edge → Chrome → Playwright 自带 Chromium。把 Edge 放在最前是因为 Windows 11 预装它，而 `npx playwright install chromium` 在本机两次都没越过 `__dirlock`（CDN 侧失败）。CI 运行器没有系统浏览器，会自动落到 bundled，因此 workflow 里仍要先装 Chromium。

实测（本机 Edge，不带任何环境变量）：

```text
ok 1 [msedge] register, upload, stream a Markdown answer and show citations (1.6s)
ok 2 [msedge] a failed stream surfaces an alert with a retry affordance (526ms)
ok 3 [msedge] an expired token during streaming returns the user to the sign-in screen (488ms)
3 passed (13.4s)
```

范围说明：

- 覆盖的是**浏览器侧**能力：真实 `fetch` + `ReadableStream` 分帧、真实 DOMPurify 净化、真实焦点与布局、真实 `localStorage` 会话。这些 jsdom 都只能模拟。
- 不覆盖**后端**：所有 `/api/**` 由 `page.route` 返回固定响应，因此不是全栈 E2E，也不能替代对真实 uvicorn + Chroma 的验证（那条仍挂在 KF-015）。
- 取消生成（Stop generating）没有 E2E：`route.fulfill` 一次性返回完整 body，无法在中途观察取消状态，该行为由 `App.streaming.test.js` 与 `chatStream.test.js` 覆盖。
- 需要已安装 `@playwright/test`；浏览器默认复用系统 Edge，所以本机不需要下载 Chromium。`scripts/check.ps1 -RunE2E` 才会把它纳入门禁，默认不跑，避免无浏览器的环境整条门禁失败。
- trace 默认关闭（`E2E_TRACE=1` 打开 `retain-on-failure`）：开启时 Playwright 会持续写 screencast/network 分片，只在下次运行前清理，反复跑会让 `test-results/` 快速增长。


## 8. Phase 4 任务

| ID | 任务 | 优先级 | 状态 | 验收标准 |
|---|---|---|---|---|
| P4-01 | Docker 非 root 化与反向代理完善 | P0 | Todo | 镜像可上线，配置无硬编码 |
| P4-02 | CI/CD 质量门禁 | P0 | Todo | lint、类型、测试、构建、镜像扫描全通过 |
| P4-03 | Prometheus 指标与结构化日志 | P1 | Todo | 可查看请求、检索、模型 token 和耗时 |
| P4-04 | 备份与恢复 runbook | P0 | Todo | 10 分钟内完成演练恢复 |
| P4-05 | 分级自评报告与零基础上手文档 | P1 | Todo | 缺陷按 Critical/Major/Minor 分级并关联任务 ID；新人可按文档独立启动项目 |
| P4-06 | 跨 Agent 共享知识库与迁移说明 | P0 | Done | 新 Agent 可按 `CODEBUDDY.md` 和 `docs/*.md` 理解当前状态、风险、历史、决策、验证命令与交接边界 |

## 9. Phase 5 候选

除非前四阶段稳定，否则不启动。建议最多选择两项：

- 多用户与 RBAC。
- Qdrant 或 pgvector 升级。
- S3/MinIO 对象存储。
- 文档标签、版本和增量索引。
- 多跳问答、文档对比、表格感知解析。

## 10. 里程碑

| 里程碑 | 目标日期 | 状态 | 退出条件 |
|---|---|---|---|
| M0 可运行基线 | 2026-11-23 | In Progress | 依赖可安装、健康检查通过、主链路可验证；Docker 与有 Key 问答若仍受阻，需以书面豁免结项 |
| M1 可信文档问答 | 2026-11-30 | Todo | 页码、文档生命周期、会话持久化与安全基线完成 |
| M2 RAG 效果达标 | 2026-12-07 | Todo | 评估报告达到目标且可重复 |
| M3 产品化演示 | 2026-12-14 | Todo | 前端主流程和 E2E 通过 |
| M4 可交付版本 | 2026-12-27 | Todo | CI/CD、监控、备份和发布文档完成 |

2026-11-21 重新基线说明：P0 实测完成时间比原计划晚约一周，Windows 事件循环、镜像源和依赖安装消耗了额外时间，因此 M0 至 M4 整体顺延 7 天，15.1 的四周止损线相应移到 2026-12-21。顺延不压缩测试与评估环节。

## 11. Definition of Done

代码任务只有同时满足以下条件才算完成：

1. 行为符合验收标准，且覆盖正常、异常和边界场景。
2. 新增或修改逻辑有对应自动化测试。
3. lint、类型检查和测试全部通过。
4. 无新增硬编码密钥、地址或环境假设。
5. 文档、接口说明和配置示例同步更新。
6. `CHANGELOG.md`、本文档状态和 `TODO.md` 已更新。
7. 无法验证的部分明确记录原因和残余风险。

## 12. 质量门禁

- PR：lint + 类型检查 + 单测全绿。
- 主分支：E2E 与 RAG 评估无不可接受回退。
- 发布：镜像扫描无高危漏洞，备份恢复演练通过。
- 核心服务新增代码覆盖率目标 90%，其他新增代码目标 80%。

## 13. 变更管理

- 需求或范围变化先更新本计划，再进入实现。
- 架构变化需先写或更新 ADR，再修改代码。
- 紧急修复可以后补计划，但必须在同一 PR 更新 `CHANGELOG.md`。
- 未完成的验收项不得标记为 `Done`。

## 14. 企业开发执行方式

### 14.1 三条并行工作流

| 工作流 | 目标 | 主要产出 |
|---|---|---|
| 产品闭环 | 用户能够完成真实文档任务 | 文档管理、会话恢复、引用问答、前端体验 |
| 工程可信 | 系统能持续运行和维护 | 测试、CI、日志、指标、安全、备份 |
| 求职证据 | 把技术工作转化为可讲述成果 | 指标报告、ADR、复盘、演示视频、简历条目 |

每周至少完成一个可演示的纵向切片，不能连续两周只做底层重构而没有可运行输出。

### 14.2 每周节奏

| 时间 | 工作内容 |
|---|---|
| 周一 | 确认本周任务 ID、验收标准、风险和数据指标 |
| 周二至周四 | 按任务切片实现，先测试后修改，保持小 PR |
| 周五 | 回归测试、演示录制、文档和 CHANGELOG 更新 |
| 周末（可选） | 只做复盘和下周设计，不开启未验收的大功能 |

### 14.3 时间预算

以单人每周 25-30 小时、总计 6 周估算：

- 工程治理与基线：15%
- 正确性、安全与持久化：25%
- RAG 质量与评估：25%
- 前端产品化：15%
- CI/CD、可观测性与求职包装：20%

如果每周可投入时间少于 15 小时，应把六个自然周顺延为八周，不压缩测试和评估环节。

## 15. 六周交付物

| 周 | 工程目标 | 用户可见产出 | 求职证据 |
|---|---|---|---|
| W1 | 源码入库、配置和日志治理、可运行基线 | 一条命令启动，完成首次上传问答 | 原始缺陷清单、基线截图、启动说明 |
| W2 | 正确解析、页码引用、文档和会话持久化 | 上传后可管理文档，重启后可恢复会话 | 页级解析设计、权限与安全测试 |
| W3 | 检索评估、混合检索、页码过滤 | 回答带可点击来源，页码问题可验证 | 基线指标表、检索方案对比 |
| W4 | 重排、流式回答、前端主流程 | 演示流畅的实时问答体验 | 延迟数据、前端 E2E、引用演示 |
| W5 | CI/CD、监控、备份、Docker 加固 | 可部署演示环境和故障恢复流程 | 流水线截图、指标面板、恢复演练记录 |
| W6 | 选定一项企业扩展和作品包装 | 对外可访问的演示版本 | README、ADR、演示视频、简历条目 |

### 15.1 最小可交付版本（4 周止损线）

如果只有 4 周，必须完成以下闭环并停止扩张：

- P0 全部完成。
- P1-01 至 P1-07 完成，P1-08 至少修复文档切换行为。
- P2-01、P2-04、P2-05 完成，能够展示结构化页码引用。
- P3-02、P3-05、P3-06 完成，主流程可演示。
- 至少一个 GitHub Actions/GitLab CI 流水线通过。

这时的定位是“可信的文档问答作品”，不宣称具备完整企业级多租户能力。

## 16. 求职证据矩阵

| 能力 | 证据 | 面试讲述重点 |
|---|---|---|
| 后端工程 | 分层重构、配置治理、索引任务、错误处理、测试 | 如何把路由内业务拆成可测试服务 |
| 数据与安全 | 文档模型、权限校验、安全上传、持久化迁移 | 如何防止路径穿越、越权访问和数据泄露 |
| RAG | golden set、recall@k、MRR、重排、页码过滤 | 如何证明效果提升，而不只展示聊天截图 |
| 前端 | 组件化、流式渲染、引用交互、E2E | 如何把模型输出变成可验证的产品体验 |
| DevOps | Docker、CI/CD、指标、备份恢复 | 如何从“本地能跑”走向“可部署可恢复” |
| 工程判断 | ADR、缺陷复盘、范围止损 | 为什么选择当前方案，放弃了什么 |

最终至少产出：1 份架构图、1 份评估报告、1 个演示视频、4 篇 ADR、1 份原项目缺陷复盘、1 组可量化简历条目。

## 17. 关键指标与验收口径

| 维度 | 目标口径 |
|---|---|
| 解析成功率 | 样本 PDF/DOCX 中至少 95% 成功，失败有明确原因 |
| 页码引用 | 页码类测试集命中率不低于 90% |
| 检索质量 | recall@5 不低于 0.85，且相比原始向量基线有提升 |
| 响应体验 | 首 token P95 小于 2 秒，完整回答 P95 小于 8 秒 |
| 可靠性 | 服务重启后文档与会话仍可恢复 |
| 质量门禁 | lint、类型、单测、E2E、镜像扫描全部可通过 |

指标目标必须在实现前记录基线；如果基线不满足目标，允许调整目标但必须记录原因，不能修改测试来制造通过。

## 18. 主要风险与止损策略

| 风险 | 触发条件 | 应对 |
|---|---|---|
| 范围失控 | W2 结束仍无可演示闭环 | 暂停 P3/P5，优先完成 P0/P1 主链路 |
| 模型不可用 | DeepSeek/Gemini/OpenAI 配额或网络不稳定 | 提供本地模型或离线检索回退，演示不依赖单一供应商；`LLM_PROVIDER_ORDER` 可切换顺序 |
| 向量迁移返工 | 更换 embedding 模型 | 记录模型版本，提供全量重建索引脚本 |
| 评估失真 | 指标很好但人工抽检差 | 保留 holdout 集，每周人工抽检 20 条回答 |
| 求职包装滞后 | 功能完成但没有截图、数据和文档 | 每周五固定产出演示与指标，不把包装留到最后一周 |

## 19. 下一步执行顺序（2026-11-21 重新基线）

P0 剩余两项（Docker 验证、有 Key 问答）被本机环境阻塞，不能因此停摆。采用“阻塞项挂起 + 主线继续”的方式推进：挂起项在 `TODO.md` 保留解除条件，主线按下列切片执行。

| 切片 | 内容 | 任务 ID | 预计 | 退出条件 |
|---|---|---|---|---|
| S1 | 解析器注册表、页级分块与页码回归测试 | P1-01、P1-02 | 1 至 1.5 天 | 样本文档 chunk 页码人工核对一致，pytest 全绿 |
| S2 | 文档注册表与生命周期接口 | P1-03、ADR-004 | 2 天 | list、get、delete、reindex 可用，删除级联有测试 |
| S3 | 会话与消息持久化 | P1-04 | 1 天 | 重启后历史可恢复，标题自动生成 |
| S4 | 上传安全与认证限流 | P1-06 | 1.5 天 | 安全回归测试通过，未授权返回 401 |
| S5 | 索引异步化与任务查询 | P1-05、ADR-005 | 1.5 天 | 大文档上传不阻塞，文档状态可查进度（2026-11-25 完成，进度复用文档接口） |
| S6 | Chroma 距离度量与模型版本治理 | P1-07，ADR-001 落地 | 0.5 天 | cosine 显式配置，跨模型查询被拒绝 |
| S7 | golden set 与检索基线 | P2-01 | 1 天 | recall@5 与 MRR 基线写入 `docs/evaluation/` |

S1 已于 2026-11-22 完成：P1-01、P1-02 标记 Done；pytest 48 passed，Ruff、mypy、ESLint、Jest 5 passed 与前端生产构建均通过，`scripts/check.ps1` 退出码 0。

S2 已于 2026-11-22 完成：ADR-004 Accepted；新增 SQLAlchemy 文档注册表、分页 list/get/delete/reindex、状态机与删除级联，后端 pytest 55 passed。

S3 已于 2026-11-22 完成：会话与消息持久化、首条消息标题、历史恢复、文档归属校验与失败回滚；后端 pytest 64 passed。下一片为 S4 上传安全与认证限流。

S4 已于 2026-11-24 完成：认证、上传四道校验、单进程限流、前端认证与旧库迁移脚本（KF-004）全部入库，`P1-06` 标 Done（实现提交 `2e279b2`）。此后 S5 后台索引于 2026-11-25 完成（ADR-005，`P1-05` Done，上传/重建改 202 + 状态轮询）。当前阶段为 S6 向量治理、S7 检索基线与部署验证，待办优先级见 `docs/backlog.md`。

执行纪律：

1. 每个切片先写失败测试再改实现；一个切片一次提交，遵循 Conventional Commits。
2. S1 至 S3 完成后立刻录一次演示（上传、管理、引用问答），不把演示留到最后一周。
3. SQLAlchemy 已在 S2 引入并登记到 20 节；后续数据库依赖变更仍需先登记。
4. 环境阻塞解除后立即回填 P0-05、P0-06、P0-08，并更新里程碑状态。
5. 每个切片收尾同步 `CHANGELOG.md`、`TODO.md` 与本文档状态；未满足验收标准不得标 `Done`。

## 20. 新增依赖登记

按 `AGENTS.md` 3 的要求，新增依赖先登记用途、替代方案与成本；未登记的依赖不得直接加入 `requirements.txt`。

| 依赖 | 用途 | 替代方案 | 引入切片 | 成本与风险 |
|---|---|---|---|---|
| SQLAlchemy 2.x | 文档、会话与任务持久化 ORM | 原生 `sqlite3` 加手写 DAO | S2 | 生态成熟、体积可接受；迁移先用手写脚本，暂不引入 Alembic |
| PyJWT | 认证令牌签发与校验 | `hashlib` 加自实现签名 | S4 | 轻量；密钥必须来自配置，禁止硬编码 |
| slowapi（可选） | 接口限流 | 自实现令牌桶中间件 | S4 | 若自实现成本更低则不新增依赖，结论写入 CHANGELOG |

明确不引入：LangChain 全家桶、FAISS、Celery 或 RQ（ADR-005 之前）、sse-starlette（P2-06 用 Starlette 原生能力）。
