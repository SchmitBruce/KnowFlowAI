# KnowFlow AI 开发日志与历史重建

> 快照: 2026-11-23（Asia/Shanghai）
> 目的: 让新 Agent 理解需求如何演进、做过哪些关键修改、哪些历史只能从产物推断
> 边界: 本文不替代 Git diff 和 `CHANGELOG.md`，不复制完整对话，也不复述工具输出

## 1. 证据来源与可信度

本文综合以下来源：

| 来源 | 用途 | 可信度说明 |
|---|---|---|
| Git 提交历史 | 确认已提交代码、顺序和修改范围 | 高 |
| `CHANGELOG.md` | 确认当时记录的变更事实 | 高，但验证数字可能已过期 |
| `REDEVELOPMENT_PLAN.md` | 原始开源项目评估与二次开发方案 | 高，属于当时产物 |
| `DEVELOPMENT_PLAN.md` | 阶段、任务 ID、验收标准和切片记录 | 高；P4-06 文档同步于 2026-11-23，S4 仍未验收 |
| `docs/adr/` | 已接受技术决策 | 高 |
| 当前源码与测试 | 确认当前真实行为 | 最高 |
| 本地 Codex 会话日志 | 恢复用户需求、工作顺序和中止点 | 中高；存在分叉、压缩和缺失 |
| 根 `README.md`、`PROJECT_OVERVIEW.md` | 面向人类的状态说明 | 部分过期，不能替代代码 |

已定位的主要本地用户会话：

- `01a1b8c1-2ff1-7580-ad98-04ef29674870`：2026-11-08，项目想法与初步定位。
- `01a1b688-636f-7372-b1be-3b431cae3a30`：2026-11-09 至 2026-11-22，长期主开发会话。
- `01a1fbed-06e7-70d0-a8d8-deee6f44f7c2`：2026-11-21，启动、VS Code、npm PowerShell 与模板接入。
- `01a2061b-63b9-7aa2-b070-cc5032fed5d9`：2026-11-23，本次跨 Agent 知识库迁移。

这些会话 ID 只代表当前机器上的 Codex 本地记录，迁移到其他 Agent 平台后可能不可读取。

## 2. 需求演进

### 2.1 原始目标

原始需求是将教学型文档问答 MVP 演化为可运行、可测试、可部署的项目，同时兼顾求职展示。`REDEVELOPMENT_PLAN.md` 明确了四个能力线：

- 后端工程：配置、分层、持久化、错误处理、异步任务。
- 数据与安全：文档模型、上传校验、认证、权限、隐私。
- RAG：页级引用、检索评估、混合检索、重排。
- 前端与 DevOps：组件化、E2E、Docker、CI、监控、备份。

### 2.2 阶段性需求

| 日期 | 用户/项目要求 | 产物 |
|---|---|---|
| 2026-11-07 | 先只读理解开源项目，不修改代码，形成二次开发方案 | `REDEVELOPMENT_PLAN.md`、基线评估结论 |
| 2026-11-08 | 讨论从想法到可构建项目 | 只有初步探索，未形成大规模代码 |
| 2026-11-09 | 按计划继续完成剩余步骤 | P0 治理文档、迁移目录、配置与启动链路 |
| 2026-11-19 | 继续落地、解决实际运行问题 | 日志、Windows loop、依赖、离线主链路验证 |
| 2026-11-21 | 接入第二模板，先理解架构，再融合计划 | ADR-001、计划 v1.2、双模板能力矩阵 |
| 2026-11-22 | 将 `pdf-chat-main` 与本项目结合 | S1 页级解析、S2 文档注册表、S3 会话持久化 |
| 2026-11-22 | 继续 S4 安全切片 | JWT、所有权、上传校验、限流；会话中断，未收口 |
| 2026-11-23 | 建立跨 Agent 共享知识库 | 本目录下六份知识库文档、`AGENTS.md`、`CODEBUDDY.md` |

## 3. 时间线

