# KnowFlow AI 当前进度

> 快照: 2026-11-25（Asia/Shanghai）
> Git 分支: `codex/p0-verification`
> 已提交 HEAD: 以 `git log -1` 为准（本文件不写死哈希，避免被写入它的提交本身作废）
> 当前工作区: 以 `git status` 为准；本文件只描述已入库的基线
> 结论: S1–S5 全部收口；前端主流程（认证 → 上传 → 后台索引 → 流式问答 → 引用 → 刷新恢复）可用；CI 已接线

## 1. 一句话交接

项目已提交到 S5。2026-11-24 完成 P2-04 结构化引用、P2-06 SSE 流式回答、KF-002 前端认证与 P3-02..P3-06 前端切片；2026-11-25 完成 ADR-005 后台索引（KF-006）、会话 URL 路由与侧栏分页（KF-018）、GitHub Actions CI 与 85% 覆盖率门禁（KF-013）、DeepSeek 接入（KF-015），并新增 Word 全文解析 + PPT 解析（KF-009）、知识库管理页与智能出题页（界面全部中文化）。当前基线 207 backend / 88 frontend / 7 E2E；零向量检索已降级为关键词评分（development_log 18）；≤40 chunks 的文档提问走全文档模式并声明覆盖范围（development_log 19）。下一项最高优先级是 S6（cosine 与 embedding 版本治理，KF-007），之后 S7 检索评估（KF-021）。

## 2. 全局状态

| 模块 | 状态 | 证据 |
|---|---|---|
| 项目治理与文档 | 基本完成 | 根治理文档、ADR、质量脚本、跨 Agent 知识库 |
| 跨 Agent 知识库 | Done（文档层） | `P4-06`：六份 `docs/*.md`、`CODEBUDDY.md` 和 `AGENTS.md` 已建立 |
| P0 可运行基线 | In Progress | 离线主链路曾验证；Docker 与真实模型未验证 |
| S1 解析与分块 | Done | `44d8df6`，历史 48 tests passed |
| S2 文档注册表 | Done | `ed4d163`，历史 55 tests passed |
| S3 会话持久化 | Done | `b9aa0cb`，历史 64 tests passed |
| S4 认证与上传安全 | Done | 后端认证/所有权/上传校验/限流 + 前端认证 + 旧库迁移（KF-004），2026-11-24 |
| S5 异步索引 | Done | ADR-005 + `IndexQueue` + 202 上传 + 启动回收，2026-11-25；进度复用 `GET /api/documents/{id}` |
| S6 向量治理 | Todo | 无显式 cosine、无 embedding model metadata（KF-007） |
| S7 检索评估 | Todo | 无 golden set 或指标（KF-021） |
| P2-04 结构化引用 | Done | `SourceChunk` + `RetrievedChunk` + `[n]` 对齐 + 引用芯片 |
| P2-06 SSE 流式 | Done | ADR-003 + `POST /api/chat/stream` + 流式测试 + 前端消费（P3-02） |
| KF-002 前端认证 | Done | `auth.js` + `AuthPanel.js` + 认证用例 + 真实 uvicorn 冒烟 |
| 前端产品化（P3-02..P3-06） | Done | 侧栏/文档管理/会话管理/Markdown/取消重试/可访问性 + URL 路由 + 分页 |
| KF-018 会话 URL | Done | `/chat/{id}?doc=`，刷新/深链/前进后退可用，2026-11-25 |
| KF-013 CI | Done | `.github/workflows/ci.yml` 三 job + 覆盖率 85% 下限，2026-11-25 |
| KF-009 Word/PPT 全文解析 | Done | DOCX 按 body 顺序提取段落/表格/文本框/内容控件 + 显式分页符逻辑页；PPTX 逐页提取；2026-11-25 |
| 知识库管理页 `/knowledge` | Done | 统计、搜索/类型筛选、上传/删除/重建索引、逐页预览、分页；后端 `stats`/`preview` 端点 |
| 智能出题 `/quiz` | Done | `/api/quiz/generate`：LLM 生成中文单选题 + 离线抽取式兜底；前端答题判分/解析/成绩单 |
| 界面中文化 | Done | 前端全部文案（按钮/提示/确认框/aria）与后端用户可见错误均中文 |
| 部署与可观测性 | Todo/Blocked | Docker 未安装；有 CI，但无指标、备份恢复 |

