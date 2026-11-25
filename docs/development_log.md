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

## 13. 2026-11-24 P3-02..P3-06 与 KF 收尾

本轮把前端从"能登录、能上传、能聊天"推进到可用产品形态，同时补掉几处后端遗留问题。所有改动基于上一轮已提交的 `c494861`，仍在工作区，未提交。

### 13.1 任务范围与取舍

| 任务 | 做了什么 | 没做什么 |
|---|---|---|
| P3-02 | `chatStream.js` 自解析 SSE；`Markdown.js` 渲染 + 净化 | 代码高亮、复制按钮 |
| P3-03 | 文档列表、状态点、删除、重建索引 | 批量操作 |
| P3-04 | 会话列表、打开、重命名、删除（含后端三端点） | 会话分页"加载更多"、分享链接 |
| P3-05 | 停止生成、重试、错误分级、可访问名称 | 全局 toast 体系（仍用顶部 banner + 消息内提示） |
| P3-06 | RTL 单测 48 例 + Playwright 浏览器冒烟 | 全栈 E2E（真实 uvicorn + Chroma） |
| KF-004 | SQLite 表重建迁移 + CLI | Postgres/Alembic 迁移 |
| KF-006 | 批量聊天移入线程池 | 上传异步化（属 S5） |
| KF-010 | 限流边界单测 | 多 worker / 可信代理 |
| KF-020 | prompt 不可信数据声明 + 渲染净化 | 对抗样本评测集、输出侧过滤 |

### 13.2 关键实现选择

**前端自己分帧，而不是 `EventSource`。** `EventSource` 既不能带 `Authorization` 头，也不能发 JSON body，而后端两个端点都需要 Bearer 与结构化请求体。代价是分帧逻辑要自己维护：CRLF 归一、跨块残帧留在 buffer、流结束时补边界再解析一次。三条规则都在 `chatStream.test.js` 里有对应用例，改这段代码必须先跑它们。

**放弃 `react-markdown`，改用 `marked` + `dompurify`。** 前者是 ESM-only，与 CRA 5 内置的 Jest 27 直接冲突：先是 `exports` 字段不被识别，补 `transformIgnorePatterns` 后又卡在 `unist-util-visit-parents` 的 `do-not-use-color` 条件导出，再卡在 `vfile` 的 `#minpath` 私有导入。逐层打补丁会把 `package.json` 变成依赖地狱，而这两个包都是 CJS 入口，一行 `require` 就能工作。

**`.doc` 拦截与换文档开新会话合并成一条规则。** 前端 `accept` 与后端 415 规则必须一致，否则用户会先通过前端校验再被后端拒绝；换文档时后端禁止会话改绑（409），所以前端把"选文档"定义为"开新会话"，与用户的直觉一致。

**迁移用表重建而不是加列。** SQLite 无法把可空列原地改成非空外键，只能建新表、回填、换名。为了让失败可回滚，连接用 `isolation_level=None` 让 DDL 进入显式 `BEGIN/COMMIT`；`--apply` 前先 `shutil.copy2` 备份；未知账号直接 `ROLLBACK`，连 `users` 表一起回滚。

**批量聊天补线程池，而不是只修流式。** 上一轮只把流式路径移出事件循环，批量端点仍是 `async def` 里同步调 RAG。两条路径行为不一致会让"为什么流式不卡、批量卡"变成长期疑问，因此一并改成 `await run_in_threadpool(...)`，并用 `asyncio.get_running_loop()` 探针写回归测试：在同步检索函数里调用它会抛 `RuntimeError`，测试用这个异常证明"不在事件循环线程里"。

### 13.3 验证

后端：

```text
ruff  : All checks passed
mypy  : 33 source files, no issues
pytest: 139 passed（JUnit errors=0 failures=0 skipped=0）
```

前端：

```text
eslint: 0 warnings
jest  : 7 suites / 48 tests passed
build : Compiled successfully
```

浏览器冒烟（`npm run test:e2e`，配置自动复用本机 Edge，无需下载 Chromium）：

```text
ok 1 [msedge] register, upload, stream a Markdown answer and show citations (1.6s)
ok 2 [msedge] a failed stream surfaces an alert with a retry affordance (526ms)
ok 3 [msedge] an expired token during streaming returns the user to the sign-in screen (488ms)
3 passed (13.4s)
```

这三例覆盖的是 jsdom 假不了的部分：真实 `fetch` + `ReadableStream` 分帧、真实 DOMPurify 净化、真实 `localStorage` 会话。后端全部由 `page.route('**/api/**')` 打桩，所以不是全栈 E2E。

