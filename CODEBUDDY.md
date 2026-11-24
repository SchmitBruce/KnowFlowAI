# CODEBUDDY.md

> WorkBuddy 与其他新 Agent 的项目接手入口
> 快照: 2026-11-24（Asia/Shanghai）
> 当前分支: `codex/p0-verification`
> 当前 HEAD: `c494861`
> 当前工作区: P3-02..P3-06 与 KF-004/KF-006/KF-010/KF-020 的未提交实现，质量门禁已绿

## 1. 先读什么

按以下顺序阅读，不要只看任务描述就改代码：

1. `CODEBUDDY.md`：本文件，先了解接手风险和工作流程。
2. `AGENTS.md`：不可违反的工程、文档和安全约定。
3. `docs/project_overview.md`：项目目标、当前可用性和目录结构。
4. `docs/architecture.md`：当前组件边界、数据流和外部依赖。
5. `docs/current_progress.md`：HEAD、工作区、测试结果和下一片任务。
6. `docs/known_issues.md`：已确认问题、风险等级和修复验收。
7. `docs/important_decisions.md`：已接受决策、未决取舍和实现偏差。
8. `docs/development_log.md`：需求演进、历史提交和证据限制。
9. `DEVELOPMENT_PLAN.md` 与 `TODO.md`：任务 ID、验收标准和当前可执行事项。
10. 与任务相关的源码、测试、配置和 ADR。

如果文档与代码冲突，以用户最新要求、当前代码和实际测试为准；完成后修正文档或记录冲突，不能静默忽略。

## 2. 项目一句话

KnowFlow AI 是一个基于 FastAPI、React、SQLite、ChromaDB 的 PDF/DOCX 文档问答项目。S1/S2/S3 与 S4（JWT、所有权、上传校验、限流、旧库迁移）已实现，前端主流程（注册 → 上传 → 流式问答 → 结构化引用 → 会话管理）可用；当前门禁 139 backend / 48 frontend 通过。剩余大头是 S5 异步索引、S6 向量治理、S7 检索评估与部署可观测性。

## 3. 当前绝对不可声称的能力

在完成验收前，禁止把以下内容写成已完成：

- “生产级多用户安全使用”：有 `owner_id` 隔离与限流，但没有 RBAC，限流是进程内计数，令牌不能服务端吊销。
- “浏览器主流程已端到端验收”：Playwright 用例打桩 `/api/**`，真实后端 + 真实模型的点击链路仍未跑。
- “Docker 可部署”：本机没有 Docker，Compose 与 Nginx 代理未运行验证。
- “真实模型问答已验证”：当前没有可用 Gemini/OpenAI Key。
- “零向量检索有语义排序”：当前 `.venv` 未安装 Sentence Transformers/torch，零向量回退只是一条可运行的链路。
- “提示注入已彻底防住”：当前是 prompt 层声明 + 渲染净化，没有对抗样本评测集。
- “上传已异步”：上传仍在请求内解析与向量化（KF-006 剩余部分）。

## 4. 开始工作前

必须执行：

```powershell
git status --short --branch
git log -5 --oneline
```

确认：

- 工作区里有本轮 P3 与 KF 的未提交改动，属于用户或前一 Agent 的工作，不要覆盖。
- 不执行 `git reset --hard`、`git checkout --`、`git add -A`。
- 不删除任何原有文件，尤其不要清理 `backend/data/`、`backend/chroma_db/`、`backend/uploads/`，除非任务明确要求且先确认范围。
- 文档任务默认只改 Markdown；业务代码、配置和测试必须由对应任务明确授权。
- 新任务应先关联 `DEVELOPMENT_PLAN.md` 的任务 ID；没有 ID 时先补计划。

## 5. 当前最高优先级

按风险排序：

1. **S5 / P1-05 / KF-006 High**：先写 ADR-005，再把上传的解析、embedding 和 Chroma 写入移出请求线程，提供 `/api/jobs/{id}` 进度查询。聊天两个端点已完成线程池化，不要再退回同步调用。
2. **S6 / P1-07 / KF-007 Medium**：显式 cosine、记录 `embedding_model`/`embedding_dim`、拒绝跨模型查询。
3. **S7 / P2-01 / KF-013 Medium**：golden set 与 recall@k/MRR 基线，同时把 Playwright 与 CI 接上。
4. **KF-018 Low**：把当前会话 ID 写进 URL 或存储，刷新后恢复；顺带做侧栏分页。
5. **KF-010 Medium**：限流换 Redis 前，先明确可信代理与 `X-Forwarded-For` 策略。

