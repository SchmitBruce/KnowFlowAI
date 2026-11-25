# KnowFlow AI 项目总览

> 文档状态: 执行中 | 最后更新: 2026-11-25 | 当前阶段: Phase 1 完成（S1–S5）+ Phase 2/3 前端切片与 CI 完成

## 0. 当前结论

- 原始开源项目已经迁入 `backend/`、`frontend/`、`docs/` 和根目录部署文件。
- S1 页级解析、S2 文档注册表、S3 会话持久化、S4 认证与上传安全均已提交；P2-04/P2-06 在 `2e279b2`/`fd67409`。
- S5 已完成：ADR-005 后台索引，上传/重建返回 202，`IndexQueue` 在进程内线程池执行，启动时回收中断任务。
- 2026-11-25 实测：Ruff 干净、mypy 34 个文件无问题、pytest 148 passed（覆盖率 88.5%）、ESLint 0 告警、Jest 10 suites / 68 tests、生产构建通过、Playwright 5 例通过。
- `KF-001`（向量跨用户泄漏）已修复：chunk 写入 `owner_id`，所有检索路径强制过滤。
- 前端主流程可用：注册 → 上传 → 后台索引 → 流式问答 → 结构化引用 → 会话 URL 恢复；Playwright 打桩后端，全栈 E2E 仍未跑。
- CI 已接线（`.github/workflows/ci.yml`），但仓库无远端，尚未在 GitHub 上真实执行。
- Docker/Nginx 与有 Key 模型问答仍受环境阻塞；检索质量仍无指标（KF-021）。

完整的当前状态、证据和交接顺序见 [docs/project_overview.md](docs/project_overview.md) 与 [docs/current_progress.md](docs/current_progress.md)。

## 1. 项目定位

KnowFlow AI 是一个面向个人与团队文档场景的 RAG 知识问答应用。用户可以上传 PDF/DOCX 文档，通过自然语言检索、总结、出题和引用原文；项目目标是基于开源 MVP 演进为可部署、可测试、可观测、安全的工程化产品，同时形成完整的求职项目证据链。

## 2. 解决的问题

传统文档检索依赖关键词与人工翻阅，长文档存在以下问题：

- 信息定位慢，跨页内容难以快速建立上下文。
- 通用大模型不了解私有文档，直接回答容易产生幻觉。
- 普通向量问答缺少页码、原文依据和可验证引用。
- 文档处理、会话管理和服务运维缺少工程化支撑。

KnowFlow AI 通过文档解析、块级向量化、相关片段检索和大模型生成，将回答约束在用户上传的资料范围内，并逐步补齐来源引用、文档生命周期和可观测能力。

## 3. 目标用户

- 需要检索制度、手册和报告的企业内部用户。
- 需要阅读论文、课件和技术资料的教师与学生。
- 需要快速理解合同、方案和知识库的顾问与产品人员。
- 希望展示后端、RAG、前端与 DevOps 综合能力的开发者。

## 4. 产品能力

### 4.1 已识别基线能力

以下能力来自对 `ai-document-chatbot-main` 源码的只读评估：

- React 单页聊天界面，支持上传 PDF/DOCX 并围绕当前文档提问。
- FastAPI 提供上传、聊天、会话读取和健康检查接口。
- 使用 PyMuPDF 与 python-docx 抽取文本，按规则递归切块。
- 使用 OpenAI 或本地 Sentence Transformers 生成向量，并写入本地 ChromaDB。
- 使用 Google Gemini 生成回答，Gemini 不可用时尝试 OpenAI。
- 聊天记录保存在进程内存，文档和向量保存在本地磁盘。

### 4.2 目标能力

- 完整的文档生命周期：上传、列表、状态、重建索引、删除。
- 准确到页码的结构化引用与原文片段展示。
- 混合检索、重排、查询理解和可度量的 RAG 评估。
- 持久化会话、文档隔离、用户认证和权限控制。
- 流式回答、Markdown 渲染、移动端适配和可访问性。
- 自动化测试、CI/CD、日志、指标、备份恢复和容器化部署。