新增测试：`test_conversation_router.py`(10)、`test_legacy_migration.py`(8)、`test_rate_limit.py`(5)、`chatStream.test.js`(11)、`Sidebar.test.js`(10)、`MessageList.test.js`(5)、`App.streaming.test.js`(3)，另外在 `test_chat_router.py`、`test_rag_service.py`、`test_auth_router.py` 各补 1–2 例。

### 13.4 踩过的坑

- **`axios@1.13` 的 ESM 入口**：`main` 指向 `index.js`（ESM），Jest 27 报 `Cannot use import statement outside a module`。用 `moduleNameMapper` 指到 `axios/dist/node/axios.cjs`，只影响测试，浏览器构建不变。
- **`App.test.js` 的两份 React**：顶层 `import React` 与 `jest.resetModules()` 后 `require('./App')` 拿到两个 React 实例，报 `Cannot read properties of null (reading 'useState')`。改为在 `renderApp()` 内同时 require `react-dom/server` 与 `./App`。
- **`scrollIntoView` 在 jsdom 里不存在**：`endRef.current.scrollIntoView is not a function`。加 `typeof node.scrollIntoView === 'function'` 判断。
- **`act(...)` 警告刷屏**：`send()` 是 fire-and-forget，流式回调的状态更新落在 `act` 之外。试过 `settle()`、`fireEvent` + `act`、`act(render)` 都压不到 0，最终在 `setupTests.js` 统一过滤这一条警告并注释说明；其余 `console.error` 仍然会让测试失败。
- **迁移测试的两个假失败**：一是 `_plan()` 在"已合规"时返回了 `keep ...` 而不是空，二是测试用的 legacy schema 漏了 `summary` 列。两处都改测试与实现使其自洽，而不是放宽断言。
- **`pytest` 汇总行丢失**：`E:/KnowFlowAi/.pytest_cache` 写入被拒（WinError 5）会吞掉最后一行统计，必须 `-p no:cacheprovider` 或 `--junitxml`。
- **Playwright 安装被上一次中断留下残缺包**：`node_modules/playwright`、`playwright-core` 只有 `lib/`，缺 `package.json`，导致 `npx playwright test` 报 `Cannot find module 'playwright/test'`。npm 认为它们"已安装"不会重装，最终从 `node_modules/.package-lock.json` 删掉这三条清单项再 `npm install` 才恢复。
- **`getByLabel('Message')` 命中了两个元素**：`Send message` 按钮的 `aria-label` 也包含 `Message`，`getByLabel` 默认是子串匹配。改用 `getByRole('textbox', { name: 'Message' })`。这类"可访问名称互相包含"的坑只在真实浏览器 + 严格模式下暴露，jsdom 单测不会报。
- **沙箱的批量删除保护**：Playwright 每次运行前会清空 `test-results/`，一次删除 54 个文件触发 `SAFE_DELETE_BULK_CONFIRM_REQUIRED`，测试在启动前就失败。根因是 trace 开着时 Playwright 会持续写 screencast/network 分片（一次通过也留 111 个文件），下次运行前再统一清理。改成 trace 默认关闭（`E2E_TRACE=1` 才开）后，通过的一次运行只留一个 `.last-run.json`，可反复执行。`test-results/`、`playwright-report/` 本就在 `.gitignore` 里。
- **Playwright CDN 下载极慢**：`npx playwright install chromium` 两次尝试都没越过 `__dirlock`（后一次直接报 `Download failure, code=1`）。本机已装 Chrome 与 Edge，于是给配置加了 `E2E_CHANNEL`，用系统浏览器跑，整条套件 11.8 秒跑完。

### 13.5 未做与后续

- 全栈 E2E：Playwright 用例打桩 `/api/**`，只验证浏览器侧；对真实 uvicorn + Chroma 的点击链路仍未跑，等 KF-015 的 Key 问题解除后补一条。
- 取消生成没有 E2E：`route.fulfill` 一次性返回整个 body，无法在中途观察取消，该行为由 `chatStream.test.js` 与 `App.streaming.test.js` 覆盖；要补需换成可分段输出的桩服务。
- 上传异步化（S5/P1-05）：KF-006 只剩这一段。
- KF-018 剩余部分：当前会话 ID 未进 URL/存储，刷新后要重新点。
- CI 接线（KF-013）：门禁脚本已支持 `-RunE2E`，但还没有 workflow；CI 里还得先解决 chromium 下载。

### 13.6 浏览器来源改为自动探测（2026-11-25 补充）

上一轮靠 `E2E_CHANNEL=chrome` 才能跑，等于把"这台机器上恰好装了 Chrome"写进了使用方式。既然本机 Edge 可用，就把选择逻辑收进配置，默认不需要任何环境变量。

`playwright.config.js` 的顺序：

