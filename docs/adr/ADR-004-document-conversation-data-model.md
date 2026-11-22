# ADR-004 文档、会话与用户的数据模型

> 状态: Accepted | 日期: 2026-11-22 | 决策人: 项目负责人
> 关联任务: P1-03、P1-04、P1-06、P1-05 | 关联文档: [ARCHITECTURE.md](../../ARCHITECTURE.md) 4、[DEVELOPMENT_PLAN.md](../../DEVELOPMENT_PLAN.md) 5.1

## 1. 上下文

基线没有关系数据库：文档列表是占位接口，会话存在进程内字典，服务重启即丢失。`pdf-chat-main` 参考模板已经验证了 SQLAlchemy 2.0 + SQLite 的可行组合，并给出了文档、会话、消息三张表的字段，但存在三个不能直接照搬的问题：

- 在请求线程内同步完成解析与索引，大文档会阻塞接口（P1-05）。
- 使用 `datetime.utcnow()`，产出不带时区的本地时间。
- 删除只看数据库记录，没有说明如何清理向量库与磁盘文件。

S2 起引入持久化层，需要先固定表结构、状态机与级联边界，避免后续在 S3 会话、S4 认证、S5 任务队列中反复改表。

## 2. 决策

采用 SQLAlchemy 2.0 ORM，开发期 SQLite（`backend/data/knowflow.db`），生产可切换到 PostgreSQL。业务代码通过 `Session` 依赖访问，不在路由内直接写 SQL。

### 2.1 表结构

```text
users(id, email unique, password_hash, role, created_at)                     # S4
documents(id, owner_id nullable, original_filename, stored_filename,
          file_path, file_size_bytes, page_count, chunk_count,
          status, error_message, summary, created_at, updated_at)            # S2
conversations(id, owner_id nullable, document_id nullable, title,
              created_at, updated_at)                                        # S3
chat_messages(id, conversation_id, role, content, sources_json, created_at)  # S3
jobs(id, document_id, type, status, progress, error, created_at, finished_at) # S5
```

约束：

- 主键统一 UUID 字符串（36 字符），由应用层生成，便于跨库迁移。
- `documents.status` 只允许 `processing`、`ready`、`failed` 三种值，由服务层校验，不用数据库枚举以避免 SQLite 方言差异。
- `documents.error_message` 在 `failed` 时必须写入可读原因，其他状态保持 `NULL`。
- 所有时间戳使用 `datetime.now(UTC)`，存储为带时区语义的 UTC 值。
- `conversations.document_id` 与 `chat_messages.conversation_id` 使用外键加 `ON DELETE CASCADE`，同时在 ORM 关系上声明 `cascade="all, delete-orphan"`。
- `owner_id` 在 S4 之前允许 `NULL`，S4 引入认证后通过迁移回填并要求非空。

### 2.2 级联边界

数据库级联只负责关系数据。删除一份文档时，服务层必须按固定顺序执行：

1. 删除 Chroma 中 `document_id` 匹配的全部 chunk。
2. 删除磁盘上的原始文件（缺失文件不算失败，记录警告）。
3. 删除 `documents` 行，`conversations` 与 `chat_messages` 随外键级联删除。

任一步失败时保留数据库记录并返回 500，避免出现“数据库已删、向量库还在”的半删除状态；日志记录当前步骤与 `document_id`。重复删除已不存在的文档返回 404。

### 2.3 状态流转

```text
processing --索引成功--> ready
processing --解析或写入失败--> failed
failed --reindex--> processing --> ready | failed
ready --reindex--> processing --> ready | failed
```

上传接口在落盘后立即创建 `processing` 记录；索引成功后写 `page_count`、`chunk_count` 并切换为 `ready`；失败时写 `error_message`，保留记录供前端展示。

### 2.4 迁移策略

S2 至 S3 的初始表由启动时 `create_all` 幂等创建，不改已有列。需要改列或回填数据时，再新增 `backend/app/db/migrations/` 下的编号幂等脚本并在 CHANGELOG 记录。引入 Alembic 的时机是第一次生产部署或第一次破坏性列变更，两者取先到者。

## 3. 后果

正面：

- 文档、会话、任务共享一套会话管理与 UTC 时间约定。
- 关系数据可用 SQL 查询与分页，向量库只承担检索职责。
- 级联顺序写死之后，删除与重建索引都有可测试的边界。

负面与风险：

- SQLite 的并发写入能力有限，生产前要评估 PostgreSQL 切换成本（连接串、`ON DELETE` 行为、时间类型）。
- 外部存储（Chroma、磁盘）无法参与数据库事务，必须靠服务层补偿；当前采用“先清理外部、后删记录”的顺序降低不可逆风险。
- 手写迁移在多人协作时会累积技术债，触发 Alembic 的条件必须执行。

## 4. 验证方式

- 表结构测试：默认值、状态取值、时间戳带时区。
- 服务测试：删除文档时依次调用向量库删除与文件删除，失败时记录保留。
- 接口测试：list、get、delete、reindex 的正常路径与 404 路径。
- 端到端：上传两份文档后删除其中一份，确认列表、向量库与磁盘状态一致。

2026-11-22 验证记录：

- S2 文档注册表、分页、删除与 reindex 测试通过。
- S3 会话/消息在数据库重开后恢复，标题截断、历史截取、未知会话、跨文档切换和 RAG 失败回滚测试通过。