已完成、不要重复做：KF-001、KF-002、KF-003、KF-004、KF-005、KF-008、KF-011、KF-019、KF-020，以及 P2-04/P2-06/P3-01..P3-06。

## 6. 任务执行流程

1. 读取对应任务、验收标准、相关源码和测试。
2. 先写能复现缺陷的测试，或明确无法自动化的验证方式。
3. 做最小范围修改，不顺手重构无关模块。
4. 运行与风险匹配的检查：
   - 后端：`ruff`、`mypy`、`pytest`。
   - 前端：`npm run lint`、`npm test -- --watchAll=false`、`npm run build`。
   - 跨端或认证：真实后端手工验证；具备环境后加 Playwright E2E。
   - 文件、提示注入、外部 URL 或模型调用：补安全边界测试。
5. 更新 `CHANGELOG.md`、`DEVELOPMENT_PLAN.md` 对应任务状态、`TODO.md`；接口、数据流、部署变化同时更新架构文档。
6. 在交付回复中写清：改了什么、如何验证、还剩什么风险。

任务没有满足验收标准、测试未运行或环境阻塞时，只能标 `In Progress`、`Blocked` 或 `Unverified`。

## 7. 关键代码地图

| 路径 | 职责 | 交接注意 |
|---|---|---|
| `backend/app/main.py` | FastAPI 应用、CORS、中间件、路由注册 | 无状态，改动需同步 `docs/architecture.md` |
| `backend/app/core/config.py` | pydantic-settings 配置 | JWT 与限流字段已进示例；生产缺密钥启动即失败 |
| `backend/app/core/dependencies.py` | 当前用户依赖 | 未认证返回 401；缺 JWT 配置返回 503 |
| `backend/app/core/security.py` | scrypt 与 JWT | 不得记录密码或密钥 |
| `backend/app/core/rate_limit.py` | 进程内滑动窗口 | 不跨 worker，不处理可信代理（KF-010），边界有 5 个单测 |
| `backend/app/db/models.py` | User、Document、Conversation、ChatMessage | `owner_id` 为非空外键；旧库走 `scripts/migrate_s2_s3_database.py` |
| `backend/app/db/legacy_migration.py` | SQLite 表重建迁移 | 只读 `_plan()`；`--apply` 才动数据，先备份，失败整笔回滚 |
| `backend/app/models/events.py` | SSE 五个事件模型 | 改字段等于改协议，先看 ADR-003 |
| `backend/app/routers/auth.py` | 注册、登录 | 有按 IP 的滑动窗口限流 |
| `backend/app/routers/documents.py` | 上传与文档生命周期 | 上传同步索引（KF-006），必须保留 MIME/magic bytes/大小校验 |
| `backend/app/routers/chat.py` | 问答、流式回答与会话 CRUD | 检索走 `run_in_threadpool`，别退回同步调用 |
| `backend/app/services/document_processor.py` | 解析、分块、embedding、Chroma 写入/查询 | chunk 带 `owner_id`；读取必须经 `chunk_scope` |
| `backend/app/services/rag_service.py` | 检索、上下文、Gemini/OpenAI/离线回退 | `_build_prompt` 内含提示注入约束，改动需同步测试 |
| `backend/app/services/document_service.py` | 文档状态、所有权、删除/reindex 编排 | 外部存储无法参与数据库事务 |
| `backend/app/services/conversation_service.py` | 会话与消息持久化、列表/重命名/删除 | 按 owner 查询；切换文档返回 409 |
| `frontend/src/App.js` | 编排层：会话/文档/流式状态 | 只做编排，渲染细节在各组件 |
| `frontend/src/auth.js` | 会话存储、Axios 实例、401 处理 | 令牌存 `localStorage`，代价见 AUTH-002 |
| `frontend/src/chatStream.js` | `fetch` + `ReadableStream` 解析 SSE | 分帧逻辑有 11 个用例，改动必须补测 |
| `frontend/src/Markdown.js` | `marked` + `DOMPurify` 净化 | 任何 `FORBID_TAGS` 放宽都要评审 |
| `frontend/src/Sidebar.js` / `MessageList.js` / `Composer.js` | 侧栏、消息与输入区 | 可访问性属性被测试依赖，改名要同步 |
| `frontend/src/data.js` | 文档与会话 API 封装 | 路径变更需同步 README 的 API 表 |
| `frontend/tests/e2e/` | Playwright 浏览器冒烟 | 打桩 `/api/**`，不需要后端 |
| `frontend/src/config.js` | API 地址 | 必须由环境变量或同源配置提供 |
| `docs/adr/` | 正式决策 | 重大变更先新增 ADR |