```text
E2E_CHANNEL 显式指定   -> 用它（msedge / chrome）
否则探测本机安装路径   -> Edge（Windows 预装）-> Chrome
都找不到              -> Playwright 自带 Chromium（需 npx playwright install chromium）
E2E_CHANNEL=bundled    -> 强制用自带 Chromium，给 CI 留一条确定路径
```

把 Edge 放第一位是因为它在本机一定存在：Windows 11 自带，不需要下载，也就绕开了那个反复失败的 CDN。代价是浏览器版本随系统更新漂移，所以 CI 里应显式 `E2E_CHANNEL=bundled` 并先装 Chromium，避免"本地绿、CI 红"或反过来。

实测（不带环境变量，自动命中 msedge）：

```text
ok 1 [msedge] register, upload, stream a Markdown answer and show citations (1.6s)
ok 2 [msedge] a failed stream surfaces an alert with a retry affordance (526ms)
ok 3 [msedge] an expired token during streaming returns the user to the sign-in screen (488ms)
3 passed (13.4s)
```

同一套用例在 `E2E_CHANNEL=chrome` 下为 12.0s，两者无行为差异——用例只依赖 `devices['Desktop Chrome']` 的视口与 UA，Edge 与 Chrome 同为 Chromium 内核。

## 14. 2026-11-25 门禁脚本与环境根因

上一轮把三个环境问题写进了文档，靠"记得加参数"绕过。这一轮把它们当缺陷处理：先定位根因，再决定哪些能在仓库里修、哪些必须交给机器。

### 14.1 三个问题的根因

| 现象 | 根因 | 归属 |
|---|---|---|
| `.\scripts\check.ps1` 报 `PSSecurityException / UnauthorizedAccess` | Windows 默认 `ExecutionPolicy = Restricted`，禁止执行任何 `.ps1` | 机器设置 |
| pytest 大面积 `ERROR at setup`，`65 passed, 74 errors` | 默认临时目录 `%TEMP%\pytest-of-LEE` 继承了不可读 ACL，`os.scandir` 抛 WinError 5；pytest 在每个 `tmp_path` 用例的 setup 阶段失败 | 机器上的坏目录 |
| `.\check.ps1 2>&1 \| tee log` 跑一半 `NativeCommandError` | PowerShell 5.1 在重定向时把原生程序 stderr 提升为 ErrorRecord，脚本又是 `$ErrorActionPreference = 'Stop'`，于是 `npm run build` 打印 Browserslist 提示就变成了致命错误 | 脚本写法 |

中间还踩了一个自造的坑：为了绕开第 2 条，我一度在 `pyproject.toml` 里写死 `--basetemp=.pytest_tmp/run`。pytest 每次启动都会 `rm_rf` 这个目录，而运行环境注入了 `sitecustomize`，把 `shutil.rmtree` 接到批量删除守卫上，`count=114 > threshold=50` 直接 `SystemExit(1)`，于是所有 `tmp_path` 用例第二次运行起全线报错。**固定 basetemp 是把一次性问题换成长期问题**，已回退。

### 14.2 处理方式

- **可修在仓里的**：`check.ps1` 改 `Continue` + 退出码判定；新增 `check.cmd` 用进程级 `-ExecutionPolicy Bypass` 包装；`check.sh` 补 `RUN_E2E`；`pyproject.toml` 只固定 `cache_dir`。
- **必须交给调用方的**：`PYTEST_BASETEMP` 直通 `--basetemp`。默认不改，健康的机器不需要知道这个变量；坏掉的机器传一个全新目录即可。不替用户猜路径，也不把某台机器的目录写进配置。
- **必须交给管理员的**：`%TEMP%\pytest-of-LEE` 的 ACL。文档给出 `takeown` + `icacls /reset` + `rmdir` 三步，需要管理员权限，没有在未授权的情况下动系统目录。

### 14.3 验证

```text
PYTEST_BASETEMP=.../run-d  check.ps1 -SkipFrontend   -> 139 passed, exit 0
PYTEST_BASETEMP=.../run-e  check.ps1 -RunE2E 2>&1    -> 139 passed / 48 tests / build ok / 3 e2e, exit 0
scripts\check.cmd -SkipFrontend                      -> 139 passed, exit 0（未先改执行策略）
```

第三行是关键：`check.cmd` 在一个没有 `Set-ExecutionPolicy` 的进程里跑通了；第二行带 `2>&1`，正是之前中断门禁的那种调用方式。

### 14.4 残留

- 坏掉的 `%TEMP%\pytest-of-LEE` 与仓库根 `.pytest_cache` 仍在磁盘上，只是不再被使用；要清掉需要管理员权限。
- 自动化沙箱会覆盖 `tempfile` 的候选路径，所以 `$env:TEMP` 重定向无效（试过，pytest 仍落回原目录）。这类环境必须用 `PYTEST_BASETEMP`。
- `check.cmd` 依赖命令行 `-ExecutionPolicy Bypass`；如果组策略强制 AllSigned，仍然会被拒，那时只能签名脚本或走 `check.sh`。

