# KnowFlow AI 功能待完善清单

> 快照: 2026-11-25（Asia/Shanghai）
> 适用代码: `08928b1`（S1–S5、P2-04/P2-06、P3-02..P3-06、ADR-005 后台索引、CI）
> 口径: 只写**能力完整度**，不写已验证缺陷的复现步骤（那属 `known_issues.md`）
> 依据: 每条都标注判断来源，分四类 —— 代码位置、测试结果、文档条目、本轮实测命令

## 0. 这份文档解决什么问题

项目已有三份清单，职责不同，不要混用：

| 文档 | 回答的问题 | 不该写什么 |
|---|---|---|
| `docs/known_issues.md` | 哪些地方**坏了**、严重度、如何验收 | 未实现的功能 |
| `DEVELOPMENT_PLAN.md` | 按什么**顺序**做、验收标准是什么 | 现状快照 |
| `TODO.md` | **现在**能动手的几条 | 长期能力盘点 |
| **本文档** | 能力**完整到什么程度**、缺口在哪、先补哪个 | 具体修复步骤 |

新增或关闭条目时，按第 14 节同步到上述三份，避免四份文档各说一套。

## 1. 优先级与状态定义

优先级衡量的是"不做的代价"，不是工作量：

| 级别 | 定义 | 判定标准 |
|---|---|---|
| **P0** | 阻塞交付或让结论不可信 | 缺它就无法回答"这套东西能用/可信/可部署" |
| **P1** | 影响核心质量或下一里程碑 | 缺它系统能跑，但质量或演进速度明显受损 |
| **P2** | 打磨与技术债 | 缺它只是体验差、维护贵 |

与 `known_issues.md` 严重度的映射：P0 ≈ Critical/High，P1 ≈ Medium，P2 ≈ Low。**优先级不等于 bug 严重度**，例如"检索评估缺失"是 P0，但它不是 bug。

状态取值：

- `Done`：已实现且有测试或实测证据。
- `Partial`：主路径可用，边界或配套缺失。
- `Todo`：未开始。
- `Blocked`：受环境/外部条件阻塞，代码可能已就绪。
- `Unverified`：实现存在，但从未在真实条件下验证。

## 2. 总览

| 模块 | 条目 | P0 | P1 | P2 | 已闭环 |
|---|---|---|---|---|---|
| M1 检索与生成 | 5 | 1 | 3 | 1 | 0 |
| M2 文档解析与入库 | 5 | 0 | 2 | 1 | 2 |
| M3 向量治理（S6） | 3 | 2 | 1 | 0 | 0 |
| M4 会话与前端体验 | 6 | 0 | 2 | 1 | 3 |
| M5 认证与安全 | 4 | 0 | 2 | 1 | 1 |
| M6 测试与质量门禁 | 4 | 1 | 2 | 0 | 1 |
| M7 部署与可观测性 | 3 | 1 | 2 | 0 | 0 |
| M8 文档治理 | 2 | 0 | 0 | 2 | 1 |
| **合计** | **32** | **5** | **14** | **6** | **8** |

一句话结论：**功能骨架已完整（认证 → 上传 → 索引 → 问答 → 引用 → 恢复全通），真正卡住"可交付"的是向量治理（S6）、检索评估（S7）、部署验证三件事**，其余是围绕它们的外围债务。

## 3. M1 检索与生成

| 功能 | 状态 | 缺失 / 需改进 | 影响范围 | 优先级 | 判断依据 |
|---|---|---|---|---|---|
| 向量检索 + 上下文组装 | Partial | 单路向量检索；无混合检索、无 RRF 融合、无 cross-encoder 重排、无页码过滤 | 召回率与答案准确度的上限 | P1 | `P2-02`/`P2-03`/`P2-05` 在 `DEVELOPMENT_PLAN.md` 均为 Todo；`app/services/rag_service.py` 覆盖率 69% |
| 检索质量评估 | **Todo** | 无 golden set、无 recall@5 / MRR / 忠实度 | 检索、分块、阈值任一改动都无法判断变好还是变坏 | **P0** | `KF-021`；`docs/evaluation/` 实测为空目录；`P2-01`/`S7` 为 Todo |
| 真实模型问答 | Partial | DeepSeek 已端到端跑通（批量 2.5s、流式首 token 0.5s）；Gemini/OpenAI 分支仍未真实执行；无 provider 超时/重试调优 | 已能产出带引用的真实答案；但超时、配额耗尽、长挂起未验证 | P1（原 P0） | `KF-015` 已 Resolved（DeepSeek 路径）；真实 HTTP 冒烟 23 项通过；两个分支仍无 Key，`LLM_PROVIDER_ORDER` 可调顺序 |
| 召回阈值策略 | Partial | "命中不足 3 条就退回全部召回"是弱过滤，阈值 `RETRIEVAL_DISTANCE_THRESHOLD=1.5` 未校准 | 弱相关问题会退回一堆无关引用 | P1 | `rag_service._filter_results`；阈值调整依赖 KF-021 的评估集，否则只是换一种猜法 |
| 提示注入防护 | Partial | prompt 层声明 + 渲染净化，无对抗样本评测集 | 恶意文档仍可影响回答 | P2 | `KF-020` 状态已是 Resolved 但只记为"缓解"；`Markdown.js` 的 `FORBID_TAGS` 是硬约束，prompt 不是 |