### 2026-11-07：只读评估与方案基线

已完成：

- 对 `ai-document-chatbot-main` 做只读评估。
- 识别解析、检索、生成、存储、API、前端和工程化问题。
- 形成六周二次开发路线、验收标准、风险与求职证据矩阵。

当时识别的主要缺陷：

- `.doc` 实际不可用，大写扩展名处理不一致。
- 页码靠片段匹配猜测，跨页 chunk 只记录首页。
- 文档列表是占位，删除/重建索引缺失。
- 会话存在进程内字典，重启即丢。
- 没有认证、限流、MIME/内容安全检查。
- Chroma 距离度量和 embedding 模型版本未治理。
- 前端 API 地址硬编码，单文件 React，无引用和会话管理。
- Docker、CI、测试和日志基线不足。

历史缺口：保存的产物足以确认这些结论，但 2026-11-07 的完整原始对话正文没有单独、完整地恢复到本次快照中。

### 2026-11-08：想法澄清

可见会话只有用户提出“有一个想构建的想法”并进入 Superpowers brainstorming。后续实际实现主线仍以 2026-11-07 的评估与计划为准。

不应从这段会话推断出更多已完成代码。

### 2026-11-09 至 2026-11-19：P0 工程治理与可运行基线

完成或记录：

- 将后端、前端、截图、部署文件和启动脚本迁入当前仓库。
- 增加 MIT LICENSE、PR 模板、`.gitignore`、Docker ignore 和质量脚本。
- 配置改用 `pydantic-settings`，外置模型、路径、分块、检索和上传参数。
- 增加统一日志、request ID、错误脱敏和健康检查。
- 前端 API 地址改为环境变量和同源相对路径。
- Nginx 增加 `/api` 代理，Compose 增加环境文件和健康检查依赖。
- 增加 `.vscode` 任务、调试配置和 README 说明。
- 处理 Windows uvicorn 事件循环问题。
- 关闭 ChromaDB 匿名遥测，固定兼容的 `posthog` 范围。
- 生成 PDF/DOCX 样本文档，实测离线主链路。

实际验证记录：

- `/api/health` 返回 200。
- PDF/DOCX 上传成功，`.txt` 返回 400。
- 无 Key 时返回 `Offline Mode - Search Results:`。
- 响应包含 `X-Request-ID`，日志包含状态码和耗时。
- 当时环境未安装本地 embedding 模型，零向量回退只验证了链路。
- 当时没有可用模型 Key，有 Key 问答未验证。
- 本机没有 Docker，Compose 与 Nginx 未实际运行。

重要环境问题：

- Windows ProactorEventLoop 在本机出现 `WinError 10014`，通过 `UVICORN_LOOP=asyncio:SelectorEventLoop` 规避。
- npm 默认 registry 极慢，使用 npmmirror 后可完成安装。
- ChromaDB 0.6.x 与 PostHog 8.x 签名不兼容，需求约束为 `posthog>=2.4,<4`。

### 2026-11-21：第二模板分析与架构融合

用户提供 `pdf-chat-main.zip`，要求：

1. 先理解架构。
2. 制定计划。
3. 将两个模板融合。
4. 按计划结合并完善本项目。

决策结果：

- 继续 React SPA，不合并 Jinja2 SSR。
- 继续 ChromaDB，不引入 FAISS + LangChain。
- 借鉴页级解析、文档状态、结构化引用和 SSE 事件语义。
- 用 ADR-001 记录向量栈取舍。
- 用 `DEVELOPMENT_PLAN.md` v1.2 的 S1 至 S7 纵向切片推进。

同日还解决了本地启动与 VS Code/npm PowerShell 执行策略问题，并调整前端调试任务避免重复附加浏览器。

### 2026-11-22：S1 页级解析与分块

提交：`44d8df6 feat(ingest): add parser registry and page-accurate chunking`

完成：

