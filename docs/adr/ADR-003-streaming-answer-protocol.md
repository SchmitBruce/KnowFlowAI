# ADR-003 流式回答协议

> 状态: Accepted | 日期: 2026-11-24 | 决策人: 项目负责人
> 关联任务: P2-06 | 关联文档: [DEVELOPMENT_PLAN.md](../../DEVELOPMENT_PLAN.md) 6.1、[ARCHITECTURE.md](../../ARCHITECTURE.md) 3.2

## 1. 上下文

当前 `POST /api/chat/` 是“一次性返回”：请求线程内完成检索与整段生成，浏览器在模型返回全部 token 前只能转圈。参考模板 `pdf-chat-main` 已经用 SSE 验证了逐字输出的可行性，事件语义为 `start` / `sources` / `token` / `error` / `close`。

融合时不能照搬实现，原因有三：

- 模板用 Jinja2 SSR + 原生 `EventSource`，而本项目是 React SPA + Bearer Token。`EventSource` 既不能带 `Authorization` 头，也不能发 POST body，直接照搬会让认证与请求体全部失效。
- 模板在请求处理函数里同步生成，没有说明客户端断开后如何释放生成器、如何落库。
- 本项目已经实现结构化引用（P2-04）与按 `owner_id` 强制的向量隔离（KF-001），流式路径必须复用同一套检索与鉴权，不能另开一条“绕过过滤”的捷径。

## 2. 决策

### 2.1 传输与端点

- 端点：`POST /api/chat/stream`，请求体与 `POST /api/chat/` 完全一致（`message`、`conversation_id`、`document_id`）。
- 响应：`text/event-stream`，由 Starlette `StreamingResponse` 驱动，不引入 `sse-starlette` 等新依赖。
- 客户端形态：浏览器用 `fetch` + `ReadableStream` 解析（因为需要自定义 `Authorization` 头与 JSON body），前端流式渲染归 P3-02。
- 保留 `POST /api/chat/` 不变，非流式路径与流式路径共用检索、prompt 与引用构建，避免两套答案逻辑漂移。

### 2.2 事件序列

帧格式固定为：

```text
event: <name>
data: <单行 JSON>

```

一个事件一个 JSON 对象，不做多行 `data:` 拼接。

正常路径：

```text
start   { conversation_id }
sources { sources: [SourceChunk...] }
token   { text: "..." }        # 0..N 次
close   { conversation_id, message_id, finish_reason: "complete", token_count }
```

失败路径：`error` 之后的 `close` 使用 `finish_reason: "error"`；客户端断开时没有接收方，`finish_reason` 记为 `"cancelled"`（写日志与持久化标记，不发送帧）。

`close` 即终止符，不使用 `[DONE]` 之类的魔法字符串：事件名已经承担类型信息，再加哨兵会让解析器出现两套结束条件。

事件体是 Pydantic 模型（`app/models/events.py`），序列化逻辑集中在 `to_sse()`，测试直接断言字节帧，不只测字典。

### 2.3 首事件时机

`start` 在进入流之后**立即**发送，早于检索。理由：检索与模型首 token 合计可能超过 1 秒，先发 `start` 让前端可以立刻建立“正在回答”的 UI 状态；`conversation_id` 在此时已经落库，前端拿到即可用于刷新与续聊。

代价是 `start` 之后仍可能失败，所以协议要求 `error` 必须带用户可读但无内部细节的 `message`，且 `close` 必须紧随其后。

### 2.4 错误语义

| `error.code` | 触发条件 | 客户端建议 |
|---|---|---|
| `generation_failed` | 检索或模型生成抛错 | 提示可重试，保留已显示的部分文本 |
| `internal_error` | 未预期异常 | 提示刷新或稍后再试 |