**为什么 S6 必须早于 S7**：零向量回退下，检索按插入顺序返回，此时算 recall@k 没有意义。所以顺序固定为「S6 决定零向量策略 → 接上真实 embedding → 才能测 S7」。

## 4. M2 文档解析与入库

| 功能 | 状态 | 缺失 / 需改进 | 影响范围 | 优先级 | 判断依据 |
|---|---|---|---|---|---|
| PDF 解析与页级分块 | Done | 无（本轮修掉超 `chunk_size` 与中文不分句两个缺陷） | 已闭环 | — | `app/chunking/page_chunker.py` 末尾硬切兜底 + 全角句读；`test_page_chunking.py` 新增 3 例；实测 `chunk_size=1000` 时中文长页最长 987 |
| DOCX 解析 | Done（页眉页脚除外） | 按 body 顺序提取段落/表格/文本框/内容控件，显式分页符切逻辑页；页眉页脚刻意不读，OCR 不支持 | 已闭环 | — | `KF-009` 已修复；`test_parsers.py` 表格分页与文本框去重回归；`scripts/smoke_knowledge.py` 真实 3 页 DOCX 验证 |
| PPTX 解析 | Done | 每页幻灯片一个 PageText，提取文本框/表格/组合形状，页码即幻灯片序号 | 已闭环 | — | `app/parsers/pptx.py`；上传格式表 `.pptx`（PK 头）；`scripts/smoke_knowledge.py` 2 页 PPTX 预览含两页文字 |
| 索引任务可靠性 | Partial | 进程内线程池；重启丢任务；无取消、优先级、断点续跑 | 批量导入时任务会丢，需手工 Reindex | P1 | `ADR-005` §5 复审条件；本轮真实杀进程验证"启动回收把 `processing` 标 `failed` 且带 interrupted 说明"有效 |
| 上传安全（MIME / magic bytes / 大小 / 路径穿越） | Done | 无 | 已闭环 | — | 本轮 36 项真实链路冒烟（临时脚本，未入库）：错误 MIME 415、伪造 magic 415、`../../evil.pdf` 未写出上传目录、存储名为服务端生成 |
| 文档预览与 OCR | Partial | 原文预览已上线（`GET /api/documents/{id}/preview`，前端抽屉逐页展示，2 万字符截断）；扫描版 PDF 无 OCR | 图片型 PDF 上传后"索引成功但问不出内容" | P2 | OCR 仍缺；`REDEVELOPMENT_PLAN.md` 的非目标未排除 OCR，故不算越界需求 |

## 5. M3 向量治理（S6）

| 功能 | 状态 | 缺失 / 需改进 | 影响范围 | 优先级 | 判断依据 |
|---|---|---|---|---|---|
| 距离度量与模型版本 | **Todo** | 无显式 `hnsw:space=cosine`；chunk metadata 无 `embedding_model` / `embedding_dim`；跨模型查询不拦截 | 换模型后旧向量静默失配，检索结果无意义且不报错 | **P0** | `KF-007`；`S6` / `P1-07` 为 Todo；`document_processor.py` 写入时未记录模型信息 |
| 零向量回退策略 | **Todo** | 无 Key 且无本地模型时返回全零向量，检索退化为插入顺序，**不报错** | 用户以为在语义检索，实际在按插入顺序取块 | **P0** | `KF-007`；`ADR-001` 明确要求禁止静默零向量；本轮实测确认无 Key 时仍返回 200 与答案 |
| 模型变更后的批量重建 | Partial | 有单文档 `reindex`（202）与 `migrate_chunk_ownership.py`，无"换 embedding 后全量重建"入口 | 换模型需逐个文档手工重建 | P1 | `POST /api/documents/{id}/reindex` 返回 202；无批量 CLI；`KF-007` 修复清单第 5 条 |

