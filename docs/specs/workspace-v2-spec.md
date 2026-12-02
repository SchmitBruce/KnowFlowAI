# KnowFlow AI 全站五大模块视觉重构与业务闭环升级 — 统一实现规格（Unified Spec）

> **文档状态**：已合龙（Ready for `/to-tickets`）
> **合龙日期**：2026-12-02（Asia/Shanghai）
> **上游真源**：
> - 总地图：[Issue #1](https://github.com/SchmitBruce/KnowFlowAI/issues/1)
> - 6 张已结案决策单：[Issue #2（PDF 阅读器调研）](https://github.com/SchmitBruce/KnowFlowAI/issues/2)、[Issue #3（Hallmark 视觉规范）](https://github.com/SchmitBruce/KnowFlowAI/issues/3)、[Issue #4（知识库与文档总结）](https://github.com/SchmitBruce/KnowFlowAI/issues/4)、[Issue #5（AI 对话与三栏阅读器）](https://github.com/SchmitBruce/KnowFlowAI/issues/5)、[Issue #6（学习测验与看板）](https://github.com/SchmitBruce/KnowFlowAI/issues/6)、[Issue #7（首页枢纽、个人中心与路由四态）](https://github.com/SchmitBruce/KnowFlowAI/issues/7)
> - 领域术语与架构基线：`GLOSSARY.md`、`design.md`、`tokens.css`、`docs/adr/ADR-003-streaming-answer-protocol.md`、`docs/adr/ADR-004-document-conversation-data-model.md`、`docs/adr/ADR-005-background-indexing.md`

---

## 1. 目标、范围与全局不变量

### 1.1 目标（In Scope）
将 KnowFlow AI 从基础问答原型升级为覆盖 **Workspace（工作空间）** 五大核心模块（**首页**、**Knowledge Base（知识库）**、**AI 对话**、**Document Summary（文档总结）**、**Quiz（学习测验）**）加轻量「个人中心 · 设置」模态框的完整个人智能文档工作台，全站统一落地 Hallmark `Dose` 视觉系统与共享 **Document Reader（文档阅读器）**。

### 1.2 非目标（Out of Scope）
- 企业级多租户、团队权限、工作流编排、外部集成市场与审计日志。
- S6 向量版本治理（`KF-007`）与 S7 检索评估黄金集（`KF-021`）。
- 引入 Alembic、PostgreSQL 生产迁移或 Docker 容器化部署验收。
- 引入重型 UI 组件库（Ant Design / MUI）、`react-router-dom` 或执行 CRA `eject`。

### 1.3 全局工程与安全不变量
1. **语言与术语**：界面全简体中文；代码、接口、字段、提交信息英文；领域术语严格遵守 `GLOSSARY.md`。
2. **数据真实性**：所有统计数字、健康度圆环与学习看板均由真实落库数据驱动，严禁编造假指标或装饰性趋势箭头。
3. **跨用户隔离**：所有业务端点复用 `Depends(get_current_user)` 与 `owner_id` 校验，越权或不存在统一返回 `404`（不泄露资源存在性）。
4. **模型显式选型不串台**：凡前端显式传入 `provider`（`deepseek | gemini | openai`）的生成请求，若该 Provider 未配置密钥返回 `409 Conflict`；若已配置但调用失败直接报错，**严禁静默回退到其他模型或离线兜底**。仅当全站 `offline_mode == true` 或调用方未传 `provider` 且无可用模型时才走离线兜底。
5. **CI 与依赖门禁**：兼容 Node 18 + CRA 5（Webpack 5 / Jest 27 CJS）+ ESLint 零告警 + Python 3.11/3.13 + `ruff` + `mypy` + `pytest` 覆盖率 `>= 85%`。

---

## 2. 全局视觉系统与前端基础设施

### 2.1 Hallmark `Dose` 视觉令牌与壳体骨架（#3）
- **真源镜像**：因 CRA 5 `ModuleScopePlugin` 限制，将根目录 `tokens.css` 同步镜像至 `frontend/src/tokens.css` 全局引入。
- **壳体结构**：
  - 外层暖纸画布 `--color-paper: oklch(97.6% 0.011 88)`，四周保留 `--shell-gap: 12px` 呼吸边距。
  - 左侧内嵌悬浮深松墨侧舱 `--color-rail: oklch(19% 0.024 168)`（圆角 `--radius-shell: 16px`），展开宽 `--rail-w: 236px`，折叠宽 `--rail-collapsed-w: 68px`（`< 60rem` 自动收窄）。承载五大模块导航 + 底部个人入口与就绪概览。
  - 右侧主工作画布 `--color-sheet: oklch(99.4% 0.006 88)`（圆角 `16px` + `1px` `--color-rule` 细边）。内部区块使用 `--color-paper` / `--color-paper-2` 平铺托盘或 `1px` 细线分层，**禁止卡片套卡片**。
  - 展开/折叠与双栏切换仅改 CSS Grid 列轨定义，**严禁对 `width` 做过渡动画**（Hallmark Gate 10a）。
- **色板与字体**：
  - 唯一品牌信号色：药房森林绿 `--color-accent: oklch(48% 0.125 160)`（仅用于每屏唯一主操作按钮、激活态、焦点环与已保存总结徽章）。
  - 三态语义色（均 `>= 4.5:1`）：`ready`（`--color-ready`）、`processing`（`--color-processing`）、`failed`（`--color-failed`）。
  - 三字体上限：`--font-display`（`Schibsted Grotesk` 标题）、`--font-body`（`Instrument Sans` 正文，标签正常大小写零字距）、`--font-outlier`（`DM Mono` + `tabular-nums`，仅用于数字指标、页码、得分、倒计时与代码）。
  - 控件等高 `--control-h: 38px`（紧凑 `--control-h-compact: 32px`），`:focus-visible` 为即时 `2px` `--color-focus` 外轮廓。
- **图标与图表**：轻量线性图标（如 `lucide-react`）+ 自绘轻量 SVG 图表（健康度圆环）。

### 2.2 全站原生 History 路由表（`frontend/src/routing.js`）（#7）
不引入 `react-router-dom`，深化原生 History 模块：

| 路径 | 视图 | 说明 |
|---|---|---|
| `/` | 首页 | 原 `/` 指向聊天的旧语义废止 |
| `/knowledge?q=&category=&tags=&file_type=&status=&has_summary=&page=` | 知识库 | 筛选参数与 URL 双向同步，刷新保留 |
| `/chat`、`/chat?doc={id}`、`/chat/{conversation_id}` | AI 对话 | 已落库对话以服务端 `conversation.document_id` 为唯一真源 |
| `/summary`、`/summary?doc={id}` | 文档总结 | 无 `doc` 时默认选中最近一份 `ready` 文档 |
| `/quiz`、`/quiz?doc={id}`、`/quiz/attempts/{attempt_id}[?filter=mistakes]` | 学习测验 | 作答页按 `attempt.status` 自动渲染闭卷答题或复盘 |

- **未知路径**：已登录访问未知路径执行 `replaceLocation('/')` + 提示条 `未找到对应页面，已返回工作空间首页`。
- **深链自愈**：
  - `?doc=` 目标 `404` → 剥离为模块根路径（`/chat` / `/summary` / `/quiz`）+ 提示 `目标文档不存在或已被删除`。
  - `attempt_id` `404` 或 `abandoned` → `replaceLocation('/quiz')` + 提示 `该测验作答记录不存在或已放弃，已返回测验主页`；`in_progress` 时静默剥离 `?filter=mistakes`。
- **Return-to-URL**：未登录或 Token 过期时内存暂存合法站内路径 `intendedUrl`；同账号（或首次）登录成功跳回，切换为另一邮箱账号落回 `/`。

### 2.3 全站四态统一规范（#7）
1. **加载骨架**：与真实布局等高的 `--color-paper-2` / `--color-paper-3` 占位块（`aria-busy="true"`，`prefers-reduced-motion` 下关闭呼吸），**禁止全屏遮罩转圈**；轮询刷新原地静默合并，不闪回骨架。
2. **空数据引导**（区分冷启动零文档 / 索引等待 / 筛选无结果）：
   - 首页：`total == 0` → `知识库尚无文档，上传 PDF / DOCX / PPTX 开启问答、总结与自测` + 主按钮 `上传第一份文档`；巩固区区分从未测验与全部满分。
   - 知识库：库空 → 居中拖拽/选文件上传空舱；筛选无结果 → `未找到匹配当前筛选条件的文档` + `清空筛选条件`。
   - AI 对话：`ready == 0` 锁定输入（`processing > 0` 提示后台索引中，`total == 0` 引导 `/knowledge`）；新对话空白区按作用域给 3 枚启发问题胶囊。
   - 文档总结：`ready == 0` 引导上传；无总结无草稿 → `尚未为该文档生成总结` + 唯一主按钮 `生成全文总结与核心洞察`。
   - 学习测验：无历史提示可在左侧选文档或粘贴文本生成首套题卷；`ready == 0` 时「自定义文本」出题仍可用。
3. **接口异常重试**：读接口局部渲染 `--color-failed` 浅底提示（复用 `auth.js` 中文错误映射）+ 原地 `重试`，顶层 `ErrorBoundary` 防白屏；写接口与流式异常 **100% 保留已输入提问、未保存总结草稿、已勾选答案**，就近 `role="alert"` + `重试`。
4. **离线无大模型**：`offline_mode == true` 时不在首页、知识库或壳体顶部悬挂全局告警；仅在三个生成工作台模型选择器位置显示静态胶囊 `离线检索模式`（悬停说明兜底机制），并在离线产物上标注 `offline` 来源。

### 2.4 认证入口、启动水合与个人中心设置模态框（#7）
- **`AuthPanel` 收口**：纳入 Hallmark `Dose`（`--color-paper` 底 + 居中 `--color-sheet` 卡片 + 森林绿主按钮），全简体中文表单、密码至少 12 位即时提示与中文错误告警。
- **启动期静默水合**：本地有 Token 时异步调用 `GET /api/auth/me`，校验 `token_version`（失效即走登出 + `intendedUrl` 流程）并刷新 `preferred_llm_provider`。
- **个人中心设置模态框**：由侧舱底部个人入口（展开态：首字母圆徽 + 邮箱 + 设置；折叠态：仅首字母圆徽 `title`/`aria-label="个人中心与设置"`）唤起，`role="dialog"`，`Esc` / 遮罩关闭，焦点陷阱，**不占路由、不卸载底层工作台**。包含三分区：
  1. **账号信息**：只读邮箱、注册时间、退出登录（仅清本地会话，不递增 `token_version`）。
  2. **默认大模型偏好**：展示 `GET /api/chat/models` 列表，调用 `PATCH /api/auth/preferences` 持久化；若原偏好模型不可用，标注「原偏好模型当前未配置密钥，已自动回退」。
  3. **修改密码**：调用 `POST /api/auth/password`，成功后前端直接用返回的新 `TokenResponse` 覆盖本地会话（当前操作者免重登）。

---

## 3. 数据模型与启动幂等迁移规格（ADR-004）

不引入 Alembic；启动时执行 `create_all` 建新表 + 幂等 `ALTER TABLE ADD COLUMN` 补列脚本。

### 3.1 `users` 表补列（#7）
| 字段名 | 类型与约束 | 语义说明 |
|---|---|---|
| `token_version` | `Integer, nullable=False, default=0` | JWT 写入 `"ver"`；改密成功原子 `+1` 即刻吊销全部旧 Token |
| `preferred_llm_provider` | `String(32), nullable=True` | 全局默认模型偏好（`deepseek` / `gemini` / `openai` / `NULL`） |

### 3.2 `documents` 表补列（#4）
| 字段名 | 类型与约束 | 语义说明 |
|---|---|---|
| `category` | `String(24), nullable=True, index=True` | 单一分类，`NULL` 为未分类，去首尾空白上限 24 字符 |
| `tags_json` | `Text, nullable=False, default="[]"` | JSON 字符串数组，单文档最多 10 个标签，单标签上限 24 字符，保留原大小写但忽略大小写去重 |
| `full_summary` | `Text, nullable=True` | 已保存全文总结 Markdown（上限 20,000 字符）；幂等迁移时若旧 `summary` 非空则平滑迁入 |
| `key_insights_json` | `Text, nullable=True` | JSON 数组 `[{"text": str, "page": int \| null}]`（`0..15` 条，单条 `text` 上限 500 字符） |
| `summary_updated_at` | `DateTime(timezone=True), nullable=True` | 最近一次保存总结的 UTC 时间戳 |

### 3.3 `chat_messages` 表补列（#5）
| 字段名 | 类型与约束 | 语义说明 |
|---|---|---|
| `provider_model` | `String(64), nullable=True` | 生成该回复的模型署名，格式 `"{provider}/{model_name}"` 或 `"offline"` |

### 3.4 新建 `quizzes` 表（#6）
- `id`（UUID PK）、`owner_id`（FK `users.id` `ON DELETE CASCADE`, index）、`title`（`String(120)`）
- `source_type`（`knowledge_base | document | custom_text`）、`document_id`（FK `documents.id` **`ON DELETE SET NULL`**, nullable, index）
- `source_label`（`String(256)`）、`source_excerpt`（`Text, nullable=True`，仅 `custom_text` 存前 300 字）
- `difficulty`（`easy | medium | hard`）、`question_types_json`（`Text`）、`question_count`（`Integer`，实际合法成卷题数）、`time_limit_seconds`（`Integer, nullable=True`）
- `questions_json`（`Text`，含完整题目、`answer_indices`、`explanation` 与 `citation` 快照）
- `generated_by`（`llm | fallback`）、`provider_model`（`String(64), nullable=True`）、`created_at`（UTC）

### 3.5 新建 `quiz_attempts` 表（#6）
- `id`（UUID PK）、`quiz_id`（FK `quizzes.id` `ON DELETE CASCADE`, index）、`owner_id`（FK `users.id` `ON DELETE CASCADE`, index）
- `status`（`in_progress | completed | abandoned`）、`submitted_reason`（`manual | timeout | None`）
- `started_at`（UTC）、`expires_at`（UTC, nullable）、`completed_at`（UTC, nullable）、`duration_seconds`（`Integer, default=0`）
- `current_index`（`Integer, default=0`）、`visited_indices_json`（`Text`）、`answers_json`（`Text`，`list[list[int]]`）
- `grading_json`（`Text, nullable=True`）、`score_percent`（`Integer, nullable=True`, `0..100`）、`correct_count` / `partial_count` / `wrong_count`（`Integer, default=0`）

---

## 4. 后端 API 与流式协议规格

### 4.1 认证与个人设置（#7）
- **`GET /api/auth/me`**：返回最新 `UserResponse`（含 `preferred_llm_provider`），同步校验 `token_version`。
- **`PATCH /api/auth/preferences`**：入参 `{ "preferred_llm_provider": "deepseek" | "gemini" | "openai" | null }`，返回更新后的 `UserResponse`。
- **`POST /api/auth/password`**：入参 `{ "current_password", "new_password" }`（`12..128` 字符且不能与旧密码相同）；**旧密码错误返回 `400`**（避免触发前端 401 登出）；复用 `auth_rate_limit_per_minute` 限流；成功原子 `token_version += 1` 并直接返回新 `TokenResponse`。

### 4.2 工作空间首页聚合（#7）
- **`GET /api/workspace/overview`**：单次 DB 会话原子返回：
  - `metrics`: `{ document_total, document_ready, conversation_total, summarized_total, completed_quiz_count, completed_attempt_count }`
  - `health`: `{ total, ready, processing, failed, health_percent }`（`total == 0` 时 `health_percent = null`）
  - `recent_documents`: 按 `updated_at DESC` 取 5 份 `DocumentResponse`
  - `review_attempts`: 每套 Quiz 取最新一次 `completed` 作答，筛 `(wrong_count + partial_count) > 0`，取最近 3 条

### 4.3 知识库、原文件流、预览与文档总结（#2, #4, #5）
- **`GET /api/documents`**：支持 `page`、`page_size`、`q`、`file_type`、`category`（或 `uncategorized=true`）、`tags`（多值）、`has_summary`。所有条件（含多标签）取 **AND 交集**；`q` 大小写不敏感子串匹配 `original_filename`、`category`、`tags_json`、`full_summary`、`key_insights_json`。
- **`GET /api/documents/stats`**：在原有计数上补充 `summarized: int`、`categories: list[CategoryCount]`、`tags: list[TagCount]`。
- **`PATCH /api/documents/{document_id}`**：更新 `category` 与 `tags`（归一化去重与长度校验）。
- **`POST /api/documents/categories/rename`**：入参 `{ "old_name", "new_name" }`，批量更新当前用户名下文档分类（已存在则自动合并），返回 `{ "updated_count": int }`。
- **`GET /api/documents/{document_id}/file`**：校验归属与磁盘文件（缺失返 `409`，越权/不存在返 `404`）；`ready/processing/failed` 均放行；返回 Starlette `FileResponse`（`X-Content-Type-Options: nosniff`，原生 Range/ETag）；默认 `inline`，`?download=1` 返回 `attachment; filename*=UTF-8''...`。本地 CORS 增配 `expose_headers=["Accept-Ranges", "Content-Range", "Content-Length"]`。
- **`GET /api/documents/{document_id}/preview?mode=reader`**：`mode=reader` 时取消 `20_000` 字符截断并保留空页占位，补充返回 `file_type` 与 `has_page_numbers`。
- **`POST /api/documents/{document_id}/summary/stream`**：仅 `status == "ready"` 允许（否则 `409`）；可选入参 `provider`；响应头补 `X-Accel-Buffering: no`；**零写库副作用**；SSE 单行 JSON 帧序列：
  - `start { document_id, coverage, offline_fallback, provider_model }`
  - `summary_token { text }`（0..N 次，哨兵拦截杜绝 JSON 泄露）
  - `insights { items: [{ text, page }] }`（1 次，3..7 条；解析异常时服务端从已生成总结兜底提取）
  - `error { code, message }`（失败时）
  - `close { document_id, finish_reason }`
  - `total_chunks > 40` 采用首尾必保 + 全篇等距抽样至 40 块并在 `coverage` 声明；无可用大模型走确定性离线抽取式兜底。
- **`PUT /api/documents/{document_id}/summary`**：覆盖保存 `full_summary`（非空 `<= 20,000`）与 `key_insights`（`0..15` 条，每条 `<= 500`）并刷新 `summary_updated_at`。
- **`DELETE /api/documents/{document_id}/summary`**：清空 `full_summary`、`key_insights_json`、`summary_updated_at`。
- **`POST /api/documents/{document_id}/reindex`**：重建索引时**保留**已保存总结字段不清空。

### 4.4 大模型目录与 AI 对话（#5, #7）
- **`GET /api/chat/models`**：需鉴权，不泄露密钥，按 `llm_provider_order` 返回 `{ default_provider, offline_mode, models: [{ provider, model_name, label, available }] }`。
- **`POST /api/chat/stream`**（及批量问答）：`ChatRequest` 新增可选 `provider`；响应头补 `X-Accel-Buffering: no`；**移除**静默覆盖 `conversation.document_id` 的旧逻辑，已落库会话续聊传入不一致非空 `document_id` 返回 `409 Conflict`；`StreamStarted`、`StreamClosed` 与 `ChatMessageResponse` 同步携带 `provider_model`。
- **`GET /api/chat/?q=`**：新增 `q`（`max_length=200`），SQL 联合匹配 `Conversation.title`、关联 `Document.original_filename` 与 `ChatMessage.content`（`EXISTS` 子查询）；仅命中正文时返回 `matched_snippet`（约 80 字符）。

### 4.5 学习测验（#6）
- **`POST /api/quiz/generate`**：支持 `source_type`（`knowledge_base | document | custom_text`）、`document_id`、`custom_text`（`50..20,000` 字）、`count`（`1..20`）、`difficulty`、`question_types`（`single_choice | multiple_choice | true_false` 至少 1 项）、`time_limit_seconds`（`null` 或 `60..7200`）、`provider`、`abandon_active`。同一事务内落库 `Quiz` + 第 1 条 `in_progress` `QuizAttempt`；存在未超时活跃作答且未传 `abandon_active=true` 返回 `409 Conflict`（附活跃作答摘要）；部分题目格式不合规时过滤丢弃，剩余 `>= 1` 即按实际题数成卷并在 `message` 提示。
- **`GET /api/quiz` / `DELETE /api/quiz/{quiz_id}`**：列出历史题卷与删除单套题卷（级联删其 `quiz_attempts`）。
- **`GET /api/quiz/stats`**：返回真实完成率（套数口径）、掌握度平均分（每套取 `MAX(score_percent)` 再求均值）、累计学习用时（全部 `completed` 作答活跃封顶秒数之和）、难度分布。
- **`POST /api/quiz/{quiz_id}/attempts`**：对已有题卷发起重考（受单活跃作答 `409` 互斥约束）。
- **`GET /api/quiz/attempts/active`**：返回当前用户活跃 `in_progress` 作答（若服务端检测到 `expires_at <= utc_now()` 则先自动执行超时判分结算为 `completed`）。
- **`GET /api/quiz/attempts/{attempt_id}`**：`in_progress` / `abandoned` 态**严格剥离 `answer_indices`、`explanation`、`citation`**；`completed` 态返回完整判分明细与引用。
- **`PATCH /api/quiz/attempts/{attempt_id}`**：同步草稿 `answers`、`current_index`、`visited_indices`、`active_seconds`。
- **`POST /api/quiz/attempts/{attempt_id}/submit`**：入参 `{ reason: "manual" | "timeout", answers?, active_seconds? }`，执行整卷判分（单选/判断 `1.0/0.0`；多选全对 `1.0`、真子集漏选 `0.5`、错选或未答 `0.0`；总分四舍五入百分制；有效耗时 `min(active_seconds, completed_at - started_at, question_count * 300)`）。
- **`POST /api/quiz/attempts/{attempt_id}/abandon`**：将活跃作答置为 `abandoned`（不计入任何统计）。

---

## 5. 核心共享深模块规格：`DocumentReader`（#2, #3, #4, #5, #6）

1. **PDF 渲染与构建链**：
   - 依赖：`react-pdf@8.0.2`（锁定 `pdfjs-dist@3.11.174`）+ `React.lazy()` 异步分包（首屏 0 KB 增量）。
   - Worker：`frontend/src/pdfWorkerSrc.js` 导出 `new URL('pdfjs-dist/build/pdf.worker.min.js', import.meta.url).toString()`；`frontend/package.json` `jest.moduleNameMapper` 映射至 `frontend/src/pdfWorkerSrc.testing.js`。
   - 加载方式：PDF.js `httpHeaders` Bearer 直连 `GET /api/documents/{id}/file`，`401` 触发 `clearSession('expired')`；受控单页 `<Page pageNumber={currentPage} width={baseWidth} scale={zoom} />`（`ResizeObserver` 测量净宽）。
2. **三格式统一顶栏**：
   - 左区：文档标题 + 分类胶囊/格式徽章；右区：上一页 / `DM Mono` 页码 / 下一页 + 缩放档位（`75% / 100% / 125% / 150% / 200%`）+ 收起按钮（无独立页码缩略窄轨）。
   - DOCX/PPTX 调用 `preview?mode=reader` 并按 `(document_id, updated_at)` 内存缓存；`has_page_numbers == false` 的纯流式 DOCX 显示 `全文流式` 并置灰翻页按钮；`processing` / `failed` 文档由 Hallmark 状态托盘接管。
3. **Citation 两级安全定位与零 XSS 高亮**：
   - 跳页载荷 `{ documentId, page, snippet, chunkIndex, seq: Date.now() }`。
   - 第一级必达：展开阅读器 + 跳页 + 顶栏下方浮现可关闭的「当前定位引用 `[n]`」摘录对照条。
   - 第二级安全高亮：DOCX/PPTX 纯 React 文本切分包裹 `<mark>`；PDF 遍历 `.textLayer span` 做纯文本空白归一化区间匹配加 `--color-accent-soft` 高亮类（**严禁 `customTextRenderer` 拼 `innerHTML`**）。
   - 已删源文档或 `document_id` 为空：不关闭当前阅读器，原位展开历史 `text_snippet` 快照。
4. **划词浮层与 `selectionActions` 插槽**：
   - 容器内 `onMouseUp`/`onKeyUp` 经 `requestAnimationFrame` 捕获选区（校验位于正文区、上限 1,500 字），`Range.getBoundingClientRect()` 定位深松墨浮层（距顶 `< 48px` 自动翻转至下方），按钮 `onMouseDown` 调用 `preventDefault()`。
   - 宿主注入：`AI 对话` 注入 4 动作（解释 / 总结 / 改写一键直发，引用追问及流式期挂载 `Composer` 顶部待发送引用卡）；`文档总结` 注入 1 动作（添加为核心洞察）；`测验复盘` 传空数组 `[]`。

---

## 6. 五大业务模块交互与状态机规格

### 6.1 首页枢纽（`/`）（#7）
- 唯一数据源 `GET /api/workspace/overview`；仅 `health.processing > 0` 且页面可见时 2s 轮询（上限 90 次）。
- 双栏工作台：主栏为「向你的知识库提问」（`ready == 0` 锁定引导上传；`ready >= 1` 写入内存一次性交接槽 `pendingChatLaunch` → `pushLocation('/chat')` 自动起流，不入 URL）+「最近文档」（5 份，按状态控制 `对话/总结/测验` 按钮）；右栏为自绘 SVG `Knowledge Health` 圆环舱（`failed > 0` 附直达 `/knowledge?status=failed`）+「近期测验错题巩固」（3 条，主点击 `/quiz/attempts/{id}?filter=mistakes`，次按钮 `重测`，重考满分自动毕业）。

### 6.2 知识库（`/knowledge`）（#4）
- 顶栏统计含 `summarized`；内置 5 项默认推荐分类（`课程讲义`、`学术论文`、`技术文档`、`项目资料`、`个人笔记`）+ 动态聚合分类/标签筛选（AND 交集，与 URL 双向同步）；空项自动回退移除失效筛选。
- 上传保持零阻塞入队；行内支持编辑分类/标签、批量分类改名、Bearer `Blob` 下载原文件、跳转 `/summary?doc=`、重建索引（保留总结）与删除。

### 6.3 AI 对话（`/chat`）（#5）
- 三栏协同：`[可折叠对话历史栏 260px] | [Document Reader 55%] | [主问答流 45%]`。展开阅读器时自动折叠历史栏为顶栏浮层抽屉，保持 `55:45` 净宽。
- 会话作用域创建即锁定；全局对话点击引用仅预览不改作用域。
- 顶栏模型选择器展示 `GET /api/chat/models` 具名项（优先级：当前挂载手选 > `preferred_llm_provider` > `default_provider` > `offline_mode`），按轮次生效，消息气泡展示 `provider_model` 署名。
- 侧栏按本地自然日零点分「今天 / 昨天 / 更早」，`250ms` 防抖服务端搜索并展示 `matched_snippet`。

### 6.4 文档总结（`/summary`）（#4）
- `55:45` 双栏（左栏共用 `DocumentReader`，右栏总结工作台）。
- 单次点击分段流式生成全文总结与核心洞察（零写库）；支持 Markdown 预览/编辑切换、核心洞察逐条编辑/排序/页码跳页、`PUT` 覆盖保存、`DELETE` 二次确认清空。
- 脏草稿（`isDirty`）四路拦截（重新生成 / 切文档 / 切模块 / `beforeunload`）；纯前端 `Blob` 导出 `{原名}-总结.md`（支持草稿直出）。

### 6.5 学习测验（`/quiz`）（#6）
- 三态视图：测验主页（四格看板 + 可选活跃作答恢复横幅 + 左配置台 / 右历史列表）→ 闭卷专注答题（无阅读器，右 `240px` 计时器 + 四态题号导航卡 + 交卷/放弃）→ 交卷复盘（对错矩阵 + 全部/仅看错题过滤 + 点击知识库引用按需展开 `55:45` 阅读器）。
- 三路来源：知识库已有文档、直接上传新文档（入库 + `1.5s` 轮询两阶段自动无缝接续出题）、自定义文本（不入库）。
- 单活跃作答互斥 + 服务端 `expires_at` 权威倒计时归零/离线自动结算；纯前端 `Blob` 双模导出（空白练习卷 / 含解析复盘卷）。

---

## 7. 质量门禁与推荐拆票顺序（面向 `/to-tickets`）

### 7.1 必跑质量门禁
- 后端：`python -m ruff check backend`、`python -m mypy backend/app`、`python -m pytest`（覆盖率 `>= 85%`）。
- 前端：`npm run lint`（0 warning）、`npm test -- --watchAll=false`、`npm run build`。
- E2E：Playwright 覆盖五大模块主链路（含真实 PDF 渲染、划词提问、总结保存、测验交卷复盘与个人中心改密）。

### 7.2 推荐 Vertical Slice 拆票顺序
1. **T1 · 视觉壳体、路由与认证设置基座**：`tokens.css` 镜像、五模块悬浮侧舱、原生 `routing.js`、四态基础组件、`AuthPanel` 汉化、`users` 补列与 `me`/`preferences`/`password` 后端 + 设置模态框。
2. **T2 · 知识库元数据增强与原文件字节流**：`documents` 补列、分类/标签筛选与改名接口、`GET /api/documents/{id}/file`（含 Range 与 `?download=1`）、`/knowledge` 视图重构。
3. **T3 · 共享 `DocumentReader` 深模块**：`react-pdf@8.0.2` 接入与 Worker/Jest 映射、`preview?mode=reader` 升级、三格式顶栏、两级安全 Citation 高亮、划词浮层与 `selectionActions` 插槽。
4. **T4 · AI 对话三栏阅读器与模型切换**：`GET /api/chat/models`、`provider_model` 落库、作用域不可变修复、服务端全文搜索 + 自然日分组、三栏协同与四动作划词提问。
5. **T5 · AI 文档总结工作台**：`/summary/stream` SSE + 超长抽样 + 离线兜底、`PUT`/`DELETE` 持久化、脏草稿四路拦截、核心洞察编辑与 Markdown 导出。
6. **T6 · 学习测验闭环与看板**：`quizzes`/`quiz_attempts` 建表、多题型判分与容错成卷、两阶段上传接续、限时状态机与刷新恢复、三态视图、复盘按需阅读器与双模导出。
7. **T7 · 首页枢纽联动与全站 E2E 验收**：`GET /api/workspace/overview`、首页双栏与 `Knowledge Health` 圆环、内存交接槽提问、错题巩固直达与全站 Playwright E2E 收口。
