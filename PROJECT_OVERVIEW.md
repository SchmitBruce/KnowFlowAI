# KnowFlow AI 项目总览

> 文档状态: 执行中 | 最后更新: 2026-11-23 | 当前阶段: Phase 0 收尾 + Phase 1 切片 S4（In Progress）

## 0. 当前结论

- 原始开源项目已经迁入 `backend/`、`frontend/`、`docs/` 和根目录部署文件。
- S1 页级解析、S2 文档注册表和 S3 会话持久化已经进入提交 `b9aa0cb`。
- S4 的 JWT、用户所有权、上传校验和限流只存在于当前工作区，尚未提交、尚未通过质量门禁，不能标记 `P1-06 Done`。
- 2026-11-23 实测：Ruff 2 个导入顺序错误，pytest 72 passed / 2 failed；mypy、前端 ESLint、5 个 Jest 用例和前端构建通过。
- 当前最高安全风险是 `KF-001`：Chroma chunk 没有 `owner_id`，不带 `document_id` 的聊天可能检索其他用户文档。
- Docker/Nginx 和有 Key 模型问答仍受环境阻塞；浏览器端尚未接入认证，上传和聊天会收到 401。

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

截至 2026-11-23：

- 当前分支为 `codex/p0-verification`，已提交 HEAD 为 `b9aa0cb`；工作区包含未提交的 S4 实现、测试和文档改动。
- 文档解析注册表、页级分块、SQLAlchemy 文档注册表和会话/消息持久化已提交，文档主数据默认写入 `backend/data/knowflow.db`。
- 当前工作区已有 JWT、用户所有权、上传四道校验和单进程限流代码，但配置示例、数据库迁移、前端认证和门禁尚未收口。
- 浏览器端没有登录、注册或 Bearer Token 注入；后端受保护接口会返回 401。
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