## 6. M4 会话与前端体验

| 功能 | 状态 | 缺失 / 需改进 | 影响范围 | 优先级 | 判断依据 |
|---|---|---|---|---|---|
| 会话持久化 + URL 恢复 | Done | 无 | 已闭环 | — | `KF-018`；`frontend/src/routing.js` + `App.routing.test.js` 5 例；本轮 Playwright"刷新后恢复同一会话"通过 |
| 单文档问答 | Done | 一次绑定一个 `document_id` | 已闭环 | — | `App.js` 的 `activeDocumentId` 为单值；`chat.py` 按 `payload.document_id` 限定检索 |
| 跨文档 / 多文档问答 | **Todo** | 后端 `document_id=None` 已支持全库检索，前端无入口 | 用户无法"在我的所有资料里找"，只能逐文档问 | P1 | `app/routers/chat.py` 对 `document_id` 有判空分支；前端 `App.js` 只维护单个 `activeDocumentId`；文档中未记录此缺口 |
| 会话/文档搜索 | Partial | 文档列表已支持文件名模糊搜索 + 类型筛选（`GET /api/documents?q=&file_type=`）；会话搜索仍缺 | 会话搜索仍只能翻页找 | P2 | `document_service.list_documents` 有 `query`/`file_type`；`conversation_service.list_conversations` 仍无 query 参数 |
| 知识库管理页 | Done | `/knowledge`：统计卡片（总数/状态/页数/大小/分块）、搜索 + 类型筛选、上传、删除（确认）、重新索引、逐页预览抽屉、分页 | 已闭环 | — | `frontend/src/KnowledgeView.js` + `KnowledgeView.test.js`（7 例）；后端 `stats`/`preview` 端点见 `test_document_router.py`；E2E 知识库用例通过 |
| 智能出题 | Done | `/quiz`：范围（单文档/全库）+ 题量 + 难度 → LLM 生成 4 选项中文单选题，作答即时判分、解析与来源页码、成绩单与重做 | 离线无模型时退化为抽取式填空题（有明确提示）；题目不落库、无历史记录 | P2 | `app/services/quiz_service.py` + `/api/quiz/generate`；`test_quiz_service.py`（8 例）/`test_quiz_router.py`（5 例）；真实 DeepSeek 冒烟 3 题中文输出通过 |
| 认证界面 | Partial | `AuthPanel.js` 覆盖率 **25.58%**，仅有两条 markup 断言 | 登录/注册的失败态、loading 态无组件级回归 | P1 | 本轮 `react-scripts test --coverage` 实测；无 `AuthPanel.test.js`；`App.test.js` 只断言出现 `Sign in` 与 `auth-password` |
| 文档/会话管理、流式中断、可访问性 | Done | 无 | 已闭环 | — | `P3-03`..`P3-05` Done；jest 11 suites / 75 tests；本轮 E2E 5 例通过 |

## 7. M5 认证与安全

| 功能 | 状态 | 缺失 / 需改进 | 影响范围 | 优先级 | 判断依据 |
|---|---|---|---|---|---|
| 认证 + 所有权隔离 | Done | 无 | 已闭环 | — | 本轮真实冒烟：跨用户读/删均 404、他人列表为 0；`test_vector_isolation.py` 双用户双文档 |
| 令牌吊销 / 登出 | **Todo** | 无 `logout` / `revoke` 接口，令牌只能等到期（默认 60 分钟） | 令牌泄露后无法止血 | P1 | `backend/app` 内 grep 无 `logout`/`revoke`/`blacklist`；`AUTH-002` 选了 `localStorage` + 401 清理，未引入服务端吊销 |
| RBAC | Todo | `User.role` 只回显，无任何授权判断 | 无法区分管理员与普通用户 | P2 | `db/models.py:41` 有 `User.role`，但 `app/routers/auth.py` 只在响应里回显，没有任何授权判断 |
| 限流 | Partial | 进程内字典；反向代理后所有用户共享同一 bucket；无可信 `X-Forwarded-For` 策略 | 多 worker 或上代理后限流形同虚设 | P1 | `KF-010`；`core/rate_limit.py` 5 例只锁单进程语义；`test_auth_router` 覆盖端点级 429 |

## 8. M6 测试与质量门禁

