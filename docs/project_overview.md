# KnowFlow AI 项目总览

> 知识库快照: 2026-11-25（Asia/Shanghai）
> 适用对象: Hermes、WorkBuddy、Codex 及其他接手本仓库的 AI Agent
> 当前分支: `codex/p0-verification`
> 当前代码基线: 以 `git log -1` 为准；S5 后台索引、KF-018 URL 路由与 CI 已入库
> 权威顺序: 用户最新要求 > 实际代码与测试 > `docs/current_progress.md` > 根目录治理文档 > `docs/baseline/`

## 1. 项目是什么

KnowFlow AI 是一个面向个人和小团队的文档 RAG 问答应用。用户上传 PDF、DOCX 或 PPTX，后端解析、分页分块、生成向量并写入 ChromaDB；用户提问时，系统检索文档片段，再由 DeepSeek、Gemini、OpenAI 或离线检索模式生成回答。前端提供知识库管理页与基于知识库内容的智能出题页，全部界面文案为中文。

项目来自开源 MVP `ai-document-chatbot-main`，当前目标不是重写，而是在原有 FastAPI、React、ChromaDB 主线上补齐：

- 可信的页级解析和文档生命周期。
- 持久化文档、会话、消息和用户数据。
- 上传安全、认证、授权与限流。
- 可量化的 RAG 质量、结构化引用和流式回答。
- 可测试、可部署、可观测的工程基线。

## 2. 当前可用性判断

| 能力 | 当前状态 | 说明 |
|---|---|---|
| 后端基础 API | 可用 | 健康检查、认证、文档、聊天路由均存在 |
| 认证与用户隔离 | 可用，已验收 | JWT 注册/登录、文档与会话 `owner_id` 校验、向量 `owner_id` 过滤、旧库迁移齐备 |
| 浏览器端完整主流程 | 可用 | 注册 → 上传 → 后台索引轮询 → 流式问答 → 引用 → 会话 URL 恢复；Playwright 5 例打桩后端 |
| PDF/DOCX/PPTX 上传与索引 | 后端可用，后台执行 | 上传 202 后由 `IndexQueue` 索引；PDF 有页级信息，DOCX 按显式分页符分逻辑页（无分页符则页码未知），PPTX 以幻灯片序号为页码（KF-009 已修复） |
| 文档生命周期 | 已提交并通过历史测试 | list/get/delete/reindex 已进入 S2 提交，S4 又加入 `owner_id` 过滤 |
| 会话与消息持久化 | 已提交并通过历史测试 | 服务重启后可恢复，S4 又加入用户所有权 |
| 离线检索 | 可用但有质量限制 | 本地 embedding 模型未安装时使用零向量，结果近似入库顺序 |
| 外部模型问答 | 未验证 | 当前环境没有可用 Gemini/OpenAI Key |
| Docker Compose / Nginx | 未验证 | 配置存在，但本机未安装 Docker |
| 自动化质量门禁 | 绿，且已接入 CI | Ruff、mypy 34 文件、pytest 168 passed（覆盖率 90.0%）、ESLint 0 告警、Jest 11 suites/75 tests、构建、Playwright 5 例；`.github/workflows/ci.yml` 未在 GitHub 上真实执行 |

重要结论：多用户隔离已可验收。chunk 写入 `owner_id`，所有检索路径（含有/无 `document_id` 与空召回后的 fallback）都强制过滤；旧库需要先跑 `scripts/migrate_s2_s3_database.py` 把 `owner_id` 回填成非空外键。仍未验证的是全栈 E2E（真实 uvicorn + Chroma + 真实模型）与检索质量指标，见 `docs/known_issues.md` 的 `KF-015`/`KF-021`。

## 3. 目标用户与场景

- 企业用户检索制度、手册、报告和合同。
- 教师与学生阅读论文、课件和技术资料。
- 顾问和产品人员快速理解方案、规范与知识库。
- 开发者展示 FastAPI、React、RAG、数据持久化、安全和 DevOps 综合能力。

核心用户路径：

1. 注册或登录。
2. 上传 PDF/DOCX/PPTX。
3. 查看文档状态与索引结果。
4. 基于当前文档或知识库提问。
5. 查看带页码和原文依据的回答。
6. 恢复历史会话、删除文档或重建索引。

当前第 1 和第 5 步尚未形成可用的前端闭环。

## 4. 已实现能力

以下能力按代码与测试状态区分，不能只看计划文档。

### 4.1 后端与数据

- FastAPI 应用、CORS、请求 ID 中间件、结构化日志、健康检查。
- `pydantic-settings` 环境配置与 `SecretStr` 敏感字段。
- SQLAlchemy 2.0 数据层，默认 SQLite `backend/data/knowflow.db`。
- `documents` 三态状态机：`processing`、`ready`、`failed`。
- 文档分页列表、详情、删除、重建索引和兼容别名。
- `conversations` 与 `chat_messages` 持久化、标题生成、最近历史、失败回滚、文档切换冲突。
- 用户注册、登录、scrypt 密码哈希、HS256 JWT、Bearer 认证依赖。
- 文档与会话的 `owner_id` 查询隔离；越权资源按 404 处理。
- 上传限流与认证接口限流；当前为单进程内存滑动窗口。