- `Parser` 协议和 `ParserRegistry`。
- `.pdf`、`.docx`、`.doc`、未知后缀的明确错误映射。
- PDF 使用 PyMuPDF 单一后端。
- DOCX 页码为未知。
- 按页分块，chunk 不跨页。
- 删除页码片段猜测逻辑。
- 增加真实 PDF/DOCX 测试工厂和页码回归测试。

验证记录：

- 当时 Ruff、mypy、pytest 48 passed。
- 两页短文本不再合并为一个 chunk。
- DOCX chunk 不写入 `page_number`。

### 2026-11-22：S2 文档注册表

提交：`ed4d163 feat(documents): add persistent document registry and lifecycle API`

完成：

- SQLAlchemy 2.0 数据层。
- `documents` 三态状态机。
- 分页列表、详情、删除、重建索引。
- 删除级联 Chroma、文件、数据库。
- 兼容 `GET /api/documents/list`。
- 失败记录保留可读 `error_message`。
- ADR-004 初版。

验证记录：

- 当时 Ruff、mypy、pytest 55 passed，前端 lint、Jest 5 passed、构建成功。
- 分页、404、文件缺失、删除和 reindex 路径有测试。

### 2026-11-22：S3 会话持久化

提交：`b9aa0cb feat(chat): persist conversations and message history`

完成：

- `conversations` 与 `chat_messages`。
- 首条用户消息生成最长 60 字符标题。
- 最近历史窗口 `CHAT_HISTORY_LIMIT`。
- 服务重启后历史恢复。
- 同一会话禁止切换文档。
- RAG 失败时回滚新建会话。
- 删除文档级联清理会话和消息。
- `GET /api/chat/{id}` 与兼容旧路由。

验证记录：

- 当时后端 pytest 64 passed。
- 完整门禁记录为绿。
- 之后 S4 改动使当前工作区门禁再次变红。

### 2026-11-22：S4 安全切片开始但中断

当前未提交改动包括：

- `User` ORM 模型与用户表。
- 文档、会话 `owner_id` 外键与所有查询过滤。
- PyJWT 依赖、scrypt 密码哈希、JWT 编解码。
- 注册、登录、Bearer 认证依赖。
- 文档和聊天接口认证保护。
- 扩展名、MIME、magic bytes、大小校验。
- 用户级上传限流，登录/注册 IP 限流。
- 跨用户文档访问、伪造文件、超大文件、限流等测试。
- CORS credentials 与配置来源约束。

中断时的实际状态：

- 会话在 2026-11-22 10:01:54 被用户中止。
- 部分旧聊天测试没有同步工厂签名和 `owner_id`。
- Ruff 有 2 个导入顺序问题。
- 前端没有认证集成。
- `.env.example`、README、迁移脚本未同步。
- S4 没有提交，P1-06 不能标记 Done。

该切片还暴露了新的关键安全问题：

- Chroma chunk 没有 `owner_id`。
- 无 `document_id` 的聊天会全库检索。
- 因此仅把 SQL 资源加上 `owner_id` 不足以完成用户隔离。

### 2026-11-23：跨 Agent 知识库迁移

本次只修改文档，不修改业务代码：

- 新增六份 `docs/*.md` 知识库文档。
- 扩展现有 `AGENTS.md` 为跨 Agent 工程约定。
- 新增 `CODEBUDDY.md`。
- 同步根目录进度、架构、计划和变更记录。
- 记录当前质量门禁、未提交改动和最高优先级风险。

本次实际新建的六份知识库文档是：

- `docs/project_overview.md`。
- `docs/architecture.md`。
- `docs/development_log.md`。
- `docs/current_progress.md`。
- `docs/known_issues.md`。
- `docs/important_decisions.md`。

`AGENTS.md` 是在保留原有规范的基础上扩展跨 Agent 阅读顺序、状态标记和知识库维护规则，没有删除原有工程约定。`CODEBUDDY.md` 是 WorkBuddy 的专用入口。

