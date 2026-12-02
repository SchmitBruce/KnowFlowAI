# TODO

> 最后更新: 2026-12-02 | 当前阶段: Workspace v2 五大模块升级（T1–T7）已全部完成，进入 Playwright E2E 复跑与 S6/S7 专项 | 完整计划见 [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) | 能力盘点见 [docs/backlog.md](docs/backlog.md)

本文档只维护“现在可以执行的任务”。已完成事项和验证结果见 `CHANGELOG.md`，验收标准与切片顺序见开发计划 19 节。

## 现在就开始

S1/S2/S3/S4/S5 全部完成；2026-11-24 完成 P2-04、P2-06、KF-002、KF-004 与 P3-02..P3-06；2026-11-25 完成 KF-006 后台索引、KF-018 会话 URL 与 KF-013 CI。下一项最高优先级是 S6（cosine 与 embedding 版本治理，KF-007），之后 S7 检索评估（KF-021）。

- [x] S4 / P1-06 / KF-002：前端已实现注册、登录、Bearer 注入、401 清理与错误提示；19 个前端用例 + 真实 uvicorn 冒烟通过。
- [x] S4 / P1-06 / KF-004：新增 SQLite 表重建迁移 `backend/app/db/legacy_migration.py` 与 CLI `scripts/migrate_s2_s3_database.py`，回填 `owner_id`、重建外键与索引、`--apply` 前自动备份；8 个迁移用例通过。
- [x] P3-02：`chatStream.js` 用 `fetch` + `ReadableStream` 消费 `POST /api/chat/stream`，含 CRLF 归一、残帧保留、401 清理会话。
- [x] P3-03：文档侧栏支持上传、删除（二次确认）、重建索引，状态点区分 ready/processing/failed。
- [x] P3-04：会话侧栏支持列表、打开、重命名、删除，后端补 `GET/PATCH/DELETE /api/chat/*`。
- [x] P3-05：流式回答可取消、可重试，错误分级提示，`aria-live`/`role="alert"`/可访问名称齐备。
- [x] P3-06：React Testing Library 单测 7 套 48 例 + Playwright 浏览器冒烟（打桩 `/api/**`）。
- [ ] P4-05：`PROJECT_REVIEW.md` 式分级自评与 `INSTRUCTION.md` 式零基础上手文档。
- [x] S4 / KF-001：chunk 写 `owner_id`，检索与 fallback 强制按 owner 过滤，双用户回归测试与迁移脚本已完成。
- [x] S4 / KF-003：Ruff 导入排序与两处旧工厂签名已修复，门禁恢复全绿。
- [x] S4 / KF-005：`JWT_SECRET_KEY` 与限流配置进入示例；生产缺密钥启动即失败。
- [x] P2-04：`sources` 升级为 `SourceChunk`，`[n]` 与数组对齐，前端引用芯片可展开。
- [x] P2-06：ADR-003 已接受；`POST /api/chat/stream` 事件序列有单测，断开时部分答案落库。
- [x] KF-020：prompt 明确标注摘录为不可信数据并有结束标记；渲染走 DOMPurify 净化；2 个 prompt 测试 + 净化测试。
- [x] KF-010（部分）：限流边界 5 例 + 端点级 429 测试，固定当前单进程语义。
- [x] S5 / P1-05 / KF-006：ADR-005 已接受；解析与索引移入 `IndexQueue`，上传/重建返回 202，进度复用 `GET /api/documents/{id}`；启动时回收中断任务；6 个队列用例 + 前端轮询 2 例。
- [ ] S6 / P1-07：按 ADR-001 落地 cosine 显式配置、`embedding_model` 与 `embedding_dim` 记录、跨模型查询拒绝。
- [ ] S7 / P2-01：建立 golden set，把 recall@5 与 MRR 基线写入 `docs/evaluation/`（KF-021）。
- [x] Workspace v2 全站五大模块升级（T1–T7 / #8, #10–#15）：2026-12-02 全部完成并关闭对应 Issue（295 backend passed / 88.35%，17 suites 187 frontend passed，build 通过）。
- [ ] Playwright E2E 复跑与补齐：针对 T1–T7 新落地的五大模块（首页枢纽、知识库筛选下载、PDF 阅读器划词提问、文档总结保存导出、学习测验复盘与个人中心改密）执行浏览器端到端回归验收。

## 当前阻塞（挂起，不阻塞主线）

