# TODO

> 最后更新: 2026-11-22 | 当前阶段: Phase 0 收尾 + Phase 1 切片 S1 | 完整计划见 [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md)

本文档只维护“现在可以执行的任务”。已完成事项和验证结果见 `CHANGELOG.md`，验收标准与切片顺序见开发计划 19 节。

## 现在就开始（双模板融合主线）

- [ ] S1 / P1-01：抽出 `Parser` 协议与后缀注册表，PDF 改用 `import pymupdf`，`.doc` 明确拒绝；先写失败测试。
- [ ] S1 / P1-02：分块改为按页切分（借鉴 `pdf-chat-main`），删除 `_page_number_for_chunk` 片段猜测；补“两页短文本 PDF 合并为单 chunk”的页码回归测试。
- [ ] S2 / P1-03：先写 ADR-004，再引入 SQLAlchemy 与 `documents` 表（三态 status、`error_message`、`page_count`、`chunk_count`），落地 list、get、delete、reindex 与级联删除。
- [ ] S3 / P1-04：`conversations` 与 `chat_messages` 落库，替换 `routers/chat.py` 的内存字典，首条用户消息自动生成标题。
- [ ] S4 / P1-06：上传四道校验（扩展名、MIME、magic bytes、大小）、JWT 认证、CORS 收敛与限流。
- [ ] S5 / P1-05：先写 ADR-005，再把解析与索引移出请求线程，提供 `/api/jobs/{id}` 进度查询。
- [ ] S6 / P1-07：按 ADR-001 落地 cosine 显式配置、`embedding_model` 与 `embedding_dim` 记录、跨模型查询拒绝。
- [ ] S7 / P2-01：建立 golden set，把 recall@5 与 MRR 基线写入 `docs/evaluation/`。

## 当前阻塞（挂起，不阻塞主线）

- [ ] 本机未安装 Docker：P0-06 的 `docker compose config`、`docker compose up --build` 与 P0-05 的 Nginx `/api` 反向代理无法验证。解除条件：安装 Docker Desktop 或在有 Docker 的环境执行后回填状态。
- [ ] 缺少可用的 Gemini/OpenAI Key：P0-08 的“有 Key 问答”验收无法执行。解除条件：拿到 Key 后补做正常引用、无效 Key、模型超时三类路径。
- [ ] 仓库没有远端：改动只在本地 `codex/p0-verification` 分支。解除条件：创建远端并推送。

## P0 收尾

- [ ] P0-07：在完整运行时依赖环境中生成 Python 依赖锁文件。当前 `.venv` 未安装 `sentence-transformers`/torch，直接 `pip freeze` 会得到不完整的锁。
- [ ] P0-05/P0-06：具备 Docker 后验证启动链、健康检查依赖、数据卷与 `/api` 代理，然后回填状态。
- [ ] M0 结项：若 Docker 与 Key 仍不可得，按开发计划 10 节退出条件写书面豁免，把 M0 标为 Done with waiver，不无限期挂起。
- [ ] P4-05：规划 `PROJECT_REVIEW.md` 式分级自评与 `INSTRUCTION.md` 式上手文档，素材随切片积累，不留到最后一周。

## 已识别的技术债

- [ ] `google.generativeai` 已停止维护，运行期持续输出 FutureWarning，需迁移到 `google.genai`（影响 `rag_service.py`）。
- [ ] PyMuPDF 提示 `import fitz` 已废弃，应改为 `import pymupdf`（并入 S1 / P1-01）。
- [ ] 实测确认跨页 PDF 的 chunk 只记录首页 `page_number`（并入 S1 / P1-02）。
- [ ] 未安装本地 embedding 模型时回退为零向量，检索没有语义排序；按 ADR-001 第 4 节改为“拒绝索引”或“降级关键词检索”，二选一并入 S6。
- [ ] `GET /api/documents/list` 是占位实现，S2 完成后进入兼容期并删除。
- [ ] `services/document_processor.py` 与 `services/rag_service.py` 职责过重，按 `ARCHITECTURE.md` 3.2 的模块边界拆分。

## 环境注意事项

- 本机 uvicorn 默认的 ProactorEventLoop 无法 accept 连接（`WinError 10014`），`backend/.env` 已设置 `UVICORN_LOOP=asyncio:SelectorEventLoop`。换机器或部署到 Linux/容器时改回 `auto`。
- 本机访问 `registry.npmjs.org` 极慢，`npm ci` 需加 `--registry=https://registry.npmmirror.com`，否则会在安装阶段长时间挂起；PyPI 同理可用 `mirrors.aliyun.com`。
- `chromadb` 0.6.x 与 `posthog` 8.x 不兼容，requirements 已固定 `posthog>=2.4,<4`，升级 chromadb 时需重新确认。
- `backend/.env`、`frontend/.env.development.local`、`backend/samples/` 均被 gitignore，新环境需从对应 `.env.example` 复制，并运行 `python scripts/make_sample_docs.py` 生成样本文档。
- 本地回环服务在沙箱内无法启动，需提权执行；调试结束后确认没有遗留的 python 或 node 进程。

## Phase 1 入口条件（2026-11-22 调整）

- P0 的 Docker 与 Key 验收被环境阻塞时，按“阻塞项挂起 + 主线继续”推进 Phase 1，不等待解除。
- 进入 S2 前必须完成 ADR-004，进入 S5 前必须完成 ADR-005；ADR-001 已 Accepted。
- 新增依赖先登记到开发计划 20 节，再安装。
- 每个切片收尾保持 `scripts/check.ps1` 绿色（Ruff + mypy + pytest + ESLint + Jest + build）。
