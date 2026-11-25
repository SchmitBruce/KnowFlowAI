# ADR-005 后台索引与任务可见性

> 状态: Accepted | 日期: 2026-11-25 | 决策人: 项目负责人
> 关联任务: S5 / P1-05、KF-006 | 关联文档: [DEVELOPMENT_PLAN.md](../../DEVELOPMENT_PLAN.md) 6.3、[known_issues.md](../known_issues.md) KF-006

## 1. 上下文

上传接口在请求内完成“解析 → 分块 → embedding → 写 Chroma”。一个 50 MB 的 PDF 在普通笔记本上要几十秒到几分钟，请求线程被占满，浏览器 120 秒超时先到，用户看到失败而服务端还在索引；同一 worker 上的其他请求也被拖慢。

聊天两条路径已在 P2-06 移入线程池，上传是最后一处同步重活。S5 的目标是“大文档上传不阻塞，索引进度可查”。

可选的实现形态：

1. FastAPI `BackgroundTasks`。
2. 进程内线程池 + 数据库状态字段。
3. 独立任务队列（Celery / RQ / ARQ）。
4. 独立 worker 进程读数据库轮询。

## 2. 决策

### 2.1 文档行本身就是任务记录

不新增 `jobs` 表。`documents` 已有 `status`（`processing` / `ready` / `failed`）、`error_message`、`updated_at`，索引是本项目唯一的后台任务，再造一张与文档一对一的表只增加一次 join 和一处一致性风险。

代价是“任务”这个概念被绑在文档上：将来出现与文档无关的任务（批量重建、清理、评估）时必须再建任务表。这一点写在 §5 的复审条件里。

### 2.2 进程内线程池，不引入外部队列

`app/services/index_queue.py` 用 `ThreadPoolExecutor`（默认 2 个线程，`INDEX_WORKERS` 可调），提交的载荷只有 `document_id`。选择理由：

- 索引是 IO + CPU 混合（PyMuPDF 解析、HTTP embedding、本地 Chroma 写入），线程即可释放事件循环；请求本来就在 `def`（线程池）里跑，不需要 asyncio 版队列。
- 引入 Celery/RQ 会带进 broker（Redis/RabbitMQ），与当前“SQLite + 单机 Chroma”的部署形态不匹配，也违背 `DEVELOPMENT_PLAN.md` 的“ADR-005 之前不引入 Celery/RQ”。
- 任务状态已经在数据库里，进程重启后不需要从 broker 恢复。

`BackgroundTasks` 被排除：它在响应发出后仍占用同一个请求的线程池槽位，无法限制并发，也没有排队上限，大文件并发上传时会同时开满所有线程。显式线程池至少能限定并发数。

### 2.3 上传返回 202，错误从 HTTP 状态迁移到文档状态

`POST /api/documents/upload` 校验完（扩展名、MIME、magic bytes、大小）后写文件、落 `processing` 行、入队，返回 `202 Accepted` 与 `status: "processing"`。

解析或 embedding 失败**不再**返回 422/500，而是把文档标成 `failed` 并写 `error_message`，前端轮询读到后展示。这是本决策最明显的代价：调用方从“一次请求拿到成败”变成“拿 202 再查状态”。接受它的理由：

- 解析失败本来就是异步才知道的事，假装同步只能把超时当失败。
- 前端已经有 `processing` / `failed` 状态点和错误提示（P3-03），不需要新增界面。
- 同步校验仍然留在请求内，因此 415/413/400 这类“文件根本不该收”的错误依旧是即时的。

`POST /api/documents/{id}/reindex` 同样入队并返回 202；文档处于 `processing` 时返回 409，避免两个任务同时写同一份 chunk。

### 2.4 重复提交幂等，重启后回收

- 同一 `document_id` 在队列里只会有一份（集合去重），重复上传/重建不会放大负载。
- 进程重启会丢掉排队中的任务，而数据库里留下永远 `processing` 的行。启动时 `reconcile_interrupted_documents()` 把这些行标成 `failed`，文案明确要求用户点 Reindex。这是“进程内队列”必须付的账，写在 §5。

### 2.5 进度查询复用文档接口

不新增 `/api/jobs/{id}`。`GET /api/documents/{id}` 已经返回 `status`、`error_message`、`page_count`、`chunk_count`，足够前端显示“索引中 → 就绪/失败”。前端 1.5 秒轮询一次，任何文档处于 `processing` 时才轮询，3 分钟后停止（避免服务端卡死时无限请求）。

`DEVELOPMENT_PLAN.md` 中原计划的 `/api/jobs/{id}` 因此作废，进度语义由文档资源承担。

## 3. 被否决的方案

| 方案 | 否决理由 |
|---|---|
| `BackgroundTasks` | 与请求共用线程池、无并发上限、无排队可见性 |
| 独立 `jobs` 表 | 与文档一对一，收益只有“叫法”，多一处一致性风险 |
| Celery / RQ | 需要 broker，与单机 SQLite 部署不匹配；ADR-005 之前明确不引入 |
| 同步索引 + 调大超时 | 只把失败推迟，吞吐与首字节延迟都不改善 |

## 4. 验证

- `test_index_queue.py`：入队后立即返回、任务完成后状态变 `ready`、解析失败变 `failed`、重复提交只跑一次、`shutdown` 后拒绝新任务、`reconcile_interrupted_documents` 回收残留行。
- `test_document_router.py`：上传返回 202 且 `status=processing`，轮询到 `ready`；重建索引 202；`processing` 时重建返回 409。
- 前端 `App.test`/`App.routing.test`：上传后轮询两次把“Indexing”变成“Ready”。
- E2E：上传打桩返回 202，随后 `GET /api/documents` 由 `processing` 变 `ready`，侧栏状态点同步。

## 5. 代价与复审条件

代价：

- 进程崩溃会丢任务，需要用户手动 Reindex；没有断点续跑。
- 单进程内排队，多 worker 部署时每个 worker 各自持有线程池，没有全局并发上限。
- 也没有跨进程的“谁在跑”概念：多 worker 时任一 worker 启动都会把别的 worker 正在跑的 `processing` 行标成 `failed`，随后真正跑完的任务又把它写成 `ready`。表现为短暂的状态抖动，不会丢数据。部署成多 worker 之前必须先解决这一点。
- 没有取消接口：用户删除文档时，已在执行的任务不会被中断，只能保证写库时找不到行就退出。

复审触发条件（任一满足）：

- 部署多 worker 或多实例，需要全局并发与去重。
- 出现与文档无关的后台任务（批量重建、评估、清理）。
- 需要任务取消、优先级、重试退避或进度百分比。
- 索引时长成为常态（> 2 分钟占比高），需要独立 worker 进程隔离 CPU。