- `error.message` 只描述“发生了什么”，不回传 provider 原始报错、堆栈或上游响应体。
- 细节写日志（含 `request_id`、`conversation_id`、`document_id`），与 `POST /api/chat/` 的 500 路径一致。
- 一旦发出 `token`，不再回退到下一个 provider：中途切换模型会让回答出现两种措辞甚至互相矛盾。provider 回退只在**尚未产出任何 token**时允许。

### 2.5 持久化与断开

- 会话行在开始流之前创建并提交，保证 `start` 里的 `conversation_id` 有效；`title` 仍取自首条用户消息。
- 正常结束：写入用户消息与助手消息（含结构化 `sources`），提交后发送 `close`。
- 生成中途失败或客户端断开：若已经产出文本，按已产出的内容落库，`finish_reason` 记为 `error` / `cancelled`；若一个字都没产出，删除本次新建的会话，避免留下“有标题无内容”的空会话。已有会话不做删除。
- 数据库写入使用**独立短生命周期会话**。FastAPI 0.106 起，`yield` 依赖的清理发生在响应体开始流式发送之前，继续复用请求作用域的 `Session` 会在生成器里操作已关闭的连接。实现上从请求会话取 `Engine`，在生成器内按需开新会话。
- 生成器 `finally` 中完成清理，保证客户端断开时向量/数据库资源不被悬挂。

### 2.6 线程模型

- 事件循环内不做同步 IO：检索与模型流式迭代都通过 Starlette `run_in_threadpool` / `iterate_in_threadpool` 执行。
- 每个 `token` 的 `next()` 在同一个 worker 线程内推进，保证生成器亲和性。
- 不引入心跳帧。代理层可能因静默而断开长连接，由 Nginx 配置 `proxy_buffering off` 与更长的 `proxy_read_timeout` 处理；真正的 keepalive 放在后续需要时再加。

### 2.7 明确非目标

- 断点续传 / 可恢复流（需要服务端缓存与游标）。
- 多 worker 间广播（流由单个 worker 持有）。
- token 预算与截断策略（P2-04 遗留，归 RAG 质量任务）。
- 首 token 与整段耗时指标（P4-03 暴露；当前只写结构化日志）。
- 前端流式渲染（P3-02，且被 KF-002 前端认证阻塞）。

## 3. 后果

正面：

- 用户看到逐字输出，长回答的感知延迟显著下降；`sources` 先于正文到达，引用可以即时展示。
- 流式与非流式共用检索、prompt、引用构建，测试只需覆盖一份答案逻辑。
- 事件模型可单测，协议变更时不必启动服务器。

负面与风险：

- 一条 SSE 路径包含“已发送但未落库”的中间态。客户端断开后服务端仍可能继续写库，前端需要以 `close` 或重新拉取会话为准。
- 每个流额外持有一个数据库会话与一个 worker 线程，并发上限受线程池约束；高并发需要 P4-03/P4-04 的限流与容量规划。
- 没有心跳时，某些中间代理会在静默 60 秒后断开；当前由 Nginx 超时配置兜底，必须在部署时保持同步。
- 中途失败会把部分答案写进历史，需要产品侧在 UI 上区分“完整”与“中断”的回答（`finish_reason` 尚未进入消息响应模型，属于后续 UI 任务）。

## 4. 验证方式

- 事件序列：`start` → `sources` → 多个 `token` → `close`，且 `close.finish_reason == "complete"`。
- 内容一致性：所有 `token.text` 拼接后等于落库的助手消息内容。
- 引用一致：`sources` 事件与落库 `sources_json` 相同。
- 失败路径：生成器抛错时先 `error` 后 `close`，新会话被清理，库里没有半条消息。
- 鉴权：无 Token 返回 401，不进入流；越权 `document_id` 返回 404；会话跨文档切换返回 409。
- 序列化：每个事件模型输出的帧可被 `event:` / `data:` 两行解析，`data` 为合法 JSON。

2026-11-24 验证记录见 `docs/development_log.md` 第 11 节与 `docs/current_progress.md` 门禁快照。
