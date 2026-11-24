# KnowFlow AI 当前进度

> 快照: 2026-11-24 17:05（Asia/Shanghai）
> Git 分支: `codex/p0-verification`
> 已提交 HEAD: `b9aa0cb`
> 当前工作区: 含 S4 未提交实现、P0 修复、P2-04 结构化引用、P2-06 流式回答与 KF-002 前端认证
> 结论: P0 门禁全绿、向量层已隔离、前端认证已接通；S4 只剩旧库迁移（KF-004）

## 1. 一句话交接

项目已提交到 S3，S4 的 JWT、所有权、上传安全与限流写在当前工作区。2026-11-23 完成 P0 收口（门禁 85 passed、向量按 `owner_id` 隔离、JWT 配置示例与生产快速失败），2026-11-24 完成 P2-04 结构化引用、P2-06 SSE 流式回答与 KF-002 前端认证（113 backend / 19 frontend passed）。下一步最高优先级是 KF-004 旧库迁移策略，之后前端可继续 P3-02 流式渲染。

## 2. 全局状态

| 模块 | 状态 | 证据 |
|---|---|---|
| 项目治理与文档 | 基本完成 | 根治理文档、ADR、质量脚本、跨 Agent 知识库 |
| 跨 Agent 知识库 | Done（文档层） | `P4-06`：六份 `docs/*.md`、`CODEBUDDY.md` 和 `AGENTS.md` 已建立，入口链接待最终校验 |
| P0 可运行基线 | In Progress | 离线主链路曾验证；Docker 与真实模型未验证 |
| S1 解析与分块 | Done | `44d8df6`，历史 48 tests passed |
| S2 文档注册表 | Done | `ed4d163`，历史 55 tests passed |
| S3 会话持久化 | Done | `b9aa0cb`，历史 64 tests passed |
| S4 认证与上传安全 | In Progress（仅剩迁移） | 后端认证/所有权/上传校验/限流已绿；前端认证已接通；无旧库迁移 |
| S5 异步索引 | Todo | 无 jobs 表、无 worker、无进度接口 |
| S6 向量治理 | Todo | 无显式 cosine、无 embedding model metadata |
| S7 检索评估 | Todo | 无 golden set 或指标 |
| P2-04 结构化引用 | Done | `SourceChunk` + `RetrievedChunk` + `[n]` 对齐 + 引用芯片，2026-11-24 门禁 93 passed |
| P2-06 SSE 流式 | Done（后端） | ADR-003 + `POST /api/chat/stream` + 15 个流式测试；前端消费归 P3-02 |
| KF-002 前端认证 | Done | `auth.js` + `AuthPanel.js` + 19 个前端用例 + 真实 uvicorn 冒烟，2026-11-24 |
| 前端产品化 | In Progress | 已能登录、上传、聊天；仍是单文件 App.js，无文档列表/会话侧栏/流式渲染 |
| 部署与可观测性 | Todo/Blocked | Docker 未安装，无 CI、指标、备份恢复 |

## 3. Git 工作区状态

### 3.1 已提交到 HEAD

已提交代码包含：

- 页级 PDF/DOCX 解析与分块。
- SQLAlchemy 文档注册表。
- 文档生命周期 API。
- 会话与消息持久化。
- 兼容旧 API。
- 基础日志、配置、前端、Docker 和测试。

### 3.2 当前未提交改动

修改文件：

```text
backend/app/core/config.py
backend/app/db/models.py
backend/app/main.py
backend/app/models/schemas.py
backend/app/routers/chat.py
backend/app/routers/documents.py
backend/app/services/conversation_service.py
backend/app/services/document_service.py
backend/app/services/document_processor.py
backend/app/services/rag_service.py
backend/requirements.txt
backend/tests/test_chat_router.py
backend/tests/test_config.py
backend/tests/test_conversation_service.py
backend/tests/test_document_processor.py
backend/tests/test_document_router.py
backend/tests/test_document_service.py
backend/tests/test_rag_service.py
backend/.env.example
.env.example
README.md
frontend/src/App.js
frontend/src/App.css
frontend/package.json
frontend/nginx.conf
```

新增文件：

```text
backend/app/core/dependencies.py
backend/app/core/rate_limit.py
backend/app/core/security.py
backend/app/routers/auth.py
backend/app/services/auth_service.py
backend/tests/test_auth_router.py
backend/tests/test_auth_service.py
backend/tests/test_vector_isolation.py
backend/app/models/events.py
backend/tests/test_stream_events.py
backend/tests/test_chat_stream_router.py
frontend/src/auth.js
frontend/src/AuthPanel.js
frontend/src/auth.test.js
frontend/src/App.test.js
docs/adr/ADR-003-streaming-answer-protocol.md
scripts/migrate_chunk_ownership.py
```