文档层验收：8 个要求文件存在；14 个当前 Markdown 文件和 2 个 ADR 文件的相对链接全部可解析；`git diff --check` 无输出。当前代码门禁仍为 Ruff 2 错、pytest 72 passed / 2 failed，P4-06 不修饰或替代 S4 验收。

## 4. 已提交变更历史

| 提交 | 日期 | 主题 |
|---|---|---|
| `3c10e44` | 2026-11-19 提交时间 | 迁移基线、配置、日志、测试、部署和前端 |
| `07ec494` | 2026-11-19 | 共享 VS Code 配置 |
| `c9c734c` | 2026-11-19 | 根目录治理、架构和开发计划 |
| `dda4271` | 2026-11-19 | 跳过第三方 3.12+ stub |
| `1ab6828` | 2026-11-19 | 关闭 Chroma telemetry，固定 posthog |
| `50c7fda` | 2026-11-19 | 样本生成器和换行规范 |
| `297c7ae` | 2026-11-19 | 记录 P0 实测结果和阻塞 |
| `cfcb3be` | 2026-11-22 | VS Code 前端启动不附加浏览器 |
| `3d9a730` | 2026-11-22 | 双模板融合计划 v1.2 与 ADR-001 |
| `44d8df6` | 2026-11-22 | S1 解析器注册表与页级分块 |
| `ed4d163` | 2026-11-22 | S2 持久化文档注册表 |
| `b9aa0cb` | 2026-11-22 | S3 会话与消息持久化 |

注意：提交时间集中显示为 2026-11-19 或 2026-11-22，不代表所有设计和验证都只在提交当天完成。具体工作日期以 `CHANGELOG.md` 和会话记录为准。

## 5. 重要问题与修复链

| 问题 | 处理 | 当前状态 |
|---|---|---|
| 跨页短文本合并导致页码错误 | S1 改为按页分块 | 已修复并有回归测试 |
| `.doc` 被误当 DOCX | 注册表明确 415 | 已修复 |
| 缺少文本 PDF 返回模糊错误 | 400 + 明确文案 | 已修复 |
| 上传失败日志 `filename` 冲突 | 改 `upload_filename` | 已修复 |
| 文档列表重启丢失 | S2 SQLite 注册表 | 已修复 |
| 会话重启丢失 | S3 持久化 | 已修复 |
| Windows uvicorn 无法 accept | 配置 SelectorEventLoop | 已验证规避 |
| Chroma telemetry ERROR | 关闭遥测、固定 posthog | 已修复 |
| 有 Key 模型问答 | 无 Key | 未验证 |
| Docker/Nginx | 无 Docker | 未验证 |
| S4 前端认证断链 | 尚未集成 | 未修复 |
| 向量跨用户泄漏 | 尚未隔离 | 未修复，最高优先级 |

## 6. 需求中反复出现的约束

- 不重写项目，采用纵向切片。
- 新功能先测试，再实现。
- 每个切片同步计划、TODO 和 CHANGELOG。
- 新增依赖先登记用途、替代方案和成本。
- 关键架构取舍必须写 ADR。
- 页面引用必须可追溯，不能猜测。
- 个人/小团队开发环境优先低运维成本，不提前引入大型框架。
- 文档不能把计划项写成已完成项。

## 7. 仍未收口的开发线程

按风险排序：

1. 阻止跨用户向量检索泄漏。
2. 修复 S4 测试和 Ruff，补前端认证。
3. 增加 JWT 配置示例与数据库迁移策略。
4. 完成 S4 门禁并提交。
5. 再进入 S5 异步索引或 S6 向量治理。

## 8. 历史重建的明确限制

- 不编造未保存在代码、文档或本地会话中的用户原话。
- 本机会话包含主线程、Guardian review 子线程和分叉，不能把 review 子线程误当开发主线程。
- 某些中断消息只说明“用户主动中止”，不说明具体原因。
- 旧 `docs/baseline/` 文档描述的是上游状态，含硬编码地址和无认证说明，勿当当前状态。
- 验证数字是当时结果；接手时必须重新运行当前命令。