## 3. Git 工作区状态

### 3.1 已提交到 HEAD

`c494861`（docs）、`fd67409`（docs）与 `2e279b2`（实现）三笔提交把 P0 修复、S4、P2-04、P2-06 与 KF-002 全部入库。

### 3.2 提交边界

实现（`2e279b2`，42 文件）与文档（`fd67409`，15 文件）分两笔提交：代码与测试自洽可回滚，文档单独成笔便于后续按切片追加；`c494861` 只更新进度文件。三笔都在这台机器上用历史提交的身份 `KnowFlow AI <dev@knowflow.local>` 完成，未写入 git 配置。

仓库**没有远端**，提交只在本地 `codex/p0-verification` 分支。

### 3.3 本轮入库内容（`0f32f25` + `1d2e366`）

`0f32f25` 提交实现与测试，`1d2e366` 提交文档；工作区现已干净。本轮内容包括 P3-02..P3-06、KF-004、KF-006、KF-010、KF-020：

- 后端：`legacy_migration.py`、`scripts/migrate_s2_s3_database.py`、会话管理端点、prompt 注入约束、批量聊天线程池化。
- 前端：`chatStream.js`、`Markdown.js`、`data.js`、`Sidebar.js`、`MessageList.js`、`Composer.js`、重写的编排层 `App.js`。
- 测试：新增 `test_conversation_router.py`(10)、`test_legacy_migration.py`(8)、`test_rate_limit.py`(5)、`chatStream.test.js`(11)、`Sidebar.test.js`(10)、`MessageList.test.js`(5)、`App.streaming.test.js`(3)。
- E2E：`frontend/playwright.config.js` + `frontend/tests/e2e/chat-pipeline.spec.js`，3 例浏览器冒烟通过（注册→上传→流式→引用、流失败重试、令牌过期回登录）；后端由 `page.route` 打桩。配置自动复用本机 Edge（无则 Chrome），不下载 Chromium。

当时留下的三项（`KF-006` 上传路径、`KF-018` 会话恢复、`KF-013` CI）已在 §3.4 收口。

### 3.4 本轮入库内容（2026-11-25）

- 后端：`docs/adr/ADR-005-background-indexing.md`、`app/services/index_queue.py`、`main.py` lifespan 回收、上传/重建索引 202、`INDEX_WORKERS` 配置。
- 前端：`routing.js`（`/chat/{id}?doc=`）、`App.js` 编排层增加 URL 同步与索引轮询、`Sidebar.js` 加载更多与失败原因、`Composer.js` 占位文案。
- 测试：`test_index_queue.py`(6)、文档路由异步语义(+3)、`routing.test.js`(6)、`App.routing.test.js`(5)、`App.upload.test.js`(2)、`Sidebar.test.js`(+4)、E2E(+2)。
- CI：`.github/workflows/ci.yml`（backend 3.11/3.13 矩阵、frontend、e2e）；`check.ps1`/`check.sh` 同步覆盖率参数。
- 文档：`DEVELOPMENT_PLAN.md`（P1-05/S5/ADR-005）、`README.md`、`docs/architecture.md`、`docs/important_decisions.md`（JOB-001/ROUTE-001/CI-001、4.7/4.8、5.3 已决）、`docs/known_issues.md`（KF-006/013/018 关闭，新增 KF-021）。

仍未做：全栈 E2E（真实 uvicorn + Chroma）与检索质量指标，见 KF-021。

### 3.5 本轮入库内容（2026-11-25 代码体检）

一次以稳定性优先的缺陷清理，不改架构、不破坏接口：

