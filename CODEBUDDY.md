# CODEBUDDY.md

> WorkBuddy 与其他新 Agent 的项目接手入口
> 快照: 2026-11-23（Asia/Shanghai）
> 当前分支: `codex/p0-verification`
> 当前 HEAD: `b9aa0cb`
> 当前工作区: S4 认证与上传安全的未提交实现，质量门禁未通过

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

KnowFlow AI 是一个基于 FastAPI、React、SQLite、ChromaDB 的 PDF/DOCX 文档问答项目。已提交到 S3 的解析、文档注册表和会话持久化基线；S4 正在补 JWT、所有权、上传校验和限流，但当前未提交、未验收，且存在跨用户向量检索泄漏风险。

## 3. 当前绝对不可声称的能力

在完成验收前，禁止把以下内容写成已完成：

- “支持多用户安全使用”：Chroma chunk 没有 `owner_id`，不带 `document_id` 的聊天可能检索全局集合。
- “浏览器主流程可用”：前端没有注册、登录或 Bearer Token，上传和聊天会收到 401。
- “P1-06 已完成”：Ruff 和 pytest 当前为红，配置示例、迁移和前端认证未收口。
- “当前测试全绿”：2026-11-23 的实测为 Ruff 2 错、pytest 72 passed / 2 failed。
- “Docker 可部署”：本机没有 Docker，Compose 与 Nginx 代理未运行验证。
- “真实模型问答已验证”：当前没有可用 Gemini/OpenAI Key。
- “零向量检索有语义排序”：当前 `.venv` 未安装 Sentence Transformers/torch，零向量回退只是一条可运行的链路。

## 4. 开始工作前

必须执行：

```powershell
git status --short --branch
git log -5 --oneline
```

确认：

- 工作区里已有大量 S4 未提交改动，属于用户或前一 Agent 的工作，不要覆盖。
- 不执行 `git reset --hard`、`git checkout --`、`git add -A`。
- 不删除任何原有文件，尤其不要清理 `backend/data/`、`backend/chroma_db/`、`backend/uploads/`，除非任务明确要求且先确认范围。
- 文档任务默认只改 Markdown；业务代码、配置和测试必须由对应任务明确授权。
- 新任务应先关联 `DEVELOPMENT_PLAN.md` 的任务 ID；没有 ID 时先补计划。

## 5. 当前最高优先级

按风险排序：

1. **KF-001 Critical**：修复向量检索跨用户泄漏。A 用户带或不带 `document_id` 都不能返回 B 用户文本；还要覆盖初始召回为空后的 generic query fallback，避免它丢掉 `document_id` 过滤。需要双用户测试和旧向量重建方案。
2. **KF-003 High**：修复 S4 测试签名和 Ruff 导入错误，恢复后端门禁。
3. **KF-002 High**：给前端补注册、登录、Token 注入、401 清理和错误反馈。
4. **KF-004/KF-005 High**：补旧数据库迁移策略和 JWT/限流示例配置。
5. **KF-006 High**：按 ADR-005 把解析、embedding 和 RAG 移出请求线程或事件循环。

不要为了先做新功能而跳过前四项；S5 之后的任务依赖一条可验证的安全主链路。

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
| `backend/app/main.py` | FastAPI 应用、CORS、中间件、路由注册 | 当前工作区有 S4 改动 |
| `backend/app/core/config.py` | pydantic-settings 配置 | JWT 和限流字段在当前工作区；示例配置未同步 |
| `backend/app/core/dependencies.py` | 当前用户依赖 | 未认证返回 401；缺 JWT 配置返回 503 |
| `backend/app/core/security.py` | scrypt 与 JWT | 不得记录密码或密钥 |
| `backend/app/core/rate_limit.py` | 进程内滑动窗口 | 不跨 worker，不处理可信代理 |
| `backend/app/db/models.py` | User、Document、Conversation、ChatMessage | `owner_id` 变更缺少旧库迁移 |
| `backend/app/routers/auth.py` | 注册、登录 | 当前工作区 |
| `backend/app/routers/documents.py` | 上传与文档生命周期 | 上传同步索引，需 MIME/magic bytes/大小校验 |
| `backend/app/routers/chat.py` | 问答与会话读取 | `async def` 内部调用同步 RAG |
| `backend/app/services/document_processor.py` | 解析、分块、embedding、Chroma 写入/查询 | 当前 chunk 无 `owner_id`；直接依赖 Chroma |
| `backend/app/services/rag_service.py` | 检索、上下文、Gemini/OpenAI/离线回退 | 不带 `document_id` 时全集合检索，见 KF-001 |
| `backend/app/services/document_service.py` | 文档状态、所有权、删除/reindex 编排 | 外部存储无法参与数据库事务 |
| `backend/app/services/conversation_service.py` | 会话与消息持久化 | 按 owner 查询；切换文档返回 409 |
| `frontend/src/App.js` | 当前单文件 UI | 没有认证，允许 `.doc`，换文档不清旧会话 |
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