## 9. 2026-11-23 接管后的 P0 修复

接手方式：先读治理文档与源码，再实跑门禁，不采信"文档说已完成"。确认三处文档与代码漂移后开始修复。

### 9.1 修复内容

| 问题 | 根因 | 处理 | 证据 |
|---|---|---|---|
| `KF-003` Ruff 2 错 | S4 新增认证导入后未重排 | 按 core → db → models → services 重排 | `ruff check backend` 通过 |
| `KF-003` pytest 2 failed | 测试工厂新增 `user` / `owner_id` 参数，两个旧用例未同步 | 新增 `_user()` 工厂；重启后用 `session.get(User, id)` 取回同一用户，避免 detached 实例跨会话 | 85 passed |
| `KF-001` 向量跨用户泄漏 | chunk 无 `owner_id`；检索只在传 `document_id` 时过滤；fallback 全库 `get()` | chunk 写 `owner_id`；新增 `chunk_scope()` 统一过滤；`owner_id` 改为必填关键字参数；新增 `list_chunks()` 替代全表读 | 6 个真实 ChromaDB 隔离测试 |
| `KF-005` 认证默认 503 | 示例文件缺 JWT 与限流项 | dev 示例给占位密钥；生产缺密钥启动失败；README 补表 | 3 个配置测试 |
| `_filter_results` 死代码 | 文档误判为泄漏路径 | 复核确认不可达，删除 generic query 分支与 `STOP_WORDS` | 无行为变化，测试保持绿 |

### 9.2 关键决策

- **向量过滤必须在数据层强制**：不依赖路由已校验所有权。`owner_id` 设为必填参数，让"忘记传"变成类型/调用错误而不是静默越权。
- **生产环境快速失败**：`ENVIRONMENT=production` 且无 `JWT_SECRET_KEY` 时 `Settings` 直接抛错。宁可启动失败，也不要启动后每个受保护接口返回 503。
- **开发示例可用优先**：`backend/.env.example` 放明确标注的开发占位密钥，保证"复制示例即可注册登录"，真实密钥仍不入库。
- **存量数据不擅自删除**：新增 `scripts/migrate_chunk_ownership.py`，默认只读；`--backfill` / `--delete-orphans` 需显式调用。本机 2 条孤儿 chunk 已确认无法被任何用户命中，清理待用户确认。

### 9.3 新发现的待办

| ID | 说明 |
|---|---|
| `KF-006`（沿用编号） | `_filter_results` 在命中少于 3 条时无条件返回全部召回，距离阈值实际不生效 |
| 新增 | `_result_limit` 用子串匹配 `list`/`create`/`answer`，`checklist`、`listen` 会误触发 broad 检索 |
| 新增 | `RAGService` 为模块级单例，导入即绑定 settings，测试只能 monkeypatch |
| 新增 | `_DUMMY_PASSWORD_HASH` 在 import 时执行 scrypt，拖慢启动与测试收集 |

### 9.4 当时门禁

```text
ruff  : All checks passed
mypy  : 31 source files, no issues
pytest: 85 passed
```

注：本机需 `--basetemp=E:/KnowFlowAi/.pytest_tmp`，否则默认临时目录不可写导致收集期 ERROR（环境问题，非项目缺陷）。

## 10. 2026-11-24 模板融合续做（P2-04）

### 10.1 计划依据

模板融合不是把 `pdf-chat-main` 源码搬进仓库。`DEVELOPMENT_PLAN.md` 1.3 明确"模板只做只读分析，源码不进入本仓库"，并把每项借鉴落到任务 ID：