- 后端：`page_chunker.py` 硬切兜底 + 中文句读边界；`document_service.py` 索引中禁止删除（409）并在任务收尾校验行是否仍存在；`index_queue.py` 关闭时清空 `_pending`；`documents.py` 合并为 `UPLOAD_FORMATS` 单表。
- 前端：新增 `paging.js`（按页数重拉 + 单点去重），`App.js` 用页数状态并在切号时重置，`MessageList.js` 增加加载态，`auth.js` 合并重复的错误文案映射。
- 测试：`test_page_chunking.py`(+3)、`test_document_router.py`(+1)、`test_document_service.py`(+1)、`test_index_queue.py`(+1)、`paging.test.js`(5)、`App.routing.test.js`(+1)、`MessageList.test.js`(+1)。

### 3.6 本轮产出（2026-11-25 全面测试与能力盘点）

本轮不改业务代码，只做验证与盘点：

- 全链路验收：`scripts/check.sh` 退出码 0（当时 154 backend / 89.30% / 11 suites 75 tests / build / E2E 5 例）。
- 真实链路冒烟（此前从未跑过）：真实 uvicorn + 真实 PDF 上传 + 后台索引轮询 + SSE 流 + 跨用户隔离 + 重启回收，36 项断言全通过。脚本为一次性工具，**未入库**。
- 新增 `docs/backlog.md`：8 个模块 32 项能力的完成度、优先级与判断依据，并单列"无法确认的部分"。
- 记录但**未修复**的 4 项发现：前端无覆盖率门禁（实测 71.09%，`AuthPanel.js` 25.58%）、`axios@1.13.2` 命中 3 条 advisory（聚合为 high）、`DEVELOPMENT_PLAN.md` P1-01 的"损坏文件 422"已过期、`CODEBUDDY.md` §9 启动说明缺 `UVICORN_LOOP`（本机照做会 `WinError 10014`）。后两项已在 3.7 修复。

### 3.7 文档一致性修复（2026-11-25）

3.6 记下的"过期文档"集中收口，只改文档、不动业务代码：

- `DEVELOPMENT_PLAN.md`：P1-01 验收列由"损坏文件 422"改为"202 + 文档 `failed`"；5.1 的实现约定补 ADR-005 例外；§19 把"S4 当前为 In Progress、P1-06 不得标 Done"改为 S4/S5 完成记录。
- `CODEBUDDY.md` §9：补 `UVICORN_LOOP=asyncio:SelectorEventLoop` 与本机 `WinError 10014` 的识别方法，并指回 `ARCHITECTURE.md` 2.4。
- `AGENTS.md` 头部：交接快照由 2026-11-23 更新为 2026-11-25，删掉"当前工作区包含未提交的 S4 改动"，补质量基线与 `docs/backlog.md` 入口。
- `ARCHITECTURE.md`：头部状态改为 S1–S5 已入库；拓扑图与 2.1 补 `Index Queue`；2.2 已解决项打删除线并归入 S4/S5；2.5 的 P1-02 限制标注已修；2.6 补"2026-11-25 起 422 → 202 + failed"；2.9 由"未验收"改为"2026-11-24 已验收"并补后台索引行；5.1 数据流删除 `jobs` 表与 `pending`；§6 注明上传实际路径与不引入 `/api/jobs/{id}`；§9 的 ADR-005 由"待写"改为 Accepted 链接。
- `docs/architecture.md` 头部：快照由 2026-11-23 / `b9aa0cb` 未提交工作区改为 2026-11-25 / S1–S5 已提交并通过门禁，状态标记表去掉对具体提交号的依赖。

### 3.8 接入 DeepSeek（2026-11-25）

真实模型问答首次跑通，KF-015 由 Blocked 转 Resolved（DeepSeek 路径）。