### 4.2 文档处理与 RAG

- `Parser` 协议、`ParserRegistry`，后缀大小写不敏感。
- `.pdf` 使用 PyMuPDF，保留真实物理页码和空白页对齐。
- `.docx` 使用 python-docx，按 body 顺序提取段落、表格、文本框与内容控件；显式分页符切分逻辑页并编号，无分页符时整篇为一页且页码未知。
- `.pptx` 使用 python-pptx，逐页提取文本框、表格与组合形状中的文字，页码为幻灯片序号。
- `.doc` 明确返回 415，不再错误交给 DOCX 解析器。
- 按页分块，chunk 不跨页，`chunk_index` 在文档内全局递增。
- chunk metadata 当前包含 `document_id`、`filename`、`chunk_index`、`upload_date`，PDF 额外包含 `page_number`。
- OpenAI embedding 优先，Sentence Transformers 回退，最终回退零向量。
- 检索支持按 `document_id` 过滤，但没有按用户过滤。
- 回答提供 Gemini、OpenAI、离线检索三级路径。

### 4.3 上传安全

当前工作区已实现：

- 扩展名白名单。
- MIME 声明校验。
- PDF `%PDF-` 与 DOCX `PK\x03\x04` 文件头校验。
- 大小上限与分块写入。
- 文件 basename 归一化，磁盘使用 UUID 文件名。
- 上传失败时删除半成品文件，并把文档状态写为 `failed`。
- 文档接口要求认证并校验所有权。

尚未完成：

- `.env.example` 没有认证配置项。
- 现有 S2/S3 数据库没有迁移脚本把可空 `owner_id` 回填并改为非空外键。
- 前端没有认证集成。
- 向量 chunk 没有 `owner_id`，无法在 Chroma 查询层隔离用户。
- 没有防病毒、宏、内容安全或提示注入回归测试。

### 4.4 前端与部署

- React 18 单页界面，支持上传、聊天、新建会话和错误提示。
- API 地址由 `REACT_APP_API_BASE_URL` 注入。
- Axios 上传和聊天设置超时。
- Nginx 配置 `/api` 反向代理、静态资源缓存和基础安全头。
- Docker Compose 配置后端与前端健康检查、SQLite/Chroma/上传文件卷。
- `scripts/check.ps1` 与 `scripts/check.sh` 汇总后端和前端质量命令。

## 5. 尚未完成能力

- 前端登录、注册、Token 生命周期、401 处理和用户会话恢复。
- 向量库用户级隔离，以及每用户可安全使用的全局聊天。
- S4 测试、Ruff、环境示例、数据库迁移与提交收口。
- 后台上传/索引任务、`jobs` 表和 `/api/jobs/{id}`。
- 显式 cosine、embedding 模型/维度 metadata、跨模型查询拒绝。
- 结构化来源、页码引用、Markdown、流式回答。
- 混合检索、rerank、golden set、recall@5、MRR 与忠实度评估。
- 文档管理界面、会话侧栏、删除、重命名、重建索引 UI。
- React Testing Library、Playwright E2E、CI/CD、trivy。
- Prometheus 指标、备份恢复演练、生产级 PostgreSQL/对象存储。
- DOCX 表格、OCR、提示注入和文件内容安全测试。
- Python 依赖锁文件。

## 6. 技术栈

| 层 | 当前技术 | 备注 |
|---|---|---|
| 后端 | Python 3.11+、FastAPI、Pydantic v2、pydantic-settings | 当前 `.venv` 实际为 Python 3.13.1 |
| 认证 | PyJWT、`hashlib.scrypt`、HTTP Bearer | S4 当前工作区，未完成验收 |
| 数据 | SQLAlchemy 2.x、SQLite | 生产 PostgreSQL 尚无迁移方案 |
| 向量 | ChromaDB 嵌入式持久化 | 当前 `.venv` 为 0.6.3 |
| 文档解析 | PyMuPDF、python-docx、python-pptx | 不支持 `.doc`/`.ppt`、扫描版 PDF OCR |
| embedding | OpenAI、Sentence Transformers、零向量兜底 | 当前环境未安装本地模型，会走零向量 |
| 生成 | Google Generative AI、OpenAI | `google.generativeai` 已停止维护 |
| 前端 | React 18、Create React App、Axios、Jest、ESLint | 没有 TypeScript、RTL、E2E 或状态管理库 |
| 部署 | Docker Compose、Nginx | 配置文件存在，运行未验证 |
| 质量 | Ruff、mypy、pytest、ESLint、Jest、React build | 当前门禁红 |

## 7. 目录结构

