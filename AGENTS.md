# AGENTS.md

本文件定义本仓库中所有 AI 编码代理和人类协作者需要遵守的工程规范。它同时是项目约定、质量门禁和文档维护规则的入口。

> 当前交接快照: 2026-11-25（Asia/Shanghai）。新 Agent 先读 `CODEBUDDY.md`、`docs/project_overview.md`、`docs/architecture.md`、`docs/current_progress.md`、`docs/known_issues.md` 和 `docs/important_decisions.md`，再读源码。工作区已无未提交改动；S1–S5 全部入库并通过门禁（168 backend passed / 覆盖率 89.98% / 11 suites 75 tests / 5 E2E）。待完善能力、优先级与判断依据见 `docs/backlog.md`。
> 事实状态必须明确区分：`已提交`、`当前工作区`、`计划中`、`未验证`。文档存在不等于代码已提交，代码存在不等于行为已验收。

## 1. 沟通与语言

- 与用户沟通使用中文；代码、接口、变量名和提交信息使用英文。
- 先说明要做什么，再执行；不要只给方案而不落地，除非用户明确只要方案。
- 每轮工作结束前说明：改了什么、如何验证、还剩什么风险。
- 不得把未运行的测试或未验证的行为描述为已经通过。

## 2. 开始任何任务前

按以下顺序阅读相关上下文：

1. `PROJECT_OVERVIEW.md`: 项目目标和范围。
2. `ARCHITECTURE.md`: 组件边界、数据流和技术约束。
3. `DEVELOPMENT_PLAN.md`: 当前阶段、任务 ID 和验收标准。
4. `TODO.md`: 当前可执行任务与阻塞项。
5. 与任务相关的源码、测试和配置。

如果文档与代码冲突，以实际代码和用户最新要求为准，并在完成后修正文档或记录冲突。

新 Agent 还应按以下顺序读取跨 Agent 知识库：

1. `CODEBUDDY.md`: WorkBuddy 接手入口、当前阻断和禁止事项。
2. `docs/project_overview.md`: 项目目标、能力边界和阅读顺序。
3. `docs/architecture.md`: 当前组件、数据流、信任边界和未验证拓扑。
4. `docs/current_progress.md`: HEAD、未提交改动、质量基线和下一片任务。
5. `docs/known_issues.md`: 已确认 Bug、风险、严重度和验收条件。
6. `docs/backlog.md`: 能力完整度盘点，按模块列出待完善项、优先级和判断依据。
7. `docs/important_decisions.md`: 已接受决策、临时实现和未决取舍。
8. `docs/development_log.md`: 需求演进、历史提交和证据限制。

任务开始前必须执行 `git status --short --branch`。工作区可能有其他 Agent 或用户未提交的改动，不能覆盖、回滚或删除。

## 3. 技术栈约定

- 后端：Python 3.11+、FastAPI、Pydantic v2，配置使用 pydantic-settings。
- 前端：React 18、函数组件、hooks，API 地址必须来自环境配置。
- 数据：开发阶段 SQLite + 嵌入式 ChromaDB；生产升级方案需 ADR。
- 测试：后端使用 pytest；前端使用 React Testing Library；E2E 使用 Playwright。
- 质量工具：ruff/black、mypy（逐步启用）、ESLint、Prettier、trivy。
- 部署：Docker Compose；Nginx 负责静态资源和 `/api` 反向代理。

新增依赖必须说明用途、替代方案和体积/维护成本；不得为了单个小功能引入大型框架。

## 4. 代码规范

### 通用

- 默认 ASCII；只有在用户内容、国际化或现有文件已使用中文时使用 Unicode。
- 不提交密钥、令牌、真实用户数据和模型 API Key。
- 配置、路径、模型名、超时和阈值不得散落硬编码。
- 代码注释解释“为什么”和约束，不写显而易见的“做了什么”。
- 保持改动范围最小，不顺手重构无关模块。

### Python

- 使用类型标注和明确的数据模型。
- 业务逻辑与路由分离；路由只负责校验、调用和响应。
- 外部 IO、文件解析和模型调用必须可注入、可测试。
- 捕获具体异常，禁止裸 `except` 和静默失败。
- 异步路由中禁止执行长阻塞任务；使用后台任务或任务队列。

### React

- 组件保持小而单一职责；复杂状态放入 hooks 或明确的状态层。
- 网络请求必须捕获错误、设置超时，并提供用户可理解的反馈。
- 避免在多个组件复制 API 地址、错误文案和请求逻辑。
- 交互控件需要键盘可达性、可读标签和加载/错误状态。

## 5. 安全与隐私