| 模板设计 | 任务 | 本次接手时状态 |
|---|---|---|
| 按页切分、chunk 带精确 `page` | P1-02 | Done（Codex，S1） |
| `documents` 三态与级联 | P1-03 | Done（Codex，S2） |
| `conversations` + `chat_messages`、标题自动生成 | P1-04 | Done（Codex，S3） |
| magic bytes + 扩展名校验 | P1-06 | 已实现，但 S4 未整体验收 |
| `SourceChunk` 结构化引用 | P2-04 | **Todo，本次完成** |
| SSE `start/sources/token/error/close` | P2-06 | Todo |
| `INSTRUCTION.md` / `PROJECT_REVIEW.md` 文档形态 | P4-05 | Todo |

不采纳项（FAISS + LangChain、`vs.docstore._dict`、请求内同步索引、`datetime.utcnow()`、无认证）继续按计划保持不采纳。

### 10.2 已完成内容

后端：

- `models/schemas.py`：新增 `SourceChunk`；`ChatResponse.sources`、`ChatMessageResponse.sources` 改为对象数组。
- `services/document_processor.py`：新增 `RetrievedChunk`；`search_documents` 返回 text + metadata + distance；`list_chunks` 同样返回带 metadata 的 chunk。
- `services/rag_service.py`：上下文按 `[n] 文件名, page N` 编号；`_dedupe` 后再编号；`_build_sources` 与编号同源；`SOURCE_SNIPPET_CHARS` 控制片段截断；prompt 增加引用规则与"禁止自造编号"。
- `db/models.py`：`ChatMessage.sources()` 返回字典列表，兼容历史字符串；顺带修正顶部过期 docstring。
- `services/conversation_service.py`：`record_exchange` 接收结构化来源。
- `routers/chat.py`：响应与持久化均使用 `SourceChunk`。

前端：

- `App.js`：消息携带 `sources`，渲染引用芯片（文档名 / 页码 / 片段，`<details>` 可键盘展开）。
- `App.css`：新增引用芯片样式，保持现有深色主题。

### 10.3 偏差与理由

- 计划要求 P2-04 与 P3-02"同批发布"。实际先发布最小引用芯片，让结构化引用对用户可见；Markdown、代码高亮与完整交互仍留在 P3-02。理由是原前端根本不渲染 `sources`，不补最小展示就等于只改 API 不改产品。
- P2-04 标题包含"上下文组装"，本次只做了去重与片段截断，未做 token 预算。token 预算依赖 tokenizer 与模型选择，留到 RAG 质量任务，避免现在引入未登记依赖。

### 10.4 验证

```text
ruff  : All checks passed
mypy  : 31 source files, no issues
pytest: 93 passed
前端  : ESLint 0 告警、Jest 5 passed、生产构建成功
```

新增/更新测试覆盖：编号与 `sources` 对齐、重复 chunk 只引用一次、DOCX 页码为 `null`、片段按配置截断、无来源返回空数组、历史字符串来源兼容、检索返回页码与 chunk_index。

### 10.5 仍未完成

- P2-06 SSE 流式回答（需先写 ADR-003）。
- P4-05 分级自评与零基础上手文档。
- P3-02 Markdown 与完整引用交互；P3-06 组件级测试。
- 前端认证（KF-002）仍未接通，浏览器主流程依旧 401。

## 11. 2026-11-24 P2-06 SSE 流式回答

### 11.1 前置

`DEVELOPMENT_PLAN.md` 6.1 要求“协议定稿前补 ADR-003”。先写 [ADR-003](adr/ADR-003-streaming-answer-protocol.md)，把事件序列、错误码、断开与持久化策略、线程模型、非目标定死，再改代码。

### 11.2 后端改动

| 文件 | 改动 |
|---|---|
| `app/models/events.py`（新增） | `StreamStarted` / `StreamSources` / `StreamToken` / `StreamError` / `StreamClosed` 五个 Pydantic 模型，`to_sse()` 输出 `event:` + 单行 JSON `data:` |
| `app/services/rag_service.py` | 拆出 `retrieve()`、`build_sources()`、`_build_prompt()`、`_offline_answer()`；新增 `stream_answer()` 与 `_stream_with_gemini` / `_stream_with_openai`；`query()` 改为组合前两者，行为不变 |
| `app/services/conversation_service.py` | `record_exchange()` 返回落库的助手消息，供 `close` 携带 `message_id` |
| `app/routers/chat.py` | 抽出 `_prepare_chat()` 供批量与流式共用；新增 `POST /api/chat/stream`、`_event_stream()`、`_persist_exchange()`、`_delete_empty_conversation()` |