- 配置：新增 `DEEPSEEK_API_KEY`、`DEEPSEEK_BASE_URL`、`DEEPSEEK_CHAT_MODEL`；新增 `LLM_PROVIDER_ORDER`（默认 `deepseek,gemini,openai`），拼错 provider 名在启动时直接报错。
- 实现：DeepSeek 复用 `openai` SDK 只换 `base_url`，客户端独立于 `DocumentProcessor.openai_client`（后者还要服务 embedding，DeepSeek 没有 embedding 端点）；`stream_answer` 与 `generate_response` 共用同一 provider 顺序；`reasoning_content` 被丢弃，不污染带引用的回答。
- 密钥只写进 `backend/.env`（gitignore），`.env.example` 只留空键名。
- 验证：单测 14 例（配置 6 + provider 8），全量 168 passed、覆盖率 89.98%；真实 HTTP 冒烟 23 项（批量 2.49s，流式首 token 0.47s，28 个 delta，事件序列 `start→sources→token→close`，多轮历史正确）。
- 脚本：真实链路冒烟固化为 `scripts/smoke_deepseek.py`，无 Key 自动跳过，数据落在 `.pytest_tmp`；需要密钥，因此不进 CI。
- 未解开的部分：embedding 仍是零向量（DeepSeek 无 embedding 端点），检索排序仍按插入序；模型调用无超时设置。KF-021 与 KF-007 不受本轮影响。



## 4. 当前质量基线

执行日期：2026-11-25（S5、KF-018、KF-013 收口之后）。

| 命令 | 结果 | 说明 |
|---|---|---|
| `python -m ruff check backend` | Pass | `All checks passed!` |
| `python -m mypy backend/app` | Pass | 34 个 source files 无问题 |
| `python -m pytest` | Pass | 207 passed，覆盖率 90.66%（阈值 85%）；本机默认临时目录不可用时加 `PYTEST_BASETEMP`，见下方环境说明 |
| `npm run lint` | Pass | 0 warning（`--max-warnings=0`） |
| `npm test -- --watchAll=false` | Pass | 13 suites，88 tests |
| `npm run build` | Pass | React production build compiled successfully |
| `npm run test:e2e` | Pass | 7 passed（自动用本机 Edge，打桩 `/api/**`；含知识库页与出题页）；默认门禁不包含，见 `-RunE2E` |
| `scripts/check.ps1 -RunE2E` | Pass | 整条门禁退出码 0（ruff/mypy/pytest+cov/eslint/jest/build/E2E）；本机需设 `PYTEST_BASETEMP`，见下方环境说明 |
| `python -m pytest --cov=app --cov-fail-under=85` | Pass | CI 使用的同一条命令，`Required test coverage of 85% reached. Total coverage: 90.66%` |
| `docker compose config` | Not run | 本机无 Docker |
| 真实 Gemini/OpenAI 问答 | Not run | 无可用 Key |

本轮新增测试分布：

```text
backend/tests/test_index_queue.py           6  （完成、去重、解析失败、删除跳过、关闭拒绝、启动回收）
backend/tests/test_document_router.py      +3  （202 先返回、索引中重建 409、队列关闭 503）
frontend/src/routing.test.js                6  （路径/查询解析、URL 构造、history 语义）
frontend/src/App.routing.test.js            5  （深链恢复、404 清 URL、地址栏同步、New Chat、后退）
frontend/src/App.upload.test.js             2  （轮询到 ready、失败原因可见）
frontend/src/Sidebar.test.js               +4  （分页按钮显示/禁用/回调、失败原因）
frontend/tests/e2e/chat-pipeline.spec.js   +2  （后台索引期间禁用输入框、刷新恢复会话）
```

代码体检新增（2026-11-25）：

```text
backend/tests/test_page_chunking.py        +3  （无标点长文不超过 chunk_size、中文句读、短文本不碎切）
backend/tests/test_document_router.py      +1  （索引中删除返回 409）
backend/tests/test_document_service.py     +1  （索引期间行消失后清掉刚写的 chunk）
backend/tests/test_index_queue.py          +1  （关闭后 pending 清空，wait_for_idle 不再挂住）
frontend/src/paging.test.js                 5  （按页重拉、跨页去重、页数上限、异常入参、会话偏移）
frontend/src/App.routing.test.js           +1  （深链解析期间显示加载态而非上传引导）
frontend/src/MessageList.test.js           +1  （loading 属性不渲染欢迎页）
```