```text
KnowFlowAi/
  AGENTS.md                 跨 Agent 工程规范
  CODEBUDDY.md              WorkBuddy 专用接手说明
  README.md                 人类快速入口
  PROJECT_OVERVIEW.md       产品与范围入口
  ARCHITECTURE.md           当前/目标架构
  DEVELOPMENT_PLAN.md       任务 ID、切片与验收标准
  TODO.md                   当前可执行事项
  CHANGELOG.md              事实变更记录
  backend/
    app/
      core/                 配置、日志、中间件、认证依赖、限流
      db/                   SQLAlchemy engine、session、ORM 模型
      parsers/              PDF/DOCX/PPTX 解析器与注册表
      chunking/             页级分块
      services/             文档、会话、认证、RAG
      routers/              auth、documents、chat
      models/               Pydantic 请求/响应模型
    tests/                  pytest 单元与路由测试
    requirements*.txt       运行与开发依赖
    Dockerfile
  frontend/
    src/                    React 单页应用、API 配置和 Jest 测试
    nginx.conf
    Dockerfile
  docs/
    adr/                    已接受架构决策
    baseline/               原始开源项目旧文档，可能已过期
    screenshots/            原始界面截图
    project_overview.md     本跨 Agent 知识库入口
    architecture.md
    development_log.md
    current_progress.md
    known_issues.md
    important_decisions.md
  infra/                    当前为空目录
  tests/                    当前为空目录
  scripts/                  质量门禁与样本文档生成
  docker-compose.yml
  .vscode/                  共享开发任务与调试配置
```

## 8. 本地启动

### 8.1 依赖

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements-dev.txt
Copy-Item backend\.env.example backend\.env
```

注意：共享 npm 缓存可能位于仓库外。Codex 桌面环境下如果 `node_modules` 已存在，优先复用而不是重新安装。

### 8.2 当前认证配置缺口

`backend/.env.example` 尚未加入 `JWT_SECRET_KEY`。没有该值时，注册、登录和受保护接口会返回：

```text
503 {"detail":"Authentication is not configured."}
```

本地临时启动可在当前 PowerShell 进程设置至少 32 个字符的随机值，不要写入仓库：

```powershell
$env:JWT_SECRET_KEY = "<local-random-secret-at-least-32-characters>"
cd backend
..\.venv\Scripts\python.exe -m app.main
```

这只是临时验证方式。正式修复应把配置项加入 `.env.example`、README 和生产部署检查，并增加缺失密钥时的启动/健康检查策略测试。

### 8.3 后端

```powershell
cd E:\KnowFlowAi\backend
..\.venv\Scripts\python.exe -m app.main
```

默认地址为 `http://127.0.0.1:8000`，Swagger 为 `http://127.0.0.1:8000/docs`。

Windows 上若出现 `Accept failed on a socket` / `WinError 10014`，在 `backend/.env` 设置：

```text
UVICORN_LOOP=asyncio:SelectorEventLoop
```

### 8.4 前端

```powershell
cd E:\KnowFlowAi\frontend
npm ci
Copy-Item .env.example .env.development.local
npm start
```

当前前端只能显示页面并发送无认证请求。后端 S4 已保护文档和聊天接口，所以上传与聊天会失败。不要向用户声称前端主流程可用，除非先完成认证集成并用真实后端验证。

### 8.5 质量命令

```powershell
.\scripts\check.ps1
```

分项命令：

```powershell
.\.venv\Scripts\python.exe -m ruff check backend
.\.venv\Scripts\python.exe -m mypy backend/app
.\.venv\Scripts\python.exe -m pytest
cd frontend
npm run lint
npm test -- --watchAll=false
npm run build
```

2026-11-23 实际结果见 `docs/current_progress.md`。

## 9. 文档阅读顺序

新 Agent 建议按以下顺序阅读：

1. `CODEBUDDY.md` 或 `AGENTS.md`
2. `docs/project_overview.md`
3. `docs/architecture.md`
4. `docs/current_progress.md`
5. `docs/known_issues.md`
6. `docs/important_decisions.md`
7. `docs/development_log.md`
8. 与任务相关的源码和测试

`docs/baseline/` 是原始开源项目遗留文档，含旧 API、旧目录和硬编码地址，不可直接作为当前实现说明。

## 10. 维护规则

- 每次实现变更同步更新 `CHANGELOG.md`、`DEVELOPMENT_PLAN.md`、`TODO.md`。
- 架构、数据流、接口、部署变化同步更新 `docs/architecture.md` 和根 `ARCHITECTURE.md`。
- 修复已知问题时更新 `docs/known_issues.md` 状态和回归测试证据。
- 接受或变更关键取舍时更新 `docs/important_decisions.md`，正式决策应新增 ADR。
- 进度和测试数字必须以当天实际执行为准，不得沿用旧快照。
- 不确定的信息标注“未验证”或“来源不足”，不得补写开发历史。