- 上传文件必须校验大小、MIME、扩展名，并使用安全文件名。
- 禁止将用户文件名直接拼接为磁盘路径。
- 认证接口和业务接口必须区分权限；不得只依赖前端隐藏按钮。
- CORS 只允许明确配置的来源。
- 日志不得输出 API Key、密码、完整文档内容或用户隐私数据。
- 任何涉及提示注入、文件上传、模型调用和外部 URL 的变更都需要安全测试。

## 6. 测试与验证

- 新功能必须有测试；修复 bug 必须先有能复现问题的回归测试。
- 优先测试业务边界，而不是只测试实现细节。
- 至少覆盖正常路径、失败路径、权限边界和输入边界。
- 交付前运行仓库已有的 lint、类型检查和测试命令；命令尚不存在时，不得声称已通过。
- RAG 相关变更必须提供检索指标或说明为何暂不适用。

## 7. 文档维护

这是强制约定。任何代码、配置、接口或部署修改完成后，必须同步更新以下文档：

| 变更类型 | 必须更新 |
|---|---|
| 任何实现变更 | `CHANGELOG.md`、`DEVELOPMENT_PLAN.md` 对应任务状态 |
| 当前待办变化 | `TODO.md` |
| 组件、数据流、接口或部署变化 | `ARCHITECTURE.md` |
| 产品范围、用户或成功标准变化 | `PROJECT_OVERVIEW.md` |
| 工程规范变化 | `AGENTS.md` |
| 关键架构取舍 | 新增 ADR，并链接到 `ARCHITECTURE.md` |

更新要求：

- `CHANGELOG.md` 使用事实描述，写日期和任务 ID。
- `DEVELOPMENT_PLAN.md` 只把满足验收标准的任务标记为 `Done`。
- `TODO.md` 只保留当前可执行事项，避免复制完整计划。
- 文档日期使用 `Asia/Shanghai` 时区。
- 如果文档内容和实现不一致，优先修文档并补充验证记录。

## 8. Git 与提交

- 功能分支使用 `codex/` 或 `feature/` 前缀。
- 提交信息使用 Conventional Commits，例如 `feat(api): add document registry`。
- 一个提交只解决一个清晰问题；格式化、重构和功能变更尽量分开。
- 不覆盖或回滚用户未提交的改动。
- 不允许提交 `.env`、密钥、上传文件、向量库数据和本地缓存。

## 9. AI 代理工作流

1. 读取文档和相关源码，确认当前状态。
2. 先执行 `git status`，区分已提交内容、当前工作区和计划项。
3. 将任务关联到 `DEVELOPMENT_PLAN.md` 中的 ID；没有 ID 时先补充计划。
4. 先写测试或明确验证方式，再修改实现。
5. 做最小必要改动，避免无关重构。
6. 运行 lint、类型检查、测试和必要的 E2E。
7. 更新 `CHANGELOG.md`、`TODO.md` 和 `DEVELOPMENT_PLAN.md`。
8. 在回复中总结改动、验证结果、残余风险和下一步。

## 10. 跨 Agent 协作与知识库维护

- 所有 Agent 共享同一事实基线；不要依赖某个本机会话 ID 作为唯一证据。重要结论必须写入仓库文档或代码注释。
- `docs/project_overview.md`、`docs/architecture.md`、`docs/development_log.md`、`docs/current_progress.md`、`docs/known_issues.md`、`docs/backlog.md`、`docs/important_decisions.md` 是跨 Agent 的稳定入口，更新时保持相对链接有效。
- 任何会影响行为、接口、数据、部署、安全或质量门禁的修改，都必须同步 `CHANGELOG.md`、`DEVELOPMENT_PLAN.md` 和 `TODO.md`；架构变化同步 `ARCHITECTURE.md` 与 `docs/architecture.md`。
- 修复 `docs/known_issues.md` 中的问题时，必须更新状态、证据、回归测试和相关迁移说明；未通过回归测试不得标为 `Resolved`。
- 发现新的跨 Agent 约定或未决取舍时，更新 `docs/important_decisions.md`；正式架构取舍仍需新增 ADR。
- 交付时明确记录：改动范围、实际运行过的命令、结果、无法验证的项和下一步。禁止把未运行的测试写成通过。

## 11. 完成定义

任务只有满足以下条件才能标记为 `Done`：

- 验收标准已满足。
- 相关测试已运行并通过。
- 文档和变更记录已同步。
- 没有新增未解释的硬编码或安全风险。
- 已知限制和未验证项已明确记录。

## Agent skills

### Issue tracker

GitHub Issues (`SchmitBruce/KnowFlowAI`) via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Default five canonical labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout (`GLOSSARY.md` at repo root and ADRs in `docs/adr/`). See `docs/agents/domain.md`.