本轮之前的测试分布（保留对照）：

```text
backend/tests/test_conversation_router.py  10  （列表/重命名/删除/越权 404）
backend/tests/test_legacy_migration.py      8  （计划只读、二次空操作、回填、回滚、外键索引）
backend/tests/test_rate_limit.py            5  （窗口边界、Retry-After、恢复、独立 key）
frontend/src/chatStream.test.js            11  （SSE 分帧、CRLF、残帧、401、取消）
frontend/src/MessageList.test.js            5  （Markdown、引用展开、streaming/cancelled/error）
frontend/src/App.streaming.test.js          3  （发送、取消、错误提示）
```

P0 修复前基线（保留对照）：

```text
Ruff: 2 个 I001（routers/chat.py、tests/test_chat_router.py）
pytest: 72 passed, 2 failed
   - test_conversation_history_survives_a_database_restart（_client_for 缺 user）
   - test_conversation_cannot_switch_documents（_document 缺 owner_id）
```

环境说明（三个都不是项目缺陷，但会让人误判门禁）：

**一、pytest 的临时目录不可用。** 默认路径是 `%TEMP%\pytest-of-LEE`，本机这个目录继承了不可读的 ACL，`os.scandir` 直接 WinError 5，于是每个用 `tmp_path` 的用例在 setup 阶段报错（表现为 `65 passed, 74 errors`，且汇总行常常被吞掉）。脚本已支持直通：

```powershell
$env:PYTEST_BASETEMP = "E:/KnowFlowAi/.pytest_tmp/run-$(Get-Date -Format HHmmss)"
.\scripts\check.ps1 -RunE2E
```

不要把 basetemp 固定成同一个目录：pytest 每次启动都会**清空**它，而本机的批量删除守卫超过 50 项就 `SystemExit(1)`，第二次运行起就会全线报错。所以 `pyproject.toml` 只固定了 `cache_dir`，没有固定 `--basetemp`。想彻底修掉根因需要管理员一次性重置那两个目录：

```powershell
takeown /f "%LOCALAPPDATA%\Temp\pytest-of-LEE" /r /d y
icacls "%LOCALAPPDATA%\Temp\pytest-of-LEE" /reset /t /c
rmdir /s /q "%LOCALAPPDATA%\Temp\pytest-of-LEE"
```

**二、PowerShell 执行策略禁止运行 .ps1。** 机器级设置，仓里改不了。用 `scripts\check.cmd`（内部 `-ExecutionPolicy Bypass -File`，只影响该进程），或在当前会话 `Set-ExecutionPolicy -Scope Process Bypass`，或改用 `bash scripts/check.sh`。

**三、`2>&1` 会伪造成失败。** Windows PowerShell 5.1 把原生程序的 stderr（Browserslist、punycode 等提示）当错误记录；脚本原先 `$ErrorActionPreference = 'Stop'`，于是 `npm run build` 明明成功也会抛 `NativeCommandError` 中断。现已改为 `Continue` 并用退出码判定，带重定向也能跑通（2026-11-25 实测）。`check.sh` 同理不受影响。

`--basetemp` 要用正斜杠或双反斜杠：单反斜杠在部分调用链上会被吞掉，生成 `E:KnowFlowAipytest_tmpgate` 这类目录。

浏览器冒烟不需要下载 Chromium：`playwright.config.js` 会依次找本机 Edge、Chrome，找不到才退回 Playwright 自带 Chromium（那时才需要 `npx playwright install chromium`）。

警告：

- `google.generativeai` 已停止维护，导入时输出 FutureWarning（见 `KF-012`）。
- 测试中 ChromaDB 触发 pydantic 2.11 弃用警告，属上游依赖。
- Browserslist 数据已过期。
- React build 输出 Node `fs.F_OK` deprecation warning。

## 5. 环境事实

