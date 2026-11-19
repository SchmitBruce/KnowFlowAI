# Document Chatbot 二次开发计划

版本: v1.0 | 日期: 2026-11-07 | 基线: ai-document-chatbot-main（已完成只读评估）

## 1. 目标与定位

双目标：

1. 工程目标：把教学型 MVP 升级为可部署、可测试、可观测、安全的 RAG 文档问答服务。
2. 求职目标：形成一个有"发现问题 -> 技术决策 -> 实现 -> 度量 -> 交付"完整证据链的项目，覆盖后端、RAG、前端、DevOps 四条能力线。

非目标（本轮不做）：多租户 SaaS、移动端、计费、复杂 Agent 编排。

## 2. 现状评估摘要

| 维度 | 现状 | 主要差距 |
|---|---|---|
| 解析 | PyMuPDF + python-docx | .doc 实际不可用；大写扩展名解析失败；无 OCR；页码映射不准且未被使用 |
| 检索 | 单路向量 + 固定阈值 | 无混合检索、无重排；距离度量与阈值不匹配；页码过滤未接入 |
| 生成 | Gemini 提示词工程 | 无流式；引用非结构化；历史窗口硬编码 |
| 存储 | Chroma 嵌入式 + 内存会话 | 无文档注册表；会话不持久；无删除/更新 |
| API | 5 个端点 | 无认证、无限流；文件名路径穿越；同步阻塞；list 为占位实现 |
| 前端 | 单文件 React | 地址硬编码；无 Markdown 渲染；无文档/会话管理；alert 报错 |
| 工程化 | 无测试、无 CI、缺 LICENSE 与 CI 文件 | HOST/PORT/LOG_LEVEL 不生效；日志为 print；Docker 环境变量传递断裂 |

## 3. 总体原则

- 先修正确性，再提质量，再产品化，最后规模化：可信是一切演示的前提。
- 技术栈收敛：FastAPI + React + SQLite(开发)/Postgres(生产) + Chroma(开发)/Qdrant 或 pgvector(可选升级)，不无故引入新框架。
- 每个阶段有验收标准与测试，不允许"只能演示"的代码进主分支。
- 配置、密钥、地址全部外置，代码零硬编码。
- 关键决策写 ADR，评估结果写报告，二者同时作为求职材料。

## 4. 阶段计划

### Phase 0 仓库治理与基线（0.5 周）

任务：

