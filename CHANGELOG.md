# Changelog

本文件记录仓库中每一次影响代码、配置、接口、部署或项目文档的变更。格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，日期使用 `Asia/Shanghai` 时区。

## [Unreleased]

### Added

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

### Changed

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
- 2026-11-19: [P0-05] 前端本地 API 地址从 `frontend/.env` 改为 `frontend/.env.development.local`，不再影响 Jest 与生产构建。
- 2026-11-19: 更新 README（VS Code 运行方式、配置表、已知限制）、ARCHITECTURE、DEVELOPMENT_PLAN 和 TODO。
- 2026-11-19: [P0-07] pyproject 为 numpy、chromadb、openai 等第三方包设置 mypy `follow_imports = "skip"`，项目仍按 Python 3.11 检查自身代码。
- 2026-11-19: [P0-08] 安装 chromadb、pymupdf、python-docx、openai、google-generativeai 与 requests，文档主链路可本地运行。

### Fixed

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

### Removed

- 暂无。

### Security

- 2026-11-09: [P1-06 部分] 上传文件名使用 basename 归一化，磁盘文件名改为 UUID，避免直接拼接用户文件名。
- 2026-11-09: [P1-06 部分] 上传写入过程执行 `MAX_UPLOAD_SIZE_MB` 限制，超限返回 413 并清理部分文件。
- 2026-11-09: [P0-04] 聊天与文档处理异常只返回通用错误，详细异常仅写服务端日志。
- 待完成：MIME、内容嗅探、认证、授权和限流仍属于 P1-06。
- 2026-11-19: [P0-08] 默认关闭 ChromaDB 匹名遥测，避免文档类业务数据相关的使用事件外发。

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

## 变更记录规则


1. 每个合并到主分支的变更都必须在本文件新增条目。
2. 条目使用日期 + 任务 ID + 结果描述，例如：`- 2026-11-09: [P0-03] 配置改为环境变量驱动。`
3. 只记录实际完成的内容，不把计划写成已完成。
4. 用户可见行为、API、数据库结构、配置项和安全修复必须单独说明。
5. 破坏性变更需要在标题旁明确标记 `BREAKING` 并给出迁移方法。
6. 发布版本时，将 `Unreleased` 内容移动到新的版本号下并填写日期。