## 5. 当前仓库状态

截至 2026-11-25：

- 当前分支为 `codex/p0-verification`；HEAD 以 `git log -1` 为准，工作区状态以 `git status` 为准。
- 文档解析注册表、页级分块、SQLAlchemy 文档注册表和会话/消息持久化已提交，文档主数据默认写入 `backend/data/knowflow.db`。
- 认证、所有权、上传校验、限流、旧库迁移、后台索引与前端主流程均已入库，质量门禁全绿（含 85% 覆盖率下限）。
- 浏览器端已接入登录/注册、Bearer 注入、流式渲染、会话管理、URL 路由与索引状态轮询；令牌失效会清空会话并回到登录。
- Docker 未安装，容器启动与 Nginx `/api` 代理仍未运行验证；无可用 Gemini/OpenAI Key，有 Key 问答仍未验证。
- 跨 Agent 交接入口见 [CODEBUDDY.md](CODEBUDDY.md)、[docs/project_overview.md](docs/project_overview.md) 和 [docs/current_progress.md](docs/current_progress.md)。

## 6. 成功标准

### 工程标准

- 一条命令启动开发环境，一条命令完成主要质量检查。
- 核心链路具备自动化测试，主分支不接受失败构建。
- 配置、密钥和部署参数全部外置。
- 上传、检索、生成链路具备日志、指标和错误追踪。
- 安全和隐私基线通过检查，关键风险有回归测试。

### 产品标准

- 用户可以在 3 分钟内完成上传、提问和查看引用。
- 页码类问题可以准确返回对应页面和原文片段。
- 文档管理与会话恢复不依赖服务重启。
- 回答明确区分文档依据与通用知识。

### 求职展示标准

- README 能在一分钟内说明问题、方案、架构和效果。
- 有可复现的评估集、指标结果和性能数据。
- 有 ADR、缺陷复盘、测试报告和一键演示环境。
- 能解释关键技术取舍、失败方案和后续扩展边界。

## 7. 项目范围

### 当前范围

- 单实例文档知识问答。
- 个人或小团队使用。
- PDF/DOCX 为主，扫描件 OCR 作为可选项。
- 开发阶段使用 SQLite 与嵌入式 ChromaDB。

### 暂不纳入

- 多租户 SaaS 计费体系。
- 移动原生客户端。
- 复杂多 Agent 自主编排。
- 大规模分布式训练或模型微调。

## 8. 文档导航

- [ARCHITECTURE.md](ARCHITECTURE.md): 当前架构、目标架构与关键决策。
- [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md): 阶段、任务、进度与验收标准。
- [TODO.md](TODO.md): 当前可执行任务与阻塞项。
- [CHANGELOG.md](CHANGELOG.md): 仓库变更记录。
- [AGENTS.md](AGENTS.md): AI 编码规范与项目协作约定。
- [REDEVELOPMENT_PLAN.md](REDEVELOPMENT_PLAN.md): 二次开发详细方案与背景资料。
- [CODEBUDDY.md](CODEBUDDY.md): WorkBuddy 与新 Agent 的接手入口、当前阻断和禁止事项。
- [docs/project_overview.md](docs/project_overview.md): 跨 Agent 项目总览与能力边界。
- [docs/architecture.md](docs/architecture.md): 当前实现架构、信任边界和数据流。
- [docs/current_progress.md](docs/current_progress.md): 当前 Git 状态、质量基线和下一片任务。
- [docs/known_issues.md](docs/known_issues.md): 已确认问题和风险分级。
- [docs/important_decisions.md](docs/important_decisions.md): 已接受决策、临时实现和未决取舍。
- [docs/development_log.md](docs/development_log.md): 需求演进、历史提交和证据限制。

## 9. 维护规则

- 产品定位、目标用户、范围和成功标准发生变化时更新本文档。
- 架构细节写入 `ARCHITECTURE.md`，不在本文档重复展开。
- 日常进度写入 `DEVELOPMENT_PLAN.md` 和 `TODO.md`。
- 所有实现变更必须同步记录到 `CHANGELOG.md`。