1. 补 LICENSE（MIT）、完善 .gitignore；确立分支策略（main/develop + feature/*）与 Conventional Commits、PR 模板。
2. 后端配置改为 pydantic-settings：GOOGLE_API_KEY、OPENAI_API_KEY、HOST、PORT、LOG_LEVEL、CORS_ORIGINS、UPLOAD_DIR、CHROMA_DIR 全部环境驱动，删除 .env 路径猜测逻辑。
3. 统一日志：logging + 结构化格式 + request-id 中间件，清除全部 print。
4. 前端地址外置：构建期 REACT_APP_API_BASE_URL，运行时 /config.js 兜底；nginx 增加 /api 反向代理，消除 localhost 硬编码。
5. 依赖治理：删除重复的 chromadb 依赖行；引入 uv 或 pip-tools 锁文件；npm audit 修复；CI 固定 Python/Node 版本矩阵。

验收：`docker compose up` 一键启动且无需手工拷贝 .env；/api/health 可达；lint 全绿。

### Phase 1 正确性与安全修复（1 周）

任务：

1. 解析器注册表：按扩展名分发；.doc 明确拒绝或走 LibreOffice headless 转换（可选开关）；扩展名大小写不敏感；解析失败返回 422 并说明原因。
2. 页码保真：chunk 在页内切分或记录页跨度（page_start/page_end）写入 metadata；检索结果携带页码；"page N" 类问题先走 metadata 过滤再向量召回。
3. 文档注册表：documents 表（id, filename, size, pages, chunks, status, created_at）；list / delete / reindex 端点；删除级联清理向量与文件。
4. 会话持久化：conversations / messages 表，按 document_id 归属；历史端点接入前端恢复。
5. 异步化：上传返回 202 + task_id，后台任务（先 BackgroundTasks，后可换 ARQ/Celery）执行解析与向量化；提供状态查询端点；前端轮询或 SSE。
6. 安全基线：uuid 命名 + secure_filename、MIME 嗅探、大小上限（默认 50MB）、JWT 认证、slowapi 限流、CORS 白名单、路径穿越回归测试。
7. 向量一致性：显式 space="cosine" 建集合；阈值按 embedding 提供方配置；metadata 记录 embedding_model，跨模型查询拒绝并提示重建索引。

验收：评估中发现的每个缺陷都有回归测试；200 页 PDF 上传不阻塞 API；未认证请求全部 401。

### Phase 2 RAG 质量提升（1-1.5 周，求职亮点）

任务：

1. 混合检索：BM25（rank-bm25 或 tantivy）+ 向量，RRF 融合，top-k 可配置。
2. 重排：cross-encoder（如 bge-reranker-base）对 top-50 重排取 top-8。
3. 上下文组装：token 预算（默认约 6k）、small-to-big 父块扩展、去重。
4. 结构化引用：响应返回 sources[{doc, page, chunk, score}]；提示词要求模型输出 [n] 标记，前端渲染为引用芯片。
5. 查询理解：意图分类（页码/摘要/测验/事实）；查询改写与 HyDE 作为可关开关。
6. 流式输出：SSE；前端打字机效果与停止按钮。
7. 评估 harness：golden set（3 份样本文档 x 30 问，含页码类）；指标 recall@k、MRR、LLM-as-judge 忠实度；CI 中运行并产出报告。

验收：golden set recall@5 不低于 0.85（先测基线再定目标）；页码类问题页命中率不低于 0.9；首 token P95 小于 2s。

### Phase 3 前端产品化（1 周）

任务：

1. 组件化拆分 App.js：Sidebar、ChatView、MessageList、Composer、DocManager、CitationChip；状态管理用 React Query 或 zustand。
2. Markdown 与代码高亮渲染；引用芯片点击展开来源片段（含页码）。
3. 文档管理页：列表、状态、删除、重建索引、多选设定查询范围。
4. 会话侧栏：列表、重命名、删除、恢复；New Chat 语义与后端对齐。
5. 体验：错误边界、toast、重试、取消、空态与加载态；移除 alert；可访问性（焦点管理、aria-label、键盘上传）。
6. 测试：RTL 组件测试覆盖关键交互；Playwright E2E 覆盖"上传 -> 提问 -> 引用"主链路。

验收：E2E 全绿；Lighthouse accessibility 不低于 90；控制台无报错。

### Phase 4 基础设施与可观测性（0.5-1 周）

任务：

1. Docker 加固：非 root 用户、多阶段精简镜像、compose 用 env_file 修复密钥传递、nginx 保留 gzip 与安全头并代理 /api；附 Caddy TLS 示例。
2. CI/CD：lint -> 类型检查（mypy 子集 strict、tsc）-> 单测 -> 构建 -> trivy 扫描 -> 手动部署；PR 必须全绿。
3. 可观测性：/metrics（prometheus-fastapi-instrumentator）；LLM 调用次数、token、耗时指标；结构化日志示例。
4. 备份恢复：chroma_db + SQLite + uploads 一键备份脚本与恢复 runbook。

验收：干净机器 CI 全绿；演示环境可在 10 分钟内从备份恢复。

### Phase 5 企业级扩展（可选，选 1-2 项）

候选（按求职加分排序）：

1. 多用户与权限：JWT + 角色（admin/user）、按用户隔离文档、配额与审计日志。
2. 向量库升级：Qdrant 或 pgvector，支持增量更新与多集合，附迁移脚本。
3. 对象存储：uploads 迁 S3/MinIO，预签名 URL 直传。
4. 知识库运营：标签、目录、版本化重建索引、重复文档检测。
5. 高级 RAG：多跳问答（查询分解）、文档对比模式、表格感知解析（pdfplumber）。

验收：每项独立 ADR + 测试 + 文档。

## 5. 里程碑（6 周）

| 周 | 内容 | 产出 |
|---|---|---|
| W1 | Phase 0 + Phase 1 前半（解析、页码、注册表） | 可运行基线 + 缺陷修复 PR |
| W2 | Phase 1 后半（异步、认证、安全） | 安全基线 + 回归测试 |
| W3 | Phase 2 检索与引用 | 评估报告 v1 |
| W4 | Phase 2 流式 + Phase 3 前半 | 流式演示 |
| W5 | Phase 3 后半 + Phase 4 | CI/CD + 可观测性 |
| W6 | Phase 5 选定项 + 求职包装 | README、ADR、演示视频 |

## 6. 质量门禁

- PR 门禁：lint + 类型 + 单测全绿；新增代码覆盖率不低于 80%，核心服务不低于 90%。
- 合入 main 门禁：E2E 与评估报告无回归（recall@5 下降超过 2 个百分点即阻断）。
- 发布门禁：trivy 无高危漏洞；备份恢复演练通过。

## 7. 求职包装

1. README：一句话定位 + 架构图 + 演示 GIF + 指标表 + 一键 docker 启动。
2. docs/adr/：至少 4 篇 ADR（向量库与距离度量、混合检索、流式协议、会话与文档模型）。
3. docs/RETRO.md：原项目缺陷清单与修复对照，作为面试谈资。
4. 公开 golden set 与评估脚本，体现"可度量的 RAG"。
5. 面试问答准备：扩展性（无状态后端 + 外部向量库 + 队列）、成本（缓存与模型分级）、安全（提示注入与数据泄露）三套叙事。

## 8. 风险与应对

| 风险 | 应对 |
|---|---|
| Gemini 模型下线或 API 变更 | LLM 提供方抽象层 + OpenAI 兼容回退，模型名入配置 |
| 更换 embedding 模型导致向量失效 | metadata 记录模型版本，提供全量重建索引脚本 |
| 评估集对提示词过拟合 | 保留 holdout 子集 + 定期人工抽检 |
| 范围蔓延 | Phase 5 明确可选，单项需 ADR 评审后启动 |
| 单人开发时间超支 | 每阶段设最小验收集，可提前收尾交付 |

## 9. 第一周可立即执行的清单

1. 建立仓库结构与分支策略，补 LICENSE。
2. pydantic-settings 配置重构 + 日志重构（2 个 PR）。
3. 解析器注册表与页跨度 metadata（1 个 PR，含测试）。
4. 文档注册表 + list/delete 端点（1 个 PR，含测试）。
5. nginx /api 代理 + 前端地址外置（1 个 PR）。