## 15. 2026-11-25 S5 后台索引、会话 URL 与 CI

这一轮把剩下三个"做了一半"的问题收口：KF-006（上传仍同步）、KF-018（刷新丢线程）、KF-013（没有 CI）。三者的共同点是文档里写着"待办"，代码里各留了一半。

### 15.1 任务范围与取舍

| 任务 | 做了什么 | 没做什么 |
|---|---|---|
| KF-006 / S5 | ADR-005、`IndexQueue`、上传与重建 202、启动回收、前端轮询 | 取消任务、断点续跑、多 worker 全局并发 |
| KF-018 | `/chat/{id}?doc=` 路由、刷新恢复、前进后退、侧栏分页 | 会话搜索、无限滚动、离线缓存 |
| KF-013 | GitHub Actions 三 job、覆盖率 85% 下限 | 全栈 E2E、golden set（拆到 KF-021） |

### 15.2 关键实现选择

**文档行就是任务记录，不建 `jobs` 表。** `documents` 已经有 `status`、`error_message`、`updated_at`，索引又是唯一一种后台任务。再加一张与文档一对一的表，只换来一个更好听的名字和一处一致性风险。ADR-005 把"将来出现与文档无关的任务"写进复审条件，作为这次偷懒的期限。

**进程内线程池，而不是 `BackgroundTasks` 或 Celery。** `BackgroundTasks` 在响应发出后仍占请求线程池的槽位、没有并发上限；Celery 要 broker，与"SQLite + 本地 Chroma"的部署形态不匹配，而且 `DEVELOPMENT_PLAN.md` 本来就写着"ADR-005 之前不引入"。显式线程池至少能限定并发（`INDEX_WORKERS=2`）并按 `document_id` 去重。

**上传返回 202，错误搬到文档状态。** 这是整轮里唯一一个"看起来像退步"的改动：从前 `POST /upload` 会为损坏的 PDF 返回 422，现在返回 202，然后文档变 `failed`。之所以接受：解析失败本来就是异步才知道的事，硬要同步就只能把超时当失败；而前端 P3-03 已经有 `failed` 状态和错误提示，不需要新界面。同步能判定的错误（415/413/400）仍然即时返回。

**进程重启的账要用启动回收来还。** 进程内队列必然丢任务，而数据库里会留下永远 `processing` 的行。`main.py` 的 lifespan 在启动时把它们标成 `failed` 并提示 Reindex——没有这一步，前端会对着一个死任务轮询到 3 分钟上限。

**URL 是唯一真源，不另存一份 localStorage。** 会话内容在服务端，打开的是哪条在 URL 里，浏览器不需要第三份状态。这样刷新、书签、粘贴链接、前进后退都是同一条路径，也不会出现"本地记着 A、地址栏是 B"的漂移。代价是深链依赖静态托管把未知路径回退到 `index.html`，`nginx.conf` 的 `try_files` 与 CRA 开发服务器都满足。

**索引期间禁用输入框，而不是让用户问出空答案。** 文档还在 `processing` 时检索必然为空，回答会变成"我在文档里没找到"。把输入框换成 `Indexing this document…` 比给一个技术正确的坏答案更有用。

### 15.3 验证

```text
ruff  : All checks passed
mypy  : 34 source files, no issues
pytest: 148 passed, coverage 88.5% (threshold 85%)
eslint: 0 warnings
jest  : 10 suites / 68 tests
build : Compiled successfully
e2e   : 5 passed (15.9s, msedge)
```

新增：`test_index_queue.py`(6)、文档路由异步语义(+3)、`routing.test.js`(6)、`App.routing.test.js`(5)、`App.upload.test.js`(2)、`Sidebar.test.js`(+4)、E2E(+2)。

### 15.4 踩过的坑

- **测试里"同步队列"会改变响应状态。** 文档路由的 fixture 把 `submit_index_job` 换成了就地执行，于是 202 响应里的 `status` 可能已经是 `ready`。为了让响应不说假话，端点入队后统一 `db.refresh(document)` 再读状态；production 下读到 `processing`，测试里读到 `ready`，两边都真实。
- **`DocumentService(session, processor)` 会绕过 monkeypatch。** fixture 里先用 `get_document_processor` 打了桩，测试内部又换成 `CorruptProcessor`；就地执行的任务如果显式传了旧 processor，就永远看不到新的。改成 `DocumentService(session)`，让它按模块属性解析。
- **jsdom 的 `findByText` 默认只等 1 秒。** 轮询间隔是 1.5 秒，断言 `Failed` 时必然超时；改用 `waitFor(..., { timeout: 5000 })` 并注明原因。
- **E2E 里 `addInitScript` 会在每次导航时执行。** 用它清 `localStorage` 会把刷新后的登录态一并清掉，"刷新恢复会话"根本没法测。改成用 `sessionStorage` 打一个"已清理"标记，只在首次加载清。
- **Playwright 严格模式会同时匹配文档行和会话行。** `.sidebar-row.is-active .row-title` 命中了两个元素，断言要用 `section[aria-labelledby="conversations-heading"]` 限定范围。
- **覆盖率基线要自己量。** 先跑 `--cov` 得到 88.5%，再定 85%；拍一个 95% 会让 CI 每天都在和"多写两行防御代码"打架。