| 项目 | 当前值 |
|---|---|
| OS 工作目录 | `E:\KnowFlowAi` |
| Shell | PowerShell |
| Git 分支 | `codex/p0-verification` |
| Git 远端 | 未配置 |
| Python 目标 | 3.11+ |
| `.venv` Python | 3.13.1 |
| PyJWT | 2.15.1 |
| SQLAlchemy | 2.1.9 |
| ChromaDB | 0.6.3 |
| `sentence-transformers` | `.venv` 未安装 |
| `torch` | `.venv` 未安装 |
| Docker | 未安装 |
| Gemini/OpenAI Key | 未配置/未验证 |
| `backend/.env` | 存在；未包含非空 JWT 配置 |
| Playwright 浏览器 | 未下载 Chromium（CDN 两次失败）；配置自动复用本机 Edge，无需下载 |

因 `sentence-transformers`/`torch` 未安装，当前后端会使用零向量 embedding。检索链路能运行，但语义排序不可信。

## 6. S4 完成度

### 6.1 已实现部分

认证：

- `users` 表与 `User` ORM。
- `POST /api/auth/register`。
- `POST /api/auth/login`。
- scrypt 密码哈希和常量时间比较。
- HS256 JWT，带 `sub`、`iat`、`exp`。
- Bearer 依赖和当前用户加载。
- 无效 Token 返回 401。
- 未配置 JWT 返回 503。

授权：

- 文档列表/详情/删除/reindex 按 `owner_id` 过滤。
- 会话读取和历史按 `owner_id` 过滤。
- 越权资源统一 404。
- 会话绑定文档后禁止切换，返回 409。

上传安全：

- 扩展名白名单。
- MIME 声明白名单。
- PDF/DOCX magic bytes。
- 文件大小上限。
- 安全 basename。
- UUID 存储文件名。
- 失败清理半成品文件。
- 文档状态记录 `failed` 和 `error_message`。

限流：

- 登录/注册按客户端 IP 做 60 秒滑动窗口。
- 上传按当前用户做 60 秒滑动窗口。
- 超限返回 429 和 `Retry-After`。
- 进程内实现，多 worker 不共享计数。
- 边界行为有 5 个单测固定（窗口内放行、超限、恢复、独立 key、空 key 不累积）。

迁移：

- `backend/app/db/legacy_migration.py`：只读 `_plan()` + `--apply` 才执行的表重建迁移。
- 回填 `owner_id`、重建非空外键与索引、提交后 `PRAGMA foreign_key_check`。
- `--apply` 前 `shutil.copy2` 备份；未知账号整笔回滚。
- `scripts/migrate_s2_s3_database.py` 提供 CLI，非 SQLite URL 直接拒绝。

会话管理：

- `GET /api/chat/`（`limit` 1–200、`offset`）、`PATCH /api/chat/{id}`、`DELETE /api/chat/{id}`。
- 列表用 `outerjoin` + `count` 取消息数、`selectinload` 预载文档名，摘要无 N+1。
- 重命名 1–60 字符，空白折叠；越权与不存在都返回 404。

### 6.2 未完成部分

- S6/P1-07 向量治理：cosine、`embedding_model`/`embedding_dim`、零向量策略（`KF-007`）。
- S7/P2-01 检索评估：golden set、recall@5、MRR（`KF-021`）。
- `KF-009`（DOCX 表格）、`KF-012`（`google.generativeai` 迁移）、`KF-014`（Docker 未验证）、`KF-015`（真实模型未验证）、`KF-017`（锁文件）见 `docs/known_issues.md`。
- 全栈 E2E（真实 uvicorn + Chroma）：当前 Playwright 用例打桩 `/api/**`，归 `KF-021` 的前置条件。
- CI 尚未在 GitHub 上真实运行过（仓库无远端）；本地已逐条执行 job 中的命令。
- 索引没有取消、优先级与断点续跑；多 worker 无全局并发上限（ADR-005 §5）。

### 6.3 不能声称的能力