| 功能 | 状态 | 缺失 / 需改进 | 影响范围 | 优先级 | 判断依据 |
|---|---|---|---|---|---|
| 后端门禁 | Done | 无 | 已闭环 | — | 本轮 `scripts/check.sh` 退出码 0：ruff 0、mypy 34 files 0、pytest 154 passed、覆盖率 89.30%（阈值 85%） |
| 前端门禁 | Partial | **无覆盖率阈值**；实际 71.09% stmts / 63.72% branch | 删前端测试不会让门禁变红 | P1 | 本轮 `--coverage` 实测；`ci.yml` 的 Jest 步骤不带 `--coverage` |
| 全栈 E2E | Partial（能力有、CI 无） | Playwright 打桩 `/api/**`；`scripts/smoke_deepseek.py` 覆盖真实 uvicorn + 真实 provider，但需要 Key，故不进 CI | 前后端契约漂移仍靠人手动发现 | **P0** | 2026-11-25 把真实链路冒烟固化为 `scripts/smoke_deepseek.py`（23 项，无 Key 自动跳过）；`ci.yml` 里没有需要密钥的 job |
| 依赖锁定与漏洞 | **Todo** | 无 Python 锁文件；`axios@1.13.2` 命中 3 条 advisory（npm 聚合为 high；受影响范围 <1.19.1，最新 1.21.1） | 不同时间安装得到不同组合；前端运行时依赖有已知漏洞 | P1 | `KF-017`；本轮 `npm audit --omit=dev` 报 62 项，其中直接依赖只有 `axios`，其余为 `react-scripts` 构建链 |

**`data.js` 覆盖率 0% 不是缺口**：所有测试都用 `jest.mock('./data')` 整体替换该模块，0% 是打桩的必然结果，不代表没测。同类还有 `index.js`（入口文件）。

## 9. M7 部署与可观测性

| 功能 | 状态 | 缺失 / 需改进 | 影响范围 | 优先级 | 判断依据 |
|---|---|---|---|---|---|
| Docker / Nginx 反向代理 | **Blocked** | 本机无 Docker；Compose 启动链、健康检查依赖、`/api` 代理从未运行 | 交付形态不可用 | **P0** | `KF-014`；本轮 `docker --version` 返回 command not found；`P0-05`/`P0-06`/`P4-01` 因此挂起 |
| 指标与备份恢复 | Todo | 无 Prometheus 指标、无结构化检索/token 耗时、无备份 runbook | 线上故障无法定位，数据无法恢复 | P1 | `P4-03`/`P4-04` 为 Todo；`current_progress.md` 全局状态表"部署与可观测性 = Todo/Blocked" |
| CI 真实执行 | Unverified | 仓库无远端，`ci.yml` 仅做了本地同构验证 | 首次推送可能红 | P1 | `TODO.md` 的“当前阻塞”里“仓库没有远端”一条；本轮只验证了 `scripts/check.sh` 与 CI 命令一致 |

## 10. M8 文档治理

| 功能 | 状态 | 缺失 / 需改进 | 影响范围 | 优先级 | 判断依据 |
|---|---|---|---|---|---|
| 文档与代码一致性 | Done | 已确认的三处过期已于 2026-11-25 修复，见下 | 接手者按文档操作会失败或误判 | P2 | 逐条核对并回填，`docs/current_progress.md` 3.7 |
| 历史资料过期 | Todo | `docs/baseline/`、`REDEVELOPMENT_PLAN.md` 描述旧基线，未标"历史资料" | 新 Agent 可能照旧说明做 | P2 | `KF-016` Open |

已确认的三处过期（2026-11-25 已修，保留记录供对账）：

1. `DEVELOPMENT_PLAN.md` 的 `P1-01` 验收列仍写"损坏文件 **422**"，实际自 2026-11-25 起是 **202 + 文档 `failed`**。
2. `CODEBUDDY.md` §9 的启动命令缺 `UVICORN_LOOP`。本机照做会服务已监听但所有请求无响应（`WinError 10014`）；`ARCHITECTURE.md` 的 Windows 事件循环小节早有解释，两处没打通。
3. `AGENTS.md` 开头与 `ARCHITECTURE.md` 开头仍写"当前工作区有未提交的 S4 改动、S4 尚未通过质量门禁"，与当前已全绿的事实相反。

同一轮还顺手修正了同类残留：`ARCHITECTURE.md` 拓扑图缺 `Index Queue`、5.1 数据流仍写 `jobs` 表与 `pending`、2.9 仍标"未验收"、§9 的 ADR-005 仍写"待写"；`docs/architecture.md` 头部仍以 `b9aa0cb` 的未提交工作区为基线；`DEVELOPMENT_PLAN.md` §19 仍写"S4 当前为 In Progress"。这些不在本节的三条之列，但属同一类事实错误，一并改掉。