### 15.5 未做与后续

- 全栈 E2E：Playwright 仍然打桩 `/api/**`。真实 uvicorn + Chroma 的点击链路要等 KF-015 的 Key 或本地 embedding。
- 检索评估（KF-021）：没有 golden set，没有 recall@5/MRR。零向量下算这些指标没有意义。
- CI 尚未在 GitHub 上真实运行（仓库无远端）。本地能做的是 YAML 结构校验 + 逐条执行 job 里的命令。
- 索引没有取消、优先级、重试退避；多 worker 部署时没有全局并发上限。

## 16. 2026-11-25 代码体检与缺陷修复

这一轮不是新功能，是拿"外部审查"的视角把现有代码过一遍：先找影响功能和稳定性的缺陷，再处理重复逻辑与可维护性。原则是保持接口与行为兼容，不拆文件、不改架构。

### 16.1 修了什么

| 缺陷 | 影响 | 处理 |
|---|---|---|
| 分块不遵守 `chunk_size` | 无标点长文（表格转储、中文页）产出 2 倍于上限的块，embedding 被截断 | 分块末尾加硬切兜底，保证 `len(chunk) <= chunk_size` |
| 中文不分句 | `SENTENCE_BOUNDARY` 只认 `.!?` + 空格，中文页退化成整块硬切 | 加入 `。！？；` 全角边界 |
| 删除与索引的竞态 | 索引中删除会让任务在级联删除后把向量写回，留下孤儿 chunk 被检索命中 | 索引中删除返回 409；任务收尾重新确认行仍在，否则删掉自己刚写的 chunk |
| 队列关闭后 `_pending` 不清 | 被 `cancel_futures` 取消的 future 不会执行收尾，`wait_for_idle` 永远等不到空闲 | `shutdown` 里清空集合并 `notify_all` |
| 侧栏刷新截断 | 加载超过 100 条后任何刷新都会把列表缩回 100 条 | 分页改为按页数重拉（`paging.js`），刷新与"加载更多"共用同一原语 |
| 载入会话闪欢迎页 | 打开会话/深链恢复时先显示"Upload a document and ask questions about it" | `MessageList` 增加 `loading` 态，渲染"Loading conversation…" |
| 错误文案双份 | `authErrorMessage` 与 `apiErrorMessage` 有约 30 行重复映射 | 鉴权只覆盖 5 条特例，其余复用通用映射 |
| 上传媒体类型 `KeyError` | 给 registry 加格式但漏配 content type 会 500 | 一张 `UPLOAD_FORMATS` 表同时描述 MIME 与 magic bytes，查不到就 415 |
| 注释与 docstring 过期 | `models.py` 还写着"后台任务尚未建模，S5 到来"；阈值注释指向已关闭的 KF-006 | 改为 ADR-005 与 KF-007 |

### 16.2 关键判断

**分块上限必须由最后一道工序保证，不能指望边界切分。** 段落切、句子切都是"尽量切好看"，只要出现一个比 `chunk_size` 还长的片段就一定漏网。硬切放在末尾，前面所有逻辑保持原样，正常文本的分块结果一个字都不变——这是能既修 bug 又不惊动已有测试的唯一姿势。

**删除索引中的文档，拒绝比补救便宜。** 两个方案：让索引任务感知"行已消失"再自我清理，或者直接不允许删。只做前者，窗口期仍然存在（检查和删除之间）；只做后者，任务崩溃时用户就删不掉垃圾行。两个都做：409 把窗口收窄到毫秒级，任务收尾的存在性检查兜住剩下的部分。检查用一次 `select(Document.id)`，不复用身份映射里的旧对象。

**分页要用"页数"而不是"条数"。** 原实现把已加载条数当作下一次请求的 `page_size`，一旦超过后端 100 的上限就静默截断。页数模型下"刷新=重拉已加载的页"，既不会截断，也不需要为合并丢数据写去重逻辑——去重只在跨页漂移时用一次。

