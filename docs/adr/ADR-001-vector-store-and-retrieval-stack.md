# ADR-001 向量库与检索栈选型

> 状态: Accepted | 日期: 2026-11-21 | 决策人: 项目负责人
> 关联任务: P1-07、P2-02、P2-05 | 关联文档: [ARCHITECTURE.md](../../ARCHITECTURE.md) 8/9、[DEVELOPMENT_PLAN.md](../../DEVELOPMENT_PLAN.md) 1.3

## 1. 上下文

KnowFlow AI 的基线来自开源项目 `ai-document-chatbot-main`，使用嵌入式 ChromaDB 保存 chunk 向量与 metadata。2026-11-21 完成第二个参考模板 `pdf-chat-main` 的只读分析，该模板使用另一条技术路线：

- LangChain 0.3 的 `RecursiveCharacterTextSplitter`、`BaseRetriever` 与 LCEL 链组织 RAG 流程。
- LangChain 封装的 FAISS 单一共享索引，磁盘持久化，用 `threading.RLock` 保护读写。
- 通过 `document_id` metadata 做检索后过滤，并用私有属性 `vs.docstore._dict` 判断索引是否为空。

需要决定：本项目继续沿用 ChromaDB 并自建检索层，还是切换到模板的 FAISS + LangChain 组合，或者直接上外部向量数据库。

同时必须处理的既有事实：

- Chroma 集合当前未显式声明距离度量，`get_or_create_collection` 使用默认值，存在与 embedding 模型不匹配的风险（P1-07）。
- 未安装 `sentence-transformers` 时 embedding 回退为零向量，检索能跑通但没有语义排序（`ARCHITECTURE.md` 2.5）。
- 页码 metadata 由 `_page_number_for_chunk` 用片段匹配猜测，跨页 chunk 只记首页，已在本地复现。

## 2. 决策驱动

1. `AGENTS.md` 3 规定不得为单个小功能引入大型框架，新增依赖必须说明用途、替代方案与维护成本。
2. 检索必须支持按 `document_id`、页码等 metadata 过滤（P2-05 页码过滤、多文档权限隔离）。
3. 向量库与 embedding 模型必须可替换，替换时要能全量重建索引（`ARCHITECTURE.md` 8）。
4. 单人 6 周交付窗口，运维复杂度必须低：开发期不引入需要单独部署的服务。
5. 求职作品集需要能讲清取舍，而不是堆砌框架名词。

## 3. 备选方案

| 方案 | 描述 | 优点 | 缺点 |
|---|---|---|---|
| A. ChromaDB + 自建检索层（选定） | 保留嵌入式 Chroma，显式配置 cosine；在 `app/services/` 内定义 `VectorStore` 与 `Retriever` 协议，业务层只依赖协议 | 零额外部署；metadata `where` 原生过滤；已有代码与测试可延续；抽象层保证可替换 | 需要自己实现混合检索与融合逻辑；Chroma 大规模数据性能有限 |
| B. FAISS + LangChain（模板路线） | 采纳 `pdf-chat-main` 的索引与链式编排 | 模板已验证可用；LangChain 生态组件多 | 引入 langchain/langchain-community/faiss 多个重依赖，违反驱动 1；FAISS 无 metadata 存储，过滤只能在召回后做，`k` 需要放大且命中率不可控；索引判空依赖私有属性 `docstore._dict`；`allow_dangerous_deserialization=True` 加载 pickle 存在反序列化风险；LangChain 版本演进快，锁版本维护成本高 |
| C. 立即迁移 Qdrant 或 pgvector | 直接上生产级向量库 | 支持大规模、过滤与副本 | 需要独立服务与 Docker 编排，本机当前无 Docker，会阻塞整条主线；对作品集的边际收益低于其时间成本 |

## 4. 决策

采用方案 A，并附加以下强约束：

1. Chroma 集合必须显式声明 `hnsw:space = cosine`，配置项化，禁止依赖库默认值（P1-07）。
2. 集合 metadata 记录 `embedding_model` 与 `embedding_dim`；查询时模型或维度不一致必须拒绝检索并返回明确错误，不允许静默给出错误排序结果。
3. 未安装本地 embedding 模型且无 OpenAI Key 时，不得写入零向量后宣称检索可用；降级策略二选一并写入配置：拒绝索引（返回 503）或降级为关键词检索，禁止静默零向量。
4. 业务代码只依赖 `app/services/retrieval/` 下的 `VectorStore` 与 `Retriever` 协议，禁止在路由或 RAG 服务中直接调用 `chromadb` API，为后续迁移 Qdrant/pgvector 保留出口。
5. 页码只来自解析结果，检索过滤使用 Chroma `where` 而不是召回后截断（P1-02、P2-05）。
6. 不引入 LangChain 与 FAISS。模板中值得借鉴的是页级分块、metadata 结构与引用协议，这些按 `DEVELOPMENT_PLAN.md` 1.3 的映射吸收。
7. 方案 C 保留为 P5 候选；启动前必须补 ADR，并提供全量重建索引脚本与双写验证方案。

## 5. 后果

正面：

- 依赖面保持最小，`requirements.txt` 不因检索栈新增重量级包。
- 开发期无需额外服务，本地与容器部署路径一致。
- metadata 原生过滤让文档级权限隔离和页码过滤可以下推到向量库，命中率和延迟都更可控。

负面与风险：

- 混合检索、RRF 融合与重排需要自研，工作量落在 P2-02、P2-03。
- 嵌入式 Chroma 在百万级 chunk 或高并发写入下会成为瓶颈，触发条件见第 6 节。
- 自建 `VectorStore` 抽象若设计过窄，迁移时仍要改业务代码；用协议加集成测试来控制这一风险。

## 6. 复审与回退

出现以下任一情况时重启本决策，并新增 ADR 记录：

- 单集合 chunk 数超过 50 万，或 P95 检索延迟超过 500ms。
- 需要多副本水平扩展、跨进程并发写入或独立备份策略。
- 需要向量库侧的 RBAC 与多租户隔离。

回退路径：因为业务层只依赖协议，迁移时新增一个 `VectorStore` 实现，用重建索引脚本按 `document_id` 分批双写，比对 recall@5 与 MRR 无回退后切换，旧实现保留一个版本周期。

## 7. 验证记录

- 2026-11-19：离线主链路（上传、解析、分块、入库、检索、回答）实测通过；确认跨页 chunk 页码缺陷与零向量降级缺陷。
- 2026-11-21：完成 `pdf-chat-main` 只读架构分析，确认其 FAISS 后过滤与私有属性依赖问题，形成本 ADR。
- 待验证：cosine 显式配置后的检索指标基线（S6、S7），以及跨模型查询拒绝路径的自动化测试。