`P4-06` 文档层已完成：新增 `docs/important_decisions.md`、`CODEBUDDY.md` 和五份知识库文件，并修改 `AGENTS.md`、根目录治理文档与根 `ARCHITECTURE.md`。接手前仍必须重新运行 `git status`，不要假设文件清单保持不变。

### 3.3 工作区定性

当前 S4 后端与前端认证均已收口，只差迁移：

- 主体代码通过 mypy。
- 认证和多数安全路径有测试。
- 聊天测试工厂已同步用户上下文。
- Ruff 与 pytest 全绿。
- 配置示例已补 JWT 与限流项，生产环境缺密钥时启动即失败。
- 向量层已实现 `owner_id` 强制隔离并有真实 ChromaDB 回归测试。
- 结构化引用已落地：`sources` 为对象数组，`[n]` 与下标对齐，旧字符串来源可兼容读取。
- SSE 流式回答已落地：`POST /api/chat/stream` 复用同一套鉴权与检索，断开时部分答案落库；前端尚未消费。
- 前端已接入认证：未登录只显示登录/注册，登录后统一注入 Bearer，401 清空会话并回到登录。
- 数据库仍无迁移（`KF-004`），当前开发库为重建库。

## 4. 当前质量基线

执行日期：2026-11-24（KF-002 之后）。

| 命令 | 结果 | 说明 |
|---|---|---|
| `python -m ruff check backend` | Pass | `All checks passed!` |
| `python -m mypy backend/app` | Pass | 32 个 source files 无问题 |
| `python -m pytest` | Pass | 113 passed（JUnit `errors=0 failures=0`）；需加 `--basetemp` 与 `-p no:cacheprovider`，见下方环境说明 |
| `npm run lint` | Pass | 0 warning |
| `npm test -- --watchAll=false` | Pass | 3 suites，19 tests |
| `npm run build` | Pass | React production build compiled successfully |
| `docker compose config` | Not run | 本机无 Docker |
| 真实 Gemini/OpenAI 问答 | Not run | 无可用 Key |
| Playwright E2E | Not available | 未建立 |

P0 修复前基线（保留对照）：

```text
Ruff: 2 个 I001（routers/chat.py、tests/test_chat_router.py）
pytest: 72 passed, 2 failed
   - test_conversation_history_survives_a_database_restart（_client_for 缺 user）
   - test_conversation_cannot_switch_documents（_document 缺 owner_id）
```

环境说明：在本机沙箱/受限权限下，pytest 默认临时目录不可写会导致收集期 ERROR。使用
`--basetemp=E:/KnowFlowAi/.pytest_tmp` 可正常执行。另外 `E:\KnowFlowAi\.pytest_cache` 写入被拒（WinError 5），
pytest 会吞掉最终汇总行；加 `-p no:cacheprovider` 或 `--junitxml` 可拿到确定性结果。两者都是环境问题，不是项目缺陷，但换 Agent 或 CI 时会复现。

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

### 6.2 未完成部分

- S2/S3 旧数据库迁移脚本或书面重建策略（`KF-004`，当前最高优先级）。
- 文档列表/删除、会话侧栏等前端管理界面（P3-03/P3-04）。
- 前端消费 SSE 与 Markdown 渲染（P3-02）。
- 补登录/注册/上传限流边界测试，确认 `Retry-After` 和窗口恢复。
- 提示注入和文件内容安全测试（`KF-020`）。
- 浏览器端 E2E（P3-06）；当前认证证据为单测 + HTTP 冒烟，无真实点击验证。
- 提交 S4。

### 6.3 不能声称的能力

- 不能声称“已支持生产级多用户安全使用”（无 RBAC、限流为进程内、令牌无服务端吊销）。
- 不能声称“前端主流程已端到端验收”（无浏览器 E2E、无文档列表与会话侧栏）。
- 不能声称“P1-06 已完成”（迁移未收口）。
- 不能声称“Docker 可部署”。
- 不能声称“流式首 token P95 已达标”：无可用模型 Key，未采集延迟数据，指标归 P4-03。
- 不能声称“真实模型问答已验证”。

## 7. 当前用户可见行为

### 后端直接调用

在 `backend/.env.example` 提供的开发密钥下，后端可以完成：