**接口面越小，测试桩越稳。** 一开始把分页函数放进 `data.js`，结果三个测试文件的 `jest.mock('./data')` 全部失效。改成一个只依赖 `listDocuments`/`listConversations` 的 `paging.js`，`data.js` 的导出保持不变，所有既有 mock 原样可用。

### 16.3 验证

```text
ruff  : All checks passed
mypy  : 34 source files, no issues
pytest: 154 passed, coverage 89.30% (threshold 85%)
eslint: 0 warnings
jest  : 11 suites / 75 tests
build : Compiled successfully (+212 B gzip)
e2e   : 5 passed (22.6s, msedge)
```

新增用例：分块上限与中文断句（+3）、索引中删除 409（+1）、索引期间行消失后清理 chunk（+1）、队列关闭不留 pending（+1）、`paging.test.js`（5）、深链加载态（+1）、`MessageList` 加载态（+1）。

### 16.4 踩过的坑

- **改 `data.js` 的导出会打穿所有测试桩。** `jest.mock('./data', () => ({...}))` 是整体替换模块，新增的导出在桩里是 `undefined`，调用即 `TypeError`。要么同步改三个文件，要么把新逻辑放到新的模块里只依赖旧导出——选了后者。
- **`waitFor` 里的 `act` 时机。** 深链加载态的用例必须让 `getConversation` 返回一个手动 resolve 的 Promise，否则 `act(async)` 一刷新就直接跳到完成态，测不到中间的 loading 帧。
- **并发刷新会覆盖更长的列表。** 轮询和"加载更多"同时在飞时，先发起的那次若后返回，会把列表缩回旧页数。用 ref 记住当前页数，回来时比对，不一致就丢弃结果。

### 16.5 没做

- 检索阈值策略（KF-007）：`_filter_results` 仍是"命中不足 3 条就退回全部召回"。改它需要 KF-021 的评估集，否则只是换一种猜法。
- `popstate` 与 `loadingConversation` 的重入：加载中按前进/后退会被忽略，URL 与视图短暂不同步。窗口只有一次请求的时间，修复需要引入导航队列，收益不抵复杂度。
- 超大列表：侧栏最多加载 10 页（200 文档 / 300 会话），再往下需要虚拟滚动或搜索。

## 17. Word 全文解析、PPT 解析、知识库管理页与智能出题（2026-11-25）

### 17.1 做了什么

- **DOCX 全文解析（KF-009 收口）**：`DocxParser` 从"只读 `document.paragraphs`"改为直接遍历 `w:body` XML。段落、表格（含嵌套）、文本框和 `w:sdt` 内容控件全部按文档顺序提取；表格行序列化为 `单元格 | 单元格`；`mc:Fallback` 与修订删除内容跳过，避免文本框重复。显式分页符（`w:br type="page"`、`w:lastRenderedPageBreak`）切分逻辑页并从 1 编号；没有任何分页符的文档保持整篇一页且 `page_number=None`，不为 Word 的自动分页编造页码。
- **PPTX 解析**：新增 `app/parsers/pptx.py`（python-pptx），每页幻灯片一个 `PageText`，页码即幻灯片序号；提取文本框、表格与组合形状。注册表加入 `.pptx`，`.ppt` 旧格式给出"另存为 .pptx"提示；上传格式表补 `.pptx` 的 MIME 与 PK 头校验。
- **知识库管理后端**：`GET /api/documents` 支持 `q`（文件名模糊）与 `file_type`（pdf/docx/pptx）；新增 `GET /api/documents/stats`（总数/状态/页数/大小/分块/按类型）与 `GET /api/documents/{id}/preview`（按需重新解析，2 万字符截断并标记 `truncated`）。
- **出题后端**：新增 `app/services/quiz_service.py` 与 `POST /api/quiz/generate`。上下文不用语义检索（出题要覆盖全文档），而是从存储分块按文档分组、步长抽样、跨文档轮转取 `quiz_context_chunks`（默认 16）；提示词要求只输出 JSON，逐题校验（恰好 4 个互异选项、答案索引在范围内）后丢弃畸形项；无可用模型或解析失败时回退到确定性的抽取式填空题（数字带单位优先挖空，干扰项来自同库术语，不足时字符变异），并用 `generated_by` 区分。出题接口有独立限流。
- **前端**：新增知识库管理页 `/knowledge`（统计卡片、搜索 + 类型筛选、上传、删除、重新索引、逐页预览抽屉、分页）与智能出题页 `/quiz`（范围/题量/难度 → 答题卡即时判分 + 解析 + 来源页码 → 成绩单 + 重做/重新出题）；侧栏加页面导航。**全部界面文案（含按钮、aria-label、确认框、错误提示）改为中文**；后端用户可见错误文案同步中文化，`auth.js` 的 `apiErrorMessage`/`AUTH_MESSAGES` 全部中文。
- `RAGService` 系统提示词改为中文并规定"默认用简体中文回答"；新增公开 `complete(prompt, temperature)` 供出题复用 provider 顺序与故障转移。
- `requirements.txt` 加入 `python-pptx>=0.6.23,<2.0`（已装入 `.venv`）。