- 不能声称“已支持生产级多用户安全使用”（无 RBAC、限流为进程内、令牌无服务端吊销）。
- 不能声称“浏览器主流程已端到端验收”：Playwright 用例打桩后端，真实后端 + 真实模型的点击链路仍未跑。
- 不能声称“Docker 可部署”。
- 不能声称“CI 已跑通”：工作流已写好并在本地逐条验证命令，但仓库无远端，尚未在 GitHub 上执行。
- 不能声称“检索质量已达标”：没有 golden set 或任何召回指标（KF-021）。
- 不能声称“后台任务可靠”：进程重启会丢任务，靠启动回收 + 手动 Reindex 兜底，没有重试或取消（ADR-005 §5）。
- 不能声称“流式首 token P95 已达标”：无可用模型 Key，未采集延迟数据，指标归 P4-03。
- 不能声称“真实模型问答已验证”。
- 不能声称“提示注入已被彻底防住”：当前是 prompt 层声明 + 渲染净化，没有对抗样本评测集。

## 7. 当前用户可见行为

### 后端直接调用

在 `backend/.env.example` 提供的开发密钥下，后端可以完成：

1. 注册。
2. 登录。
3. 用 Bearer Token 上传文档（202，随后索引）。
4. 查询/删除/重建当前用户文档。
5. 发起当前文档聊天。
6. 读取当前用户会话。

向量检索已按 `owner_id` 隔离，双用户回归测试覆盖了"猜他人 `document_id`"的场景。

### 浏览器

当前浏览器端：

- 未登录时只显示登录/注册，登录后侧栏显示邮箱并可退出。
- 界面全部为中文：导航（对话问答 / 知识库 / 智能出题）、按钮、提示、确认框与错误信息均为中文。
- 文档侧栏支持上传 PDF/DOCX/PPTX、选中、删除（二次确认）、重建索引，状态点区分 ready/processing/failed，失败行直接显示原因。
- 上传后文档显示 `Indexing`，索引完成后自动变 `Ready`，列表超过一页时有「加载更多」。
- 会话侧栏支持打开历史会话、Enter 保存重命名、Escape 取消、删除，并支持分页。
- 当前会话写在地址栏 `/chat/{id}?doc={id}`：刷新、书签、分享链接都能打开同一条线程，前进/后退可用。
- 提问走 `POST /api/chat/stream`，答案逐字出现，可点 `Stop generating` 中断，失败时消息内给出 `Retry`。
- 答案按 Markdown 渲染（表格、列表、代码块、粗体），引用以可展开芯片显示文档名与页码。
- 回答进行中禁止切换文档/会话/重命名，避免半途改上下文；索引中的文档也不能提问。
- 令牌过期或失效时自动清理并回到登录界面，提示会话过期；刷新保持登录。
- 知识库页（`/knowledge`）提供统计卡片、文件名搜索 + 类型筛选、上传、删除（二次确认）、重建索引、逐页文字预览与分页表格。
- 出题页（`/quiz`）可从单文档或全库出题，作答即时判分并展示解析与来源页码，结束后给出成绩单，支持重做与重新出题；未配置大模型时退化为抽取式填空题并明确提示。
- 仍不支持：会话搜索、无限滚动（只有「加载更多」）、离线缓存。

## 8. 下一阶段建议执行顺序

### P0：安全阻断修复（2026-11-23 已完成）

1. ~~`KF-001` 向量跨用户泄漏~~：已修复并有真实 ChromaDB 双用户回归测试。
2. ~~`KF-003` 红门禁~~：Ruff 0 错，pytest 85 passed，mypy 通过。
3. ~~`KF-005` JWT 配置~~：示例已补，生产环境缺密钥启动即失败。

### P1：完成 S4（2026-11-24 已完成）