## 8. 技术约束

- Python 3.11+、FastAPI、Pydantic v2、pydantic-settings、SQLAlchemy 2.x。
- 开发数据使用 SQLite 与嵌入式 ChromaDB；生产升级必须写 ADR。
- React 18 函数组件和 hooks；API 地址来自环境配置。
- 路由只做校验、调用服务和响应映射；业务逻辑放服务层。
- 外部 IO、文件解析、embedding 和模型调用必须可注入、可测试。
- 异步路由不能直接执行长阻塞操作。
- 上传文件必须校验大小、MIME、扩展名、magic bytes，并使用安全文件名。
- 用户资源查询必须同时考虑关系数据库和向量检索的所有权边界。
- 不以客户端隐藏按钮代替服务端权限校验。
- 不在日志中输出密码、Token、API Key、完整文档或用户隐私数据。

## 9. 本地启动与当前限制

后端：

```powershell
cd E:\KnowFlowAi\backend
..\.venv\Scripts\python.exe -m app.main
```

当前 `backend/.env` 没有有效 JWT 配置。临时验证认证时，只能在当前进程设置随机密钥：

```powershell
$env:JWT_SECRET_KEY = "<local-random-secret-at-least-32-characters>"
cd E:\KnowFlowAi\backend
..\.venv\Scripts\python.exe -m app.main
```

不要把真实密钥写入仓库，也不要把临时环境变量方案当成正式配置修复。正式修复应同步 `.env.example`、README、部署检查和相关测试。

前端：

```powershell
cd E:\KnowFlowAi\frontend
npm ci
Copy-Item .env.example .env.development.local
npm start
```

当前前端没有登录页和 Bearer Token，因此浏览器上传与聊天会得到 401。不要在没有完成后端和前端联调前向用户演示“完整主流程”。

## 10. 交付检查清单

- [ ] `git status` 确认没有覆盖不属于自己的改动。
- [ ] 改动范围与任务 ID 一致。
- [ ] 正常路径、失败路径、权限边界和输入边界有测试或明确验证记录。
- [ ] 后端 Ruff、mypy、pytest 结果已记录；失败不得写成通过。
- [ ] 前端 lint、测试和 build 结果已记录。
- [ ] 涉及认证时验证无 Token、失效 Token、过期 Token 和跨用户资源。
- [ ] 涉及上传时验证大小、MIME、magic bytes、路径穿越和失败清理。
- [ ] 涉及 RAG 时验证用户隔离、文档过滤、零向量策略和检索指标。
- [ ] 涉及数据库结构时提供迁移、回填和回滚/重建说明。
- [ ] 更新 `CHANGELOG.md`、`DEVELOPMENT_PLAN.md`、`TODO.md`。
- [ ] 更新 `docs/current_progress.md` 和对应知识库文档。
- [ ] 最终回复写清改动、验证、风险和下一步。

## 11. WorkBuddy 交接约定

- WorkBuddy 可以读取本文件和 `AGENTS.md`，但两者不能替代源码与测试。
- 如果任务来自另一个 Agent，先核对用户是否明确授权修改、提交或推送。
- 不把当前工作区的文件存在当作已提交事实；用 `git diff -- <path>` 查看实际改动。
- 不把本地 Codex 会话 ID 当作其他 Agent 一定能读取的资料；需要时把稳定结论写入文档。
- 如果无法确认历史、需求或环境状态，明确写“来源不足”或“未验证”，不要补写故事。
- 接手时优先留下可验证的最小成果，而不是一次性重写整个项目。