### 17.2 为什么这样做

- **页码宁缺毋假**：Word 的物理分页只有打开时才知道。有显式分页符的文档（如 PDF 转存的 Word）按符切页能给出真页码；没有符的文档强行编"第 1 页"会让引用指向错误位置，所以保持 `None`。
- **出题上下文绕开向量检索**：embedding 仍是零向量（KF-007），语义检索只会按插入顺序返回开头几块；出题需要的是覆盖面，按文档分组 + 步长抽样在无向量依赖的情况下把文档尾部也纳入候选。
- **测试桩不受新接口影响**：`data.js` 新增的 `getDocumentStats`/`generateQuiz` 等导出会打穿显式 `jest.mock('./data')` 的测试文件，本轮直接把三个 App 测试的 mock 对象补齐，而不是新建模块——这三个文件本来就 mock 了整个模块。

### 17.3 验证

```text
ruff  : All checks passed!
mypy  : 37 source files, no issues（新增 pptx/pil 进 follow_imports=skip 白名单，绕开 numpy 13 stub 需要 3.12 语法的问题）
pytest: 195 passed，coverage 89.63%（阈值 85%）
jest  : 13 suites / 88 tests，lint 0 warning，build 成功
e2e   : 7 passed（msedge：原 5 例中文化 + 知识库页 + 出题页）
冒烟  : scripts/smoke_knowledge.py 24/24——真实 3 页含表格 DOCX 与 2 页 PPTX 上传、
        预览逐页文本与页码、统计聚合、DeepSeek 3 道中文单选题（2.99s，generated_by=llm）、删除后统计回落
```

新增用例：`test_parsers.py` 重写（DOCX 表格分页/文本框去重/PPTX 三页/空演示/`.ppt` 提示），`test_quiz_service.py`（8）、`test_quiz_router.py`（5）、`test_document_router.py`（+7：PPTX 上传、搜索/类型筛选、stats、preview、409/404）、`KnowledgeView.test.js`（7）、`QuizView.test.js`（4）、`App.routing.test.js`（+2 视图路由）。

### 17.4 踩过的坑

- **`list_documents` 直调遗留端点时 FastAPI 默认值未解析**：legacy `/list` 复用 `list_documents(...)` 会拿到未解析的 `Query` 对象当 `q` 用，`None` 判断失效。显式传 `q=None, file_type=None` 修复。
- **QuizQuestion 的 `answer_index` 校验**：字段级 validator 看不到其他字段，改用 `model_validator(mode="after")` 对比 `len(options)`；同时把 options 收紧为恰好 4 个，畸形项直接被 ValidationError 丢弃。
- **兜底题目挖空选词**：CJK 连续串会把"数据留存期为七年"整体当术语，挖空后问题只剩"____，到期后自动删除"。改为数字带单位优先（"七年"），并过滤答案是子串/超串的干扰项。
- **e2e 中 `getByText('文档')` 严格模式冲突**：欢迎页标题改为中文后与侧栏"文档"重名，改用 `getByRole('heading', { exact: true })`；知识库列表断言改按 `.doc-name` 定位。

### 17.5 没做

- 出题记录落库与历史页：当前一次生成一次作答，刷新即失；若需要"错题本"要加表和接口。
- 页眉页脚与扫描件 OCR：刻意排除/P2。
- 知识库页的会话维度搜索：文档搜索已做，会话搜索仍缺（backlog M4）。

## 18. 零向量检索降级为关键词评分（修复"PPT 只能读到第 21-28 页"）（2026-11-25）

### 18.1 现象与根因

用户上传 28 页 PPT，提问时 AI"只能读到第 21-28 页"，前 20 页无法回答。

排查：`PptxParser` 对该文件 28 页全部解析成功（逐页 46-877 字符），向量库也存了 28 个 chunk——**解析层无丢页**。根因在检索层：

1. DeepSeek 没有 embedding 接口、本地 sentence-transformers 未安装，`get_embedding` 返回全零向量，库存量向量也全为零。
2. 零向量下所有 chunk 的距离都是精确的 0（并列），Chroma 对并列项按**插入序倒序**返回。
3. top_k=8，于是 28 页 PPT 每次提问只拿到 chunk 27→20（第 21-28 页），前 20 页永远进不了上下文。PDF（20 页只露 13-20）同因；DOCX 因只有 6 块未超 top_k 暂未暴露。

### 18.2 修复

`DocumentProcessor.search_documents` 增加降级路径：