### 11.3 关键决策与理由

- **端点用 POST 而不是 EventSource**：浏览器 `EventSource` 不能带 `Authorization` 头，也不能发 JSON body。前端必须用 `fetch` + `ReadableStream`，归 P3-02。
- **`start` 早于检索**：首 token 可能 1 秒以上，先给前端一个可用的 `conversation_id`，避免空白等待。
- **provider 只在首 token 前回退**：中途换模型会让同一条回答出现两种措辞；中途失败直接 `error`，已产出的文本照样落库。
- **生成器不复用请求会话**：FastAPI 0.106 起 `yield` 依赖在响应体发送前清理，若在生成器里继续用该 `Session` 会操作已关闭连接。改为从请求会话取 `Engine`，在生成器内开短生命周期会话。
- **断开时落库部分答案**：否则用户取消后连问题都不在历史里。零产出则删除新建会话，避免“有标题无内容”。
- **心跳帧暂不做**：由 Nginx 关闭缓冲并放宽读超时兜底，避免现在引入线程/队列桥接的复杂度。

### 11.4 验证

单元与接口测试（新增 15 个）：

- `test_stream_events.py`：帧格式、换行转义、空 token 拒绝、结构化引用、错误码校验、`close` 默认值。
- `test_chat_stream_router.py`：完整事件序列、token 拼接与落库一致、引用一致、会话复用与历史、检索失败清理、中途失败部分落库、401、越权文档 404、`owner_id` 透传。
- `test_rag_service.py`：provider 空产出跳过、首 token 前回退、中途失败抛出、离线回退。

真实 uvicorn 冒烟（临时脚本，未入库）：

```text
0.87s event: start
0.87s event: sources
1.07s event: token   tok0
1.27s event: token   tok1
...
1.89s event: close   finish_reason=complete, token_count=5
```

token 每 200ms 到达一次，证明逐块下发，不是结束后一次性返回。断连实验：收到 2 个 token 后断开 → 日志 `persisted a partial answer after the client disconnected`，库中助手消息为已产出文本；在 `retrieve` 期间断开 → 新建会话被删除，`conversations` 计数为 0。

门禁：

```text
ruff  : All checks passed
mypy  : 32 source files, no issues
pytest: 113 passed
```

### 11.5 未做与后续

- 前端消费流式端点（P3-02，仍被 KF-002 前端认证阻塞）。
- 首 token / 整段耗时指标（P4-03）；当前只看结构化日志。
- 心跳帧、断点续传、多 worker 广播。
- `POST /api/chat/`（批量）仍在事件循环内同步调用 RAG，未一并移入线程池。

## 12. 2026-11-24 KF-002 前端认证接入

### 12.1 前置

`docs/known_issues.md` KF-002 是 P3-02/P3-03/P3-04 的共同前置。`docs/important_decisions.md` 5.4 明确要求：Token 存储必须先做安全评估，不能直接写 `localStorage` 再宣称完成。因此先定存储方案（3.4 AUTH-002），再写代码。

### 12.2 改动