4. ~~前端实现认证（`KF-002`）~~：2026-11-24 完成（`auth.js`、`AuthPanel.js`、真实后端冒烟）。
5. ~~前端补文档列表与删除、会话切换~~：P3-03/P3-04 完成，含后端 `GET/PATCH/DELETE /api/chat/*`。
6. ~~S2/S3 旧数据库迁移~~：`legacy_migration.py` + CLI，`--apply` 前备份、失败整笔回滚。
7. ~~浏览器端主流程点验~~：Playwright 3 例通过（打桩后端）；真实后端 + 真实模型的点击链路仍待 KF-015。
8. ~~跑完整质量门禁~~：139 backend / 48 frontend / 3 E2E 全绿。
9. ~~更新 `CHANGELOG.md`、`DEVELOPMENT_PLAN.md`、`TODO.md`~~。
10. ~~提交 S4 commit~~：`2e279b2`（实现）、`fd67409`（文档）、`c494861`（进度）。

### P2：继续原路线

11. ~~P2-04 结构化引用~~：2026-11-24 完成（`SourceChunk`、`[n]` 对齐、引用芯片）。
12. ~~P2-06 SSE 流式~~：后端与前端消费均完成（ADR-003、事件模型、断连处理、`chatStream.js`）。
13. ~~P3-02..P3-06 前端切片~~：Markdown 净化渲染、侧栏、可访问性、RTL + Playwright。
14. ~~S5/P1-05 异步索引~~：2026-11-25 完成（ADR-005、`IndexQueue`、202 + 轮询、启动回收）。
15. ~~KF-018 会话恢复~~：2026-11-25 完成（URL 路由 + 侧栏分页）。
16. ~~KF-013 CI~~：2026-11-25 完成（三 job + 85% 覆盖率下限）；RAG 评估拆到 KF-021。
17. S6：cosine、embedding metadata、零向量策略（`KF-007`）。
18. S7：golden set、recall@5、MRR（`KF-021`），同时补全栈 E2E。
19. RAG 质量：距离阈值策略、上下文 token 预算（`KF-007`）。
20. `KF-009` DOCX 表格、`KF-012` `google.genai` 迁移、`KF-017` 依赖锁文件。

## 9. 交付验收命令

修复完成后至少运行：

```powershell
.\.venv\Scripts\python.exe -m ruff check backend
.\.venv\Scripts\python.exe -m mypy backend/app
.\.venv\Scripts\python.exe -m pytest --cov=app --cov-fail-under=85   # 与 CI 同一条
cd frontend
npm run lint
npm test -- --watchAll=false
npm run build
npm run test:e2e   # 自动复用本机 Edge/Chrome；CI 需先 npx playwright install chromium
cd ..
.\scripts\check.ps1            # 默认不含 E2E
.\scripts\check.ps1 -RunE2E    # 含浏览器冒烟
```

额外的功能验收：

- 两个用户、两份不同文档。
- 用户 A 不能读取/删除/重建用户 B 文档。
- 用户 A 不传 `document_id` 时也不能检索到 B 的文本。
- 无效/过期 Token 返回 401。
- 缺失 JWT 配置不暴露敏感信息，并有明确部署提示。
- 超大、伪造 MIME、错误 magic bytes、空文件、损坏文件有回归测试。
- 前端注册、登录、上传、聊天和 401 处理有手工或自动化证据。

`P4-06` 文档层额外验证（2026-11-23）：8 个要求文件全部存在；14 个当前 Markdown 文件和 2 个 ADR 文件的相对链接全部可解析；`git diff --check` 无输出。该任务没有修改业务源码；当时尚未提交的 S4 改动已在 2026-11-24 随 `2e279b2` 入库。

## 10. 交接规则

- 新 Agent 先读 `CODEBUDDY.md` 或 `AGENTS.md`。
- 修改前执行 `git status --short --branch`。
- 不覆盖不属于自己的未提交改动。
- 不执行 `git reset --hard`、`git checkout --` 或 `git add -A`。
- 不把未提交的改动描述为已提交，也不把已提交的代码描述为已验收。
- 不开始新功能直到阻断性和 S4 质量问题有明确处理。
- `P4-06` 只负责知识库和协作文档，不代表 S4 安全实现已经完成。
- 交接给 Hermes/WorkBuddy 时，先让对方读取 `CODEBUDDY.md` 和本文件，再确认它区分了已提交、当前工作区和计划中状态。