1. 注册。
2. 登录。
3. 用 Bearer Token 上传文档。
4. 查询/删除/重建当前用户文档。
5. 发起当前文档聊天。
6. 读取当前用户会话。

向量检索已按 `owner_id` 隔离，双用户回归测试覆盖了"猜他人 `document_id`"的场景。

### 浏览器

当前浏览器端：

- 能加载页面，未登录时显示登录/注册表单。
- 能注册、登录，登录后侧栏显示邮箱并可退出。
- 上传与聊天自动带 `Authorization`，PDF/DOCX 可上传，`.doc` 在前端即被拦下。
- 令牌过期或失效时自动清理并回到登录界面，提示会话过期。
- 刷新页面保持登录（令牌存 `localStorage`）。
- 仍不能查看文档列表、删除文档、切换历史会话，也不能流式显示回答。

## 8. 下一阶段建议执行顺序

### P0：安全阻断修复（2026-11-23 已完成）

1. ~~`KF-001` 向量跨用户泄漏~~：已修复并有真实 ChromaDB 双用户回归测试。
2. ~~`KF-003` 红门禁~~：Ruff 0 错，pytest 85 passed，mypy 通过。
3. ~~`KF-005` JWT 配置~~：示例已补，生产环境缺密钥启动即失败。

### P1：完成 S4（进行中）

4. ~~前端实现认证（`KF-002`）~~：2026-11-24 完成（`auth.js`、`AuthPanel.js`、19 个前端用例、真实后端冒烟）。
5. 前端补文档列表与删除、会话切换，使主流程真正可用（P3-03/P3-04）。
6. S2/S3 旧数据库迁移脚本或书面重建策略（`KF-004`）。
7. Docker 或本地真实后端完成注册 -> 上传 -> 聊天验证（浏览器部分待 E2E）。
8. 跑完整质量门禁。
9. 更新 `CHANGELOG.md`、`DEVELOPMENT_PLAN.md`、`TODO.md`。
10. 提交一个清晰的 S4 commit。

### P2：继续原路线

11. ~~P2-04 结构化引用~~：2026-11-24 完成（`SourceChunk`、`[n]` 对齐、引用芯片）。
12. ~~P2-06 SSE 流式~~：2026-11-24 完成后端（ADR-003、事件模型、断连处理、Nginx 关闭缓冲）；前端消费 P3-02，认证前置已解除。
13. RAG 质量：距离阈值策略、上下文 token 预算、失败重试（`KF-006`/`KF-007`）。
14. S5：ADR-005、后台索引和 jobs。
15. S6：cosine、embedding metadata、零向量策略。
16. S7：golden set 与检索指标。
17. P2/P3：Markdown 渲染、流式前端与 E2E。

## 9. 交付验收命令

修复完成后至少运行：

```powershell
.\.venv\Scripts\python.exe -m ruff check backend
.\.venv\Scripts\python.exe -m mypy backend/app
.\.venv\Scripts\python.exe -m pytest
cd frontend
npm run lint
npm test -- --watchAll=false
npm run build
cd ..
.\scripts\check.ps1
```

额外的功能验收：

- 两个用户、两份不同文档。
- 用户 A 不能读取/删除/重建用户 B 文档。
- 用户 A 不传 `document_id` 时也不能检索到 B 的文本。
- 无效/过期 Token 返回 401。
- 缺失 JWT 配置不暴露敏感信息，并有明确部署提示。
- 超大、伪造 MIME、错误 magic bytes、空文件、损坏文件有回归测试。
- 前端注册、登录、上传、聊天和 401 处理有手工或自动化证据。

`P4-06` 文档层额外验证（2026-11-23）：8 个要求文件全部存在；14 个当前 Markdown 文件和 2 个 ADR 文件的相对链接全部可解析；`git diff --check` 无输出。该任务没有修改业务源码，工作区中原有 S4 代码改动仍按未提交、未验收处理。

## 10. 交接规则

- 新 Agent 先读 `CODEBUDDY.md` 或 `AGENTS.md`。
- 修改前执行 `git status --short --branch`。
- 不覆盖不属于自己的未提交改动。
- 不执行 `git reset --hard`、`git checkout --` 或 `git add -A`。
- 不把当前工作区描述为已提交或已验收。
- 不开始新功能直到阻断性和 S4 质量问题有明确处理。
- `P4-06` 只负责知识库和协作文档，不代表 S4 安全实现已经完成。
- 交接给 Hermes/WorkBuddy 时，先让对方读取 `CODEBUDDY.md` 和本文件，再确认它区分了已提交、当前工作区和计划中状态。