| 文件 | 改动 |
|---|---|
| `frontend/src/auth.js`（新增） | Token/用户读写与模块级会话、订阅通知、`buildAuthHeader`、Axios 实例、请求头注入、401 清理、`login`/`register`/`signOut`、错误文案映射 |
| `frontend/src/AuthPanel.js`（新增） | 登录/注册切换、邮箱与密码校验、确认密码、提交中禁用、`role="alert"` 错误、`role="status"` 会话过期提示 |
| `frontend/src/App.js` | 未登录只渲染认证界面；订阅会话变化；侧栏显示邮箱与退出；上传/聊天改用 `api` 客户端；401 后不再追加错误消息 |
| `frontend/src/App.css` | 认证卡片、输入框、错误/提示条、侧栏账号区样式 |
| `frontend/src/auth.test.js`（新增） | 存储、损坏载荷、订阅、请求头、401 清理、错误文案 12 例 |
| `frontend/src/App.test.js`（新增） | 静态渲染验证未登录/已登录两条分支 |
| `frontend/package.json` | Jest `moduleNameMapper` 把 `axios` 指向 CJS 构建 |

### 12.3 关键决策

- **Token 放 `localStorage`**：后端只有 60 分钟 JWT，没有 refresh 端点；内存方案刷新即登出。`sessionStorage` 的 XSS 暴露面相同且不跨标签共享，没有收益。HttpOnly Cookie 需要改认证模型（Cookie 签发 + CSRF + CORS 凭据），超出 P1-06 范围。代价与复审条件写入 AUTH-002。
- **401 只在"本来有令牌"时视为过期**：登录接口的 401 是密码错误，不能触发"会话过期"分支，否则错误提示会被登录页覆盖。
- **错误文案按状态码分类**：替换原先直接显示 `Server error: 415` 的做法，避免把后端实现细节当用户提示。
- **401 后吞掉后续错误消息**：拦截器已清空会话并回到登录页，若 `catch` 再把 `❌ Error` 塞回消息列表，重新登录后会看到一条属于上个会话的报错。
- **`.doc` 一并修正**：KF-011 的问题一只需改 `accept` 与本地校验，与认证改动同文件，顺带对齐后端 415 规则；问题二（换文档沿用旧会话）仍归 P1-08。

### 12.4 验证

前端单测（19 个）：

```text
PASS src/config.test.js
PASS src/auth.test.js
PASS src/App.test.js
Tests: 19 passed, 19 total
```

真实 uvicorn 冒烟（独立临时 SQLite / Chroma / uploads，未触碰 `backend/data`）：

```text
register            → 201 + access_token
GET /api/documents  → 401（无令牌）
GET /api/documents  → 200（带令牌，空列表）
register 重复邮箱    → 409 Email is already registered.
login 错误密码       → 401 Invalid email or password.
login 正确           → 200
POST /api/chat/      → 200（离线回答 + conversation_id）
Bearer 伪造令牌      → 401
```

门禁：

```text
ruff  : All checks passed
mypy  : 32 source files, no issues
pytest: 113 passed（JUnit：errors=0 failures=0）
eslint: 0 warnings
jest  : 19 passed
build : Compiled successfully
```

环境坑（非项目缺陷）：

- `axios@1.13` 的 `main` 指向 ESM `index.js`，Jest 27 不认识 `exports` 字段，直接报 `Cannot use import statement outside a module`。用 `moduleNameMapper` 指向 `axios/dist/node/axios.cjs` 解决，只影响测试。
- `E:/KnowFlowAi/.pytest_cache` 写入被拒（WinError 5）时，pytest 的最终汇总行会丢失；必须加 `-p no:cacheprovider` 或 `--junitxml` 才能拿到确定性结果。
- 上一次被中断的 `--basetemp` 目录会让后续全量运行在 setup 阶段成片 ERROR；换新 `--basetemp` 即恢复。

### 12.5 未做与后续

- 浏览器端 E2E（P3-06）：当前只有单测与 HTTP 冒烟，没有真实点击验证。
- 文档列表/删除（P3-03）、会话侧栏（P3-04）。
- 前端消费 `POST /api/chat/stream`（P3-02）；现在可以开始，但 Markdown 渲染必须先禁用原始 HTML 或做净化，否则 AUTH-002 记录的 XSS 代价会变成实际漏洞。
- 401 后重新登录不恢复上次会话；会话恢复属于 P3-04。
- 换文档沿用旧会话（KF-011 问题二）仍 Open。