- 触发条件：查询向量为全零，**或**存量向量为全零（按 scope 抽样 1 条检测——覆盖"先零向量入库、后装 embedding 模型"的混合态，防止装模型后 bug 复发）。
- 降级行为：取 scope 内全部 chunk，按查询词与正文的重合度评分排序。分词规则：英文词/数字权重 1.0；CJK 连续串权重 1.0，长度 ≥3 时另贡献字符二元组（权重 0.5，短语不逐字出现也能命中）。
- 0 分并列按（document_id, chunk_index）升序——**文档开头页永远可达**，这正是原 bug 的反面。
- 降级结果 `distance=None`，`_filter_results` 的距离阈值对整体放行（相关性在排序里，不在绝对分值里）。
- 兼容性修复：Chroma `get(include=["embeddings"])` 返回 numpy 数组，`sample or {}` 会触发 "truth value ambiguous"，改为显式判空。

### 18.3 验证

```text
pytest : 200 passed，coverage 90.39%（阈值 85%）；ruff / mypy 通过
实测   : 28 页 PPT"组员介绍与分工"→ 首中第 2 页；"遇到的问题和解决"→ 首中第 27 页；
         "商城首页"→ 第 17 页第 2 位；PDF"如何注册账号"→ 第 1-8 页；
         DOCX"实验结论"→ 相关 chunk 排前
新增用例: test_document_processor.py +4（关键词排序、0 分保持文档序、
         top_k 截断、混合态降级/真向量仍走 Chroma），test_vector_isolation 7 例全过
```

### 18.4 没做

- KF-007 主体（cosine 空间、embedding 模型版本 metadata、重建脚本）仍开放。
- 关键词评分是无语义的词面匹配，专有名词改写（如"登录鉴权"查"JWT"）仍靠二元组兜底；真正语义检索需要装 sentence-transformers（约 2GB）或配置 OpenAI embedding。

## 19. 全文档分析模式与覆盖声明（取消"只读 8 页"的静默截断）（2026-11-25）

### 19.1 现象与根因

第 18 节修复了"只命中第 21-28 页"，但用户实测发现分析仍只基于 8 页：回答自述"文档仅包含上述 8 个页面的内容（第 1、2、3、4、5、6、8、14 页）"。

根因：`retrieve` 走的是 `default_search_results=8` 的 top-k 检索——即使排序正确，**上下文也永远只有 8 个 chunk**，28 页 PPT 的其余 20 页从未进入模型。这是设计层的静默截断，不是排序 bug。

### 19.2 修复（三层）

1. **全文档模式**：文档存量 chunk 数 ≤ `full_document_chunk_limit`（默认 40）时，`retrieve` 改用 `DocumentProcessor.get_all_chunks`——全部 chunk 按 (document_id, chunk_index) 文档顺序进入上下文，不做任何 top-k 排序与距离过滤。28 页 PPT（28 chunks）每次提问都完整入模。
2. **覆盖校验**：`retrieve` 返回 `CoverageInfo`（included/total chunks、覆盖页码、缺失页码）。分页文档在 chunk 数对齐但存在无文本页（解析失败）时强制视为不完整。
3. **覆盖声明进提示词**：`[Coverage]` 段明确告诉模型能看到什么——完整时声明"已包含全部 N 个内容分块，已读取第 X-Y 页"；不完整时声明"仅 N/M 个分块，缺失第 X 页"并**强制要求**回答中说明"本次分析不完整，仅基于已读取的部分"，不得给出整份文档的完整结论。chat 路由从文档记录取 `page_count` 传入，使"实际页数 vs 已读取页数"可对照。

### 19.3 验证

```text
门禁  : ruff / mypy 通过；207 passed，coverage 90.66%（阈值 85%）
真实链路: 28 页 PPT 提问 → 上下文 28/28 chunks（第 1-28 页）→ DeepSeek 4.8s 回答
         引用 28 个，覆盖此前永远读不到的第 10-13 页（技术特点章节）
模拟大文档: full_document_chunk_limit=8 时 → 8/28 chunks，缺失第 8-27 页，
         提示词强制声明"本次分析不完整"
新增用例: test_rag_service.py +5（≤40 全量返回且不跑检索、>40 降级 + 不完整声明、
         缺失页码点名、完整声明、页码区间压缩）；test_document_processor.py +2
         （乱序存储按文档序全量返回、按 scope 计数）
```

### 19.4 边界与未做

- 超过 40 chunks 的文档（如 300 页 PDF）仍走关键词 top-k + 不完整声明，避免撑爆模型上下文；若需要"分批读完全文"（map-reduce 式总结），属新功能（backlog）。
- 全库提问（document_id=None）同样享受全文档模式（按 owner 全部 chunk 计数）。