## 11. 本轮实测新增的发现

以下四条在 `known_issues.md` 中没有单独条目（后两条属 `KF-016` 的具体实例），是 2026-11-25 全面测试时发现的：

| 发现 | 证据 | 建议归属 |
|---|---|---|
| 前端覆盖率是空白区（71%，`AuthPanel` 26%） | `react-scripts test --coverage` | 本文档 M4 / M6；建议新增 `AuthPanel.test.js` |
| `axios` 有可直接修的 advisory（聚合 high） | `npm audit --omit=dev` | 本文档 M6；`npm i axios@1.21.1` 后重跑 lint/test/build/E2E |
| `P1-01` 的 422 验收标准已过期 | 代码 202 状态 + `test_document_router.py` | M8 第 1 条 |
| `CODEBUDDY.md` §9 启动说明会失败 | 实测 `Accept failed on a socket / WinError 10014` | M8 第 2 条 |

## 12. 无法确认的部分

不做推测，缺什么就写缺什么：

| 事项 | 缺的资料/环境 | 后果 |
|---|---|---|
| Docker / Nginx / 多容器启动链 | 本机未安装 Docker | `P0-05`/`P0-06`/`P4-01` 只能维持 Blocked，不能用"看起来配好了"代替验证 |
| 真实模型答案质量 | golden set（`KF-021`） | DeepSeek 已能出答案，但"答得好不好"无度量；引用忠实度不可判定 |
| 检索 recall@5 / MRR | golden set + 可用 embedding | `S7` 无基线，"变好变坏"不可判断 |
| 多 worker 与代理下限流 | 非单进程部署环境 | `KF-010` 的行为只能推理，无法实测 |
| 并发与容量上限 | 无压测数据、无目标 QPS | 无法给出性能结论，只能谈单机语义 |
| **功能优先级的需求方确认** | **无 PRD、无用户故事**；范围仅来自 `REDEVELOPMENT_PLAN.md` 的目标与非目标 | 本文档的 P0/P1/P2 是技术判断，不是业务排序；若业务另有取舍，以业务为准 |

最后一条是本文档最大的已知限制：`REDEVELOPMENT_PLAN.md` 明确了非目标（多租户 SaaS、移动端、计费、复杂 Agent 编排），所以本文档没有把这类能力列为缺口；但如果业务目标变化，这张表需要重做，而不是逐条追加。

## 13. 建议的执行顺序

依赖关系决定了不能乱序：

```text
S6 向量治理 ──→ 接上真实 embedding ──→ S7 golden set 与基线 ──→ 评估入 CI
   (P0)              (KF-007/KF-021)          (P0)                   (P2-07)
     │
     └──→ 决定零向量策略（拒绝 or 降级关键词），这是 S7 的前置条件

并行可做（不依赖上面任何一项）：
  前端覆盖率门禁 + axios 升级     约半天，风险最低
  全栈 E2E 固化（把冒烟脚本改造）  约半天，直接补上 M6 的 P0
  三处文档过期修正                已完成（2026-11-25）
  provider 超时与重试调优        半天；DeepSeek/OpenAI 共用 openai SDK，一处生效
Docker 验证：阻塞于环境，环境一到位就应优先于 P1 所有条目
```

排序理由：

1. **S6 先行**：它同时决定"检索是否有效"和"S7 能否测量"，是唯一同时解锁两个 P0 的条目。
2. **前端门禁与 axios 先做**：无需任何前置条件，当天可完成，且直接降低回归风险。
3. **Docker 一旦可用就插队**：它是 P0 中唯一被环境卡住的，环境解决后不应排在其他 P1 之后。

## 14. 维护规则

- 条目关闭时：先在 `known_issues.md` 或 `DEVELOPMENT_PLAN.md` 留下证据（测试名、命令输出、文件位置），再把本文档状态改为 `Done`。**没有证据不改状态。**
- 新增条目时：先判断它属于"能力缺口"（进本文档）还是"已确认缺陷"（进 `known_issues.md`）。两者都有时，在 `known_issues.md` 建 KF 编号，本文档引用该编号。
- 优先级变更时：在条目依据列写下变更理由，不要静默改字母。
- 本文档不记录已关闭项的修复过程，只保留 `Done` 作为"不用再做"的基线对照。