- [ ] 本机未安装 Docker：P0-06 的 `docker compose config`、`docker compose up --build` 与 P0-05 的 Nginx `/api` 反向代理无法验证。解除条件：安装 Docker Desktop 或在有 Docker 的环境执行后回填状态。
- [x] 缺可用 Key 导致 P0-08“有 Key 问答”无法验收 —— 2026-11-25 用 DeepSeek 解除：真实 uvicorn + 真实上传 + 批量/流式问答 + 多轮，23 项断言全通过。剩 Gemini/OpenAI 两分支未跑，以及无效 Key、模型超时两类异常路径仍未验证。
- [ ] 仓库没有远端：改动只在本地 `codex/p0-verification` 分支，`.github/workflows/ci.yml` 尚未真实执行。解除条件：创建远端并推送，确认三个 job 全绿后回填证据。

## P0 收尾

- [ ] P0-07：在完整运行时依赖环境中生成 Python 依赖锁文件。当前 `.venv` 未安装 `sentence-transformers`/torch，直接 `pip freeze` 会得到不完整的锁。
- [ ] P0-05/P0-06：具备 Docker 后验证启动链、健康检查依赖、数据卷与 `/api` 代理，然后回填状态。
- [ ] M0 结项：若 Docker 与 Key 仍不可得，按开发计划 10 节退出条件写书面豁免，把 M0 标为 Done with waiver，不无限期挂起。
- [ ] P4-05：规划 `PROJECT_REVIEW.md` 式分级自评与 `INSTRUCTION.md` 式上手文档，素材随切片积累，不留到最后一周。

## 已识别的技术债

- [ ] `google.generativeai` 已停止维护，运行期持续输出 FutureWarning，需迁移到 `google.genai`（影响 `rag_service.py`）。
- [ ] DOCX 仅提取段落文本，表格内容会丢失；需要在 `DocxParser` 中按正文顺序遍历段落与表格。
- [ ] DOCX 没有分页信息，chunk metadata 不含 `page_number`；P2-04 出结构化引用时需要把缺失页码渲染为“未知”，不能显示为第 1 页。
- [ ] 未安装本地 embedding 模型时回退为零向量，检索没有语义排序；按 ADR-001 第 4 节改为“拒绝索引”或“降级关键词检索”，二选一并入 S6。
- [ ] `GET /api/documents/list` 已标记 deprecated，需在兼容期结束后删除并确认前端与文档不再引用。
- [ ] `GET /api/chat/conversation/{id}` 已标记 deprecated，需在兼容期结束后删除并确认前端与文档不再引用。
- [ ] `services/document_processor.py` 与 `services/rag_service.py` 职责过重，按 `ARCHITECTURE.md` 3.2 的模块边界拆分。
- [ ] 流式端点没有心跳帧，长静默回答依赖 Nginx `proxy_read_timeout`；需要时再补 keepalive。
- [ ] Playwright 用例打桩 `/api/**`，还没有对真实 uvicorn + Chroma 的全栈 E2E。Key 问题已由 DeepSeek 解除，真实链路已固化为 `scripts/smoke_deepseek.py`，但它需要密钥，未接入 CI（KF-021）。
- [x] KF-018：会话写入 URL（`/chat/{id}?doc=`），刷新/深链/前进后退可用，侧栏文档与会话都支持「加载更多」。
- [ ] 索引任务没有取消、优先级与断点续跑；进程重启会丢任务（ADR-005 §5 复审条件）。

## 环境注意事项

- 本机 uvicorn 默认的 ProactorEventLoop 无法 accept 连接（`WinError 10014`），`backend/.env` 已设置 `UVICORN_LOOP=asyncio:SelectorEventLoop`。换机器或部署到 Linux/容器时改回 `auto`。
- 本机访问 `registry.npmjs.org` 极慢，`npm ci` 需加 `--registry=https://registry.npmmirror.com`，否则会在安装阶段长时间挂起；PyPI 同理可用 `mirrors.aliyun.com`。
- `chromadb` 0.6.x 与 `posthog` 8.x 不兼容，requirements 已固定 `posthog>=2.4,<4`，升级 chromadb 时需重新确认。
- `backend/.env`、`frontend/.env.development.local`、`backend/samples/` 均被 gitignore，新环境需从对应 `.env.example` 复制，并运行 `python scripts/make_sample_docs.py` 生成样本文档。
- 本地回环服务在沙箱内无法启动，需提权执行；调试结束后确认没有遗留的 python 或 node 进程。

## Phase 1 入口条件（2026-11-22 调整）

- P0 的 Docker 与 Key 验收被环境阻塞时，按“阻塞项挂起 + 主线继续”推进 Phase 1，不等待解除。
- ADR-004 已在 S2 前完成并 Accepted；进入 S5 前必须完成 ADR-005；ADR-001 已 Accepted。
- 新增依赖先登记到开发计划 20 节，再安装。
- 每个切片收尾保持 `scripts/check.ps1` 绿色（Ruff + mypy + pytest + ESLint + Jest + build）。
