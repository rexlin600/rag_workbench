# CHANGELOG

> 本文档由《功能迭代计划》演化而来（2026-10-05），全量历史可溯 git。
> 版本标签与 git annotated tag 一一对应（`git tag -l` / `git log <tag>`）。
> 注：仓库另有历史遗留标签 `v1.0`（20260519）/ `v2.0`（20260521 LangChain+LangGraph 重构）/ `v2.1`（20260930），为早期临时打点，与本文档的里程碑序列（`v0.1.0` ~ `v1.4.0`）相互独立。
> 基线阈值图例：🟢 合格 · 🟠 不合格（F≥0.85 · AR≥0.75 · CP≥0.70 · CR≥0.80 · 引用≥0.80）。

---

## 1. 变更历史

| 版本标签 | 变更日期 | 核心交付 | 验收交付 |
|---|---|---|---|
| `v0.1.0` | 20251216 ~ 20251229 | 1. 工程初始化：单体原型（FastAPI + 前端 + PG） | 1. 仓库骨架与基础链路跑通 |
| `v0.2.0` | 20260524 ~ 20260529 | 1. monorepo 双服务架构重构（schema 隔离、前端清理）<br>2. 子包按职责重命名（lite_llm_studio / lite_data_hub / lite_graph_rag） | 1. 双服务独立部署脚本与文档<br>2. Codex review 9 处文档问题修复 |
| `v0.3.0` | 20260602 ~ 20260623 | 1. Phase 1.1 混合检索：BM25 与向量双路 + RRF 融合，按向量库能力分发<br>2. Phase 1.2 父子切块 Small-to-Big（子块检索→父窗注入）<br>3. Phase 2.2 Document Grading 文档三档分级与可回答性判断<br>4. Phase 2.4 CRAG 纠正性检索循环（换向重写补救）<br>5. Phase 2.x 上下文压缩（Embedding/LLM 双模式）<br>6. Phase 3.1 Self-RAG 生成自检与加固重生成<br>7. Phase 3.3 Lost-in-the-Middle V 形重排 | 1. Phase 1~3 全链路测试通过（v7.3 文档归档）<br>2. 定策注记：3~7 于 202609 主链瘦身退役（结论保留、能力下线，短主链原则） |
| `v0.4.0` | 20260910 | 1. 双应用合并为统一 RAG Workbench（单 FastAPI + 单 Vue SPA + 单 PG 分域表）<br>2. 无状态 RAG 核心边界确立（身份/会话/消息/记忆归调用方）<br>3. 会话记忆预算制 + 库表前缀对齐 | 1. 全量回归通过<br>2. 服务边界契约固化 |
| `v0.5.0` | 20260911 ~ 20260923 | 1. 文档加工管道成熟：15 种加载器（PDF 三路径/Word/Excel/PPT 等）+ 6 种切块策略（递归/Markdown 标题/语义/父子/按记录）<br>2. 流水线产物登记表 + JSONL 原子写 + 级联删除<br>3. 加工任务 PG 化（状态落库、多 worker 轮询、断线可恢复）<br>4. 递归切块增强（多行分隔符/按条切）与加工弹窗重构 | 1. 3072 块新闻语料全量加工 0 失败<br>2. 孤儿任务回收与处理中/失败状态前端可视 |
| `v0.6.0` | 20260914 ~ 20260924 | 1. 双路全库混合检索定型：Milvus 3 升级 + 服务端 BM25 + 客户端加权 RRF<br>2. 无统计锚点保底（确定性选词 + must-recall 通道）<br>3. AI 配置与资源治理：配置驱动提示词（库表化）、联网检索迁入共享配置、AI 配置/问答配置分离<br>4. 评测独立 worker 化 + P95/引用覆盖率采集 + 首 Token 优化（砍前置 LLM 往返）<br>5. G0 图存储协议：`BaseGraphStorage` + Neo4j 后端 + 领域适配层 + 图检索节点默认关闭 fail-open | 1. **Golden 基线 v2 冻结**（run 13/20 双跑：F 0.962 / CR 0.934，两轮差 ≤0.014）<br>2. Milvus 稀疏路实战验证（run 20 全量 ok）<br>3. G0 收口（图路重接顺序编排验证） |
| `v0.7.0` | 20260924 ~ 20260929 | 1. G1a 六模式骨架（模式=路径命名集合，里程碑门控）<br>2. G1 图谱构建流水线：章节窗口抽取 / 确定性 ID / 字面归并 / 预算护栏 / dry-run 报价<br>3. LLM 响应缓存（rag_llm_cache）+ JSON 回放入图<br>4. GraphSync 增量三件套（内容哈希变更检测 / source_keys 精确删除 / 缓存复用）<br>5. 本体词表（POLE+O 基础层 + 领域包）+ 抽取 LLM/提示词配置化 + 独立 worker（心跳/停机续跑）<br>6. 图存储正规化（动态语义边类型 + BuildState 外置）<br>7. AI 配置对齐 社区开源知识库框架：模型目录级联 + 向量库类型化 + 启动迁移自愈 | 1. 全量 3072 块 → 22694 实体 / 29462 关系，0 失败<br>2. 二次 rebuild 缓存命中 3071/3072（近零 token）<br>3. G1 DoD 复测通过（孤儿率 3.3% / quote 覆盖 100% / 反向重复率 0.31%） |
| `v0.8.0` | 20260930 | 1. G2 局部图检索：问句实体链接（精确 + 跨度去重叠贪心）→ 1~2hop 受限展开 → 证据块序列化<br>2. 纯图路契约 graph_only + no_link fail-open 回退 hybrid<br>3. hub 实体直达边保送 + 查询感知排序（缺陷修复）<br>4. 别名包含匹配 + 证据块指代注（简称可达性）<br>5. 图检索延迟分相埋点 | 1. local Golden 独立基线双跑冻结（run 26/27）<br>2. 图检索延迟 P95 522ms ≤ 1.5s 门槛<br>3. no_link 回退价值实证（4 题回退后 F=1.0） |
| `v0.9.0` | 20260930 | 1. G3 社区与全局检索：Leiden 层次化社区 + 社区多级摘要 + 摘要向量化 + global/graph 模式<br>2. 构建状态体系（社区状态入库 + 阶段标准状态 + 过期判定）<br>3. 社区摘要/描述合并按单元 fail-open（内容审查韧性） | 1. global/graph Golden 基线（run 28/29，社区版对照基线）<br>2. story_fanren 第二场景实跑（1143 社区 / 17091 向量行） |
| `v1.0.0` | 20261001 | 1. **去社区化退役**：社区检测/摘要/状态/UI 全链下线，global 内核换装轻图方案（双层关键词 + 实体/关系向量 + 受限图扩展 + 源文回捞，LazyGraphRAG 路线）<br>2. 任务管线 graph_community → graph_index（纯 embedding 零 LLM） | 1. knowledge_news 索引 74466 行（1503s）<br>2. 宏观题带引文综合回答实跑验证<br>3. 六模式全量放开（可用性=产物登记） |
| `v1.1.0` | 20261001 ~ 20261002 | 1. G4 图证据富化：源文回捞（引文锚点窗口）/ 多源块 / text units 补充 / 三池配比<br>2. 评测与问答编排解耦（模式按次选择 + 参数按 run 快照归档）<br>3. 规划器路由（零 LLM 规则路由）+ 加权 RRF<br>4. 图检索索引增量更新（活图 diff 只嵌入差异）<br>5. 图谱纠偏编辑 MVP（cytoscape 浏览页 + 编辑/删除/合并联动索引）<br>6. 评测任务页六模式 Tab + 服务端分页 | 1. 纯图模式证据量补足（73/76 拒答题 GT 均在源文档）<br>2. 索引增量只嵌入差异行验证<br>3. 真实 Neo4j 冒烟通过（搜索/子图/纠偏联动） |
| `v1.2.0` | 20260930 ~ 20261003 | 1. 评测韧性收口：任务串行 + QA/RAGAS 两阶段并发 + 评分沙箱硬终止<br>2. RAGAS 评分韧性：完整指标预算 300s + 缺失指标独立沙箱定向重试<br>3. **图检索质量三修复**：纯图模式放开精排（阈值置空）/ mix 图块席位上限 / 三池配额保底语义 | 1. **六模式同尺基线收官**（13 run 三题集，零 QA 错误零伪装）<br>2. graph F 0.562→0.922、global@全局 CR 0.352→0.571<br>3. mix 门禁达标（CR 反超 hybrid）<br>4. 生产门禁：全量 pytest + 前端构建通过 |
| `v1.3.0` | 20261004 | 1. 题集二期·向量难检索题集（跨块两跳链 + 问句仅锚定首实体 + 稠密对抗验证 + 金块级去重）<br>2. 实体链接精度修复（包含回退长度比闸门 + 两遍贪心选取）<br>3. 路由桥接规则（bridging_reference → mix）<br>4. 测量噪声校准法（同码双跑） | 1. n=38 统计定论：**mix 忠实度 +0.097（符号 11:4，图证据抗幻觉）**、召回与 hybrid 持平<br>2. graph 向量难 CR 0.354→0.600<br>3. 路由桥接召回 13/25、单跳误报 0/100<br>4. 增益门禁口径按业内映射校准 |
| `v1.4.0` | 20261005 | 1. 存储层两跳桥边专查全链路（Cypher 模板 / 存储协议 / Neo4j+InMemory / 适配器）<br>2. 三层保送：专查入池 → 真桥边保送入块 → guaranteed_bridge 钉回证据窗口 | 1. graph@V4 守门无回退（CR 0.782→0.820）<br>2. graph 单模墙 ≈0.3 定论（任意序 LIMIT 下金桥命中 ~15%）<br>3. 全量回归通过 |
| `v1.5.0` | 20261005 | 1. **P0 查询时嵌入评分选桥**：桥边专查候选窗扩至 200 + 问句向量×桥边关系行向量余弦排序保送 + 落选不回流（`graph_bridge_embed_rank` 默认开 / `graph_bridge_candidate_limit`）<br>2. **P1 mix 抗幻觉产品化**：检索预设注册表 + `GET /qa-config/defaults/presets` + ChatConfig「场景预设」一键应用（幻觉敏感→mix）<br>3. **P2 查询分解**：聚合问句拆子查询多路稠密召回 + 稠密族分摊权重 RRF（`query_decompose` 默认关，模板类型 7 入库）<br>4. **P2 第二语料向量难题集**：凡人修仙_多跳题集V1向量难（30 题）跨语料验证<br>5. **P3 多 Collection 问答**：`collection_names` 集合组并行召回 + 防撞前缀 RRF 融合 + 引用透传来源集合；ChatConfig 知识库绑定「附加集合」选择器（同维度过滤）+ 问答页证据面板来源集合徽标<br>6. **P3 多租户/时间感知**：增益论证成稿（docs/，结论暂不立项） | 1. 金桥块供给 24%→37%（同码 A/B）；端到端 CR 0.26~0.32 噪声带持平——墙定论改判「多级损耗复合」<br>2. graph@V4 守门通过（run 173 CR 0.784 🟢）<br>3. **mix 抗幻觉结论跨语料不稳健**（fanren n=30：mix F -0.174）→ 图证据价值语料依赖<br>4. 查询分解效应不可分辨（同码摆幅 ±0.06 >> 组间差），默认关<br>5. 多集合冒烟通过（双集合证据 + 来源透传）；全量回归 1965 passed + 前端构建通过 |
| `v1.5.1` | 20261013 | 1. **模型维度收敛**：cfg_model_catalog → sync_model_catalog（精简 15 个同步拿不到的字段：endpoints/protocol/模态能力位/计费列等，整包快照仍留 pricing_raw）；cfg_provider_profile → sync_provider_profile（厂商唯一数据源）；cfg_model_catalog_sync_log / cfg_catalog_alerts 两表及页面同步台账退役<br>2. **厂商级联过滤**：`GET /models/providers?mode=` 按类型过滤（无该类型目录模型的厂商不出现），CatalogProvider 增 api_base 自动带出；目录能力位收敛为 vision/audio_input/reasoning<br>3. **图数据库配置**：cfg_graph_store CRUD + 连通测试（/graph-stores，6 操作），模型配置页新增「图数据库」Tab | 1. 后端全量 2226 passed + 前端 43 passed<br>2. 契约 86 路径/136 操作对齐（coverage/基线更新）<br>3. 迁移 v3：旧表数据按列迁移后删除，schema 版本戳 v2→v3 |
| `v1.5.2` | 20261013 | 1. **迁移机制简化**：退役 db_schema_version 版本戳快路径，启动迁移全量幂等（IF NOT EXISTS / 条件回填 / 数据搬运自带守卫），无版本状态要维护<br>2. **表名归域**：rag_qa_config_defaults → cfg_qa_config（预设配置归 cfg_ 域）、rag_llm_cache → graph_llm_cache（图谱域 graph_ 前缀），实库数据保留迁移<br>3. **种子收敛**：sql/ 单份种子口径不变（schema.sql + init.sql 仅目录/配置类表），backup.sh 表名同步 | 1. init_db 实库跑通（cfg_qa_config / graph_llm_cache 就位、旧表清理、13694 行缓存数据保留）<br>2. 全量 2221 passed + schema/init 重导出零旧名引用 |
| `v1.5.3` | 20261013 | 1. **预设去知识库绑定（对标 社区开源知识库框架 agent_type_presets）**：cfg_qa_presets.knowledge_bases（具体库绑定）退役，改 kb_filter 能力约束（any_of/all_of/none_of × hybrid/graph）；预设只描述「什么样的库可搭配」，不钦定具体资源——空库冷启动成立、建库后自动适配<br>2. **问答主链 KB 归会话**：library_ids 仅由请求提供（模版不再兜底），后端按 kb_filter 权威校验（不满足 422）；集合列表接口补 id/enable_hybrid_search/graph_built（元数据+图谱产物同源）供前端过滤<br>3. 前端：模板抽屉②知识库节改能力开关；问答页 Composer 新增知识库多选（按 kb_filter 过滤），随请求发 library_ids | 1. 实库列收敛（DROP knowledge_bases → ADD kb_filter，存量系统预设按名回填）<br>2. qa 域 49 passed + workbench 7 passed + 契约基线刷新 |
| `v1.5.4` | 20261014 | 1. **表名归域二期，`cfg_` 类型前缀退役**：ai_config 域 8 张改 `ai_*`（credential→ai_credentials、llm/embedding/rerank_config→ai_*_configs、vector_database→ai_vector_databases、web_search_config→ai_web_search_configs、graph_store→ai_graph_stores、prompt_template→ai_prompt_templates），qa 域 2 张归 `qa_*`（cfg_qa_config→qa_configs、cfg_qa_presets→qa_presets），与 qa_chat_*/eval_*/graph_*/studio_* 领域前缀惯例对齐；唯一约束/索引/序列名同步替换<br>2. **存量库启动迁移**：init_db 在 create_all 前按「旧表存在且新表不存在」守卫执行 ALTER TABLE RENAME（PG 连带改名约束/索引/序列；新旧并存告警跳过待人工合并）；历史迁移 rag_qa_config_defaults 目标同步指向 qa_configs<br>3. 全仓引用面同步：模型 __tablename__、种子 schema.sql/init.sql、backup.sh、迁移/校验脚本、README/工程宪法/方案文档/契约草稿、前端生成注释 | 1. 后端全量 2307 passed（排查中确认工作区陈旧 __pycache__ 造成假失败，清缓存后全绿）<br>2. 全仓旧表名零残留（CHANGELOG 历史条目与已退役的 cfg_model_catalog 等历史名除外）<br>3. schema.sql/init.sql 与全新建库（create_all）出参一致 |
| `v1.6.0` | 20261014 | 1. **知识库资源绑定改造（方案 docs/知识库资源绑定改造方案.md 全量落地）**：向量/图存储演进为"连接实例"模型（engine_type/connection_config/capabilities/enabled，同引擎类型多实例）；新增 runtime_profiles / runtime_profile_versions / runtime_profile_bindings 三表（草稿→发布不可变→deprecated 状态机）；RuntimeProfileResolver / VectorStoreRuntimeResolver / GraphStoreRuntimeResolver 统一解析器；策略工厂与 Neo4j 策略去环境变量化（build_vector_db_config 模块退役）<br>2. **知识库成为资源路由边界**：knowledge_bases 增 ingest/graph_runtime_version_id、graph_namespace、runtime_fingerprint；knowledge_base_collections 增 vector_store_id；KnowledgeBaseRuntimeService 给定 KB ID 唯一解析运行时+资源+主 Collection（一致性校验）<br>3. **执行链路切知识库**：加工 store/graph_extract/graph_index 提交时按 KB 解析不可变资源快照（runtime_snapshot）入任务，Worker 仅按快照连接；问答新增 knowledge_base_ids 请求路径（每库独立检索单元+归因，与 libraries 并存）；图路由按作用域反查 KB 图存储实例；系统探针切数据库连接实例<br>4. **前端 KB 工作台**：逻辑知识库区（运行时绑定/嵌入/向量库/图谱状态卡片）、轻量新建弹窗（自动绑定工作区推荐运行时）、/pipeline/kb/:id 运行时与资源面板；契约 99 路径/151 操作对齐 + orval 重生成<br>5. **存量迁移**：scripts/migrate_resource_binding.py（幂等）——连接实例补列、工作区推荐运行时种子（已发布 v1）、主 Collection 回填 vector_store_id、KB 绑定加工运行时；schema.sql/init.sql 同步重导出 | 1. 后端全量 2313 passed（新增 runtime resolver/KB 运行时/资源快照/KB API/KB 问答 5 套测试 20 例）<br>2. 前端 vitest 73 passed + tsc 零错 + 契约 drift 基线更新<br>3. 实库验证：init_db 三表+新列就位、迁移幂等重跑收敛、探针 milvus/neo4j 全 up（按 DB 实例）、浏览器 DOM 检核（列表/工作台/轻量创建端到端真实建库成功） |
| `v1.5.5` | 20261014 | 1. **向量库敏感参数统一入凭据库**：类型目录 sensitive=true 字段（password/api_key/与密码成对的 username）不再明文落 `ai_vector_databases.parameters`——表单不出现敏感输入（提示先到凭据库建档再绑定，保持「先凭据后配置」操作顺序），保存/更新服务端拦截（422 `sensitive_parameter`），账号/密码成对入 basic 凭据、api_key 入 api_key 凭据<br>2. **运行时单一装配口径**：新增 `build_vector_config`（parameters 键值 + credential_id）替换 pipeline 两处重复转换；Milvus（store/collection 双侧，顺带修 username/user 键名不一致）与 pgvector 独立实例切 `resolve_runtime_credential` 凭据链（DashVector 断链修复——credential_id 此前未进 config）；`invalidate_key_caches` 补向量工厂与 Milvus 客户端缓存（凭据轮换即失效）<br>3. **连接测试服务端解析**：/vector/stores/connection-tests 增 credential_id（契约 + orval 重生成），服务端解密合并敏感参数（凭据优先，与运行时一致），请求体不再出现明文密钥<br>4. **存量迁移脚本**：scripts/migrate_vector_sensitive_params.py（幂等可重跑，默认 dry-run）——parameters 敏感值建档凭据→回填绑定→剔除明文；已绑定行仅回填空缺密文列不覆盖；仅默认值 username 不建凭据 | 1. 后端全量 2325 passed（向量相关 469）+ 前端 vitest 71 passed + TS 编译零错<br>2. 契约 140/140 对齐<br>3. 迁移脚本 dry-run 验证（无库环境不写库） |
| `v1.6.1` | 20261015 | 1. **线上修复：存在预存 qa_chat_sessions 时区不匹配 500**：`update_session`/`append_message` 把 aware `datetime.now(timezone.utc)` 绑到 naive timestamp 列，asyncpg 直接 `DataError: can't subtract offset-naive and offset-aware datetimes` → 会话重命名/置顶与问答主链追加消息 500（空库不触发；SQLite 测试库往返会抹 tzinfo 故未拦住）；改 `utc_now_naive()`（naive UTC）落库，`qa_chat_sessions`/`qa_chat_messages` 时间列补 Python 侧 default/onupdate——ORM 写入不再依赖 CURRENT_TIMESTAMP（PG 时区非 UTC 时落本地墙钟，违反 D8 naive-UTC 口径；出参层 `to_utc` 补时区不变） | 1. 真 PG+asyncpg 端到端：预存会话 PATCH/追加消息/新建会话全通过，库内 naive、出参 `+00:00`、新建时间真 UTC<br>2. qa 域 56 passed（新增 3 例「库内 naive」回归断言，aware 写入会红） |
| `v1.6.2` | 20261015 | 1. **停服 TypeError 修复**：`WorkerLoop.request_stop` 直接注册为 SIGINT/SIGTERM 处理器，但 signal 协议固定 `(signum, frame)` 双参调用 → 停服必抛 `TypeError: takes 1 to 2 positional arguments but 3 were given`（ingest/eval_runner 共用骨架均中招；排水/调度锁释放走 finally 未受影响）；签名补 `frame=None` 兼容协议并保留无参/单参调用<br>2. **PG 连接治理**：docker-compose `max_connections` 100→200（API/eval_runner/ingest 三进程池满载合计 ~145，评测运行专属池 30+20 为大头，默认 100 满载必触 "sorry, too many clients already"）；`idle_in_transaction_session_timeout=15min` 兜底（QA prepare 读事务卡死在外部调用时不再无限期持连接/锁启动迁移 DDL；graph/eval 已 AUTOCOMMIT 不受影响）<br>3. **连接归属可观测**：全引擎（全局 async/sync、评测专属池、图谱任务级 NullPool×4）connect_args 注入 `application_name`（`ragwb-{foundation,ingest,eval_runner}[-sync/-eval-run/-graph-*]`，按进程日志名推导，`PG_APPLICATION_NAME` 可覆盖）——此前 pg_stat_activity 归属全空只能靠端口猜 | 1. 容器重建后 `SHOW max_connections`=200 / `idle_in_transaction_session_timeout`=15min，后端 pool_pre_ping 自动重连，pg_stat_activity 出现 `ragwb-foundation(-sync)`<br>2. 新增 `test_worker_loop.py` 信号协议回归 2 例；services+eval claim 28 passed<br>3. ruff 前后诊断零新增（F401 等 46 条均为存量容忍项） |
| `v1.6.3` | 20261015 | 1. **KB 文档/分块计数切精确口径**：`studio_pipeline_artifacts` 补 `kb_id` 归属列（bigint 可空 + 索引，幂等迁移）——知识库列表/详情 `document_count`/`chunk_count` 不再全量近似（旧查询还引用了模型上不存在的 `deleted_flag`，异常被吞后计数恒 0）；文档数=本库 load/chunk/embed 产物去重 doc_id（graph_index 伪 doc 行排除），分块数=每文档最新完成切块产物 item_count 汇总（与文档到达态口径一致，重切块不重复累计）<br>2. **归属写入三链路**：任务参数显式携带 `knowledge_base_id` 时 runner 经 `current_kb_id` ContextVar 随产物登记/占位行写入（graph/graph_index 直登显式传参）；store 任务入库成功（done 事件）按入库文件 doc 系谱回填全系谱——load/chunk/embed 现网不携带 KB 上下文，入库才是文档进入知识库的时刻；load/chunk/embed 提交接口透传显式 `knowledge_base_id`（无则不阻断）<br>3. **存量归属回填**：启动时按历史 store 任务记录（jobs.params 含 knowledge_base_id+file_path，按时间升序回放）补 kb_id，与产物目录回填同咨询锁执行；资源绑定改造前的任务无 KB 上下文，对应产物保持无归属不计入 | 1. 后端全量 2294+40 passed（新增 KB 归属/精确计数测试 8 例：登记写入/幂等不清洗/占位行保留/系谱回填/存量任务回填/KB 作用域计数）<br>2. 契约零变更（params 本为任意字典，计数语义后端内聚） |
| `v1.6.4` | 20261015 | 1. **跨事件循环连接毒化修复（"attached to a different loop" 随机 500，历史 324 例）**：根因是同步上下文在工作线程里 `asyncio.run` + 全局 `AsyncSessionLocal`——asyncpg 连接绑定创建它的事件循环，临时循环建的连接回到全局池后主循环 checkout 即 `Future attached to a different loop` 500 + `Event loop is closed` 终止失败，自愈后随每次毒化随机复发。三处毒源：① `/system/services` 的 Milvus 探针 `_milvus_addr`（to_thread + 线程内 asyncio.run + 全局池，启动后前端首页必触，正是「启动即 500」入口）② `graph_route_resolver.resolve_graph_adapter_for_scope` 同步版（graph 路由线程路径）③ `pipeline_job_runners._snapshot_graph_adapter`（ingest 工作线程，顺带修 `GraphStoreRuntimeResolver` 只在嵌套函数内导入导致外层调用 NameError）<br>2. **修法**：新增 `foundation.infra.database.run_with_isolated_engine(fn)`——工作线程临时循环 + NullPool 用后即焚引擎，绝不碰全局池；Milvus 探针改主循环直查（asyncpg 会话本就异步，to_thread 纯属多余）；`graph_data_router._adapter` 转 async 直调既有异步解析器（原同步版在 async 路由直接调用会因嵌套循环 RuntimeError），7 个调用点补 await；同步解析器保留给 to_thread 上下文（清理路由）改走隔离引擎，共享反查链抽 `_lookup_scoped_target` 消重 | 1. 毒化机制受控复现（私有引擎复刻旧模式 → 与线上逐字相同的两条 traceback）+ 新路径隔离验证（跨线程查询后全局池连续 8 次 checkout 健康）<br>2. 线上验证：探针/eval/graph 四端点跨 8s 缓存 TTL 两轮全 200，日志 loop 错误计数冻结不再增长<br>3. graph 域 81 + services 28 = 109 passed；ruff 存量容忍项外零新增 |
| `v1.8.0` | 20261015 | 1. **知识库直配重构（Weknora 直配模式，方案 §1-§10 全量落地）**：创建知识库时直接绑定文件存储/嵌入/向量库/解析/图谱/媒体资源，废除 RuntimeProfile 底座与执行期环境变量 fallback；`runtime_profile` 三表已 DROP（KB 旧运行时列同步删除），QA/图谱/资源快照消费方全切直配解析器<br>2. **数据模型（20 新表 + 存量表扩展）**：直配配置 7 表（model_bindings/parser_bindings/processing/media/index/graph/presets）+ 索引修订（不可变快照+兼容性指纹+部分唯一 active）+ 文档域 4 表（documents/versions/storage_objects/index_states）+ 加工域 3 表（attempts 冻结快照+fencing uuid/stage_runs/artifacts）+ 领域任务 4 表（graph_builds/storage_migrations/background_tasks）；`ai_media_model_configs`（vision|asr）全链路 CRUD+前端「媒体模型」Tab<br>3. **StorageDriver SPI**：local（root 空→RAGWB_DATA_DIR/storage，拒越界/符号链接逃逸）+ minio（boto3），相对 object key `knowledge-bases/{kb}/documents/{ver}/{role}/{sha256}`；local-default 种子（原「本地磁盘」原地改名保 ID）<br>4. **创建/保存原子校验**：资源存在/enabled、嵌入正维数、DashVector 度量收窄（拒 L2 通 IP）、hybrid 需 native、父子引擎+索引双门控+尺寸规则、媒体 kind 匹配、图谱双必填、wiki 后端拒绝——字段级 422；结构性变更 409 requires_index_migration<br>5. **DAG 加工链（kb_dag）**：上传→文档幂等（同名替换建版本/hash 去重）→持久对象→冻结 Attempt→预建 StageRun→worker 按快照执行主链四段→queryable+激活修订→富化不阻塞（图谱经既有 graph 链、LLM 三件套 executor_pending）；六类任务调度层 StageRun 跟踪；fencing 双保险<br>6. **领域任务**：图谱构建批次（scope×write_mode/暂停不阻塞 RAG）+ 存储受控迁移（复制→校验→切主副本，14 天回滚窗口）<br>7. **前端**：设置侧栏（创建/编辑同一套，十分组，度量随实例收窄）+ 工作台五标签（概览四配置卡/文档/加工 Trace/图谱构建/索引迁移）+ 上传覆写抽屉（白名单覆写）；QA 检索切 KBDirectRetrievalResolver（active 修订+物理 Collection）<br>8. **稳定性**：迁移咨询锁 session→事务级（reload 残留锁阻塞全部实例启动修复）；存量子 KB 回填（修订 r1 激活+维度回填+无 Collection 不造数据） | 1. 后端全量 2440 passed（直配服务 19+API 6+懒建 5+接入 6+DAG 5+领域任务 6+解析器 3+schema 6 等新测试约 60 例；runtime 旧链测试删除、conftest 种子直配化）<br>2. 实库验证：init_db 幂等（20 新表/6 索引/2 约束/存量回填/DROP 三表逐项核对）；schema.sql 重导出 55→52 表<br>3. 契约 187/187 对齐（123 路径；coverage/J1/orval/drift 基线同步）；前端 tsc/eslint 0 错、vitest 全绿、build ✓<br>4. studio_* 五表已更名入知识域并实库 DROP（kb_job_queue/kb_pipeline_artifacts/kb_collection_metadata/kb_chunking_strategies/kb_document_loaders，RENAME 保行保 ID，0 残留）；LLM 富化三件套执行器已落地（summary/auto_tag/questions 写回 custom_metadata，失败仅标注）；D-2c 产物闭环：DAG 各段双写 document_processing_artifacts（stage_run 关联）、存量产物按归属回填文档域（无归属行审计不伪造）、KB 计数切文档域表、旧 POST /pipeline/jobs 与旧上传抽屉下线（上传统一走工作台直配链）<br>5. **工程收尾清理（20261016）**：`cfg_credential` 死表退出 schema（全库唯一零代码引用表，DROP 后 52→51 表）；一次性迁移/验证脚本 ×5 退役（migrate_credentials_unify / migrate_resource_binding / migrate_row_ciphers_to_credentials / migrate_vector_sensitive_params / verify_migration）；运行时历史数据全清（33 张运行时表 TRUNCATE 重置序列 + graph_schema_type 集合级词表运行行 + Milvus 6 集合 + Neo4j 49,202 节点 + 磁盘流水线缓存/存储源文件/残留 db 目录 5.7G→81M，目录/配置种子表与 sparse_encoders 模型缓存保留）；backup.sh 种子口径由黑名单改白名单（此前漏登记曾把 kb_job_queue/知识库实例/聊天记录等运行时快照固化进 init.sql）+ setval 空值保护（sync_provider_profile 无 id 列致历史 init.sql 重放即报错，修复后临时库 schema+init 全量重建通过：51 表/17 种子表 334 行） |
| `v1.7.1` | 20261015 | 1. **新建向量库三步向导合并为单页全参数表单**：基础信息 + 连接参数 + 索引参数 + 凭据绑定 + 连接测试一页填完；连接/索引两组均按类型目录 schema 驱动渲染（enum→下拉、boolean→开关、number→数字框带 min/max、immutable→编辑态锁定），替换原第 3 步写死的 collection_prefix/index_type/dim_align 通用三件套（后端零消费的死配置）；表单去除底层实现类冗长提示（参数落库/凭据加密说明），保留功能性引导（敏感字段→凭据库、引擎适配状态、内置库说明）<br>1b. **表单中文化与紧凑化**：目录 `_field` 统一注入中文 label（`_ZH_LABELS` 名录，42 个字段名跨类型共享翻译，技术专名保留英文混排），前端表单行不再直出 dimension/metric_type 等英文字段名；布局紧凑化——连接/索引参数三列网格、帮助文案单行省略（悬停看全文）、布尔开关与标签同行、基础信息两列并排、区块间距收紧、敏感参数提示降为一行小字（不再是图标 + 边框卡片）、引擎适配/内置库提示框压缩尺寸；进一步「所有新建/编辑抽屉去小字提示」（向量库/文件存储/图数据库/解析引擎/网络搜索五抽屉 + 共享凭据选择组件）：字段说明一律不再占行（悬停字段行 title 查看），实例名/类型说明、凭据候选规则、连接测试说明等常驻小字移除，凭据选择仅保留「无候选凭据」时的建档引导；向量库表单细化：URL 类字段（接入点/服务地址，默认值 http(s):// 开头）整行铺宽、索引参数 dense 高密度排布（.field 下边距 14→0、行距 6px）、索引参数区改造为 WeKnora 式「高级设置」折叠区（子 Agent 调研 WeKnora main 分支确认口径：高级=整个 index_fields 组、默认折叠、收起即不提交走引擎默认）——默认收起、轻量文字开关（chevron+高级设置）、编辑行已有索引参数自动展开防静默丢弃、收起保存不含索引键<br>2. **目录 schema 三层一体化（4 子 Agent 分头调研 9 类型官方口径 × 探针 × 引擎后修正）**：全类型 index_fields 补 dimension（enum 数值化 + 3072 档，修 number×字符串枚举矛盾）；qdrant/weaviate 补 distance，tencent 补 metric_type（shards 上限 100），doris 补 metric_type（仅 l2_distance/inner_product），es 补 similarity/hnsw_m/hnsw_ef_construction + 连接 insecure_skip_verify，opensearch 补 space_type、knn_engine 补 nmslib、hnsw_ef_search 去 immutable、ef_construction 默认 512（官方口径）；milvus 补 index_type（AUTOINDEX/HNSW/IVF_FLAT/FLAT——引擎 config fallback 分支自此可达）、dashvector metric 补 euclidean（对齐引擎 ALLOWED_METRICS）；**DashVector 动态 Schema 补全**：类型描述注明动态 Schema 设计（建集合声明 fields_schema、写入未声明字段自动扩展），dtype（float/int）与 quantize_type（FLOAT16/INT8）进索引默认值——引擎建集合回退链补第三级（请求 > parameters > **向量库注册参数** > schema 默认），注册表单「新建集合默认值」自此真正进入消费链<br>3. **程序实现对齐**：Milvus 引擎双路径 honor secure/use_tls 拼接 https URI（修「测试通过、运行失败」——探针读 secure 而引擎硬编码 http）；Weaviate 探针 Bearer 头真正发出（原组装后未传）；腾讯探针改官方 `Bearer token=user:key`（弃 HTTP Basic）<br>4. **防御性校验落地**：保存/更新/复活时按目录 schema 归一 parameters（字符串数值/布尔 → number/boolean）并校验 enum/min/max/类型可解析（422 `parameter_schema`），required 仍由表单层把关 | 1. 后端：目录/API 36 + 引擎 161 + server/ai_config 551 全 passed（新增三层对齐断言与归一/越界/枚举外 422 测试）<br>2. 前端 vitest 87 passed + lint 零新增（新增 VectorDrawer 单测 4 例：单页无向导/schema 控件/敏感字段不回传/保存归一） |
| `v1.7.0` | 20261015 | 1. **新增「数据与扩展」目录**：侧边导航新分组（数据存储 / 扩展引擎），原「模型配置」页的向量库/网络搜索/图数据库 Tab 迁出，模型配置收缩为三类模型 Tab（大模型/嵌入/重排序），旧路由（/models/configs/{vector,graph,web-search}）兼容重定向<br>2. **文件存储管理（新增表 `ai_file_storages`）**：管理文档/图片使用的存储实例，同一类型可配多实例（类型内实例名部分唯一索引）；类型目录 local（内置本地磁盘，启动保障不可删）/minio/s3/oss/cos/kodo 带连接字段 schema，敏感参数（AccessKey/SecretKey/API Key）剥离入凭据库托管；探针本地盘可写校验、boto3 真连接/HTTP 降级<br>3. **解析引擎管理（新增表 `ai_parsing_engines`）**：本地 loader 注册表（16 种解析方式）作为内置引擎逐 loader 建行（supported_formats 区分文档格式/解析方式，启动幂等灌入，可启停不可删改）；远程引擎类型 mineru/paddleocr_vl/opendataloader/cloud_http 按目录注册（base_url 必填、凭据托管、类型默认支持格式回填），执行接线为后续施工项<br>4. **图数据库多引擎**：`GET /graph-stores/types` 类型目录（neo4j/memgraph runtime_ready——memgraph Bolt 兼容复用 Neo4j 适配器注册进 GraphStorageFactory；falkordb/nebula 支持注册与连通测试）；graph-stores 请求/响应补 engine_type，连通测试按引擎分发（Bolt 真连接 / TCP 探测注明适配状态）<br>5. **API 扩容**：/file-storages（8 操作）+/parsing-engines（10 操作）+/graph-stores/types，契约 112 路径/170 操作对齐 + orval 重生成 + J1 清单重渲；前端新增 data-extension 特性（两页面五 Tab 五抽屉，解析引擎 Tab 按类型打包卡片展示——一行 3 个卡片（名称/描述/状态聚合），点击卡片进入该类型实例详情，注册抽屉支持预选类型；vitest 83 passed + Playwright 新增文件存储 E2E 共 8 passed） | 1. 后端全量 2354 passed（新增 file/parsing/graph-types 路由测试 20 例；顺修存量未提交波次遗留：graph_data 测试 monkeypatch 未随 _adapter async 化更新 12 例、CredentialsPage searchPlaceholder 属性转发缺失、llm-config E2E 未随 CatalogPicker 弹层化更新）<br>2. 契约链路全绿（coverage 数量断言更新、api:check 基线/J1/TS 全过）<br>3. 实库验证：init_db 幂等建两新表 + 内置种子（本地磁盘 ×1、内置解析方式 ×16），schema.sql/init.sql 重导出 |

---

## 2. 迭代计划

> 20261005（v1.5.0）本轮迭代收官：P0~P3 全部处置完毕，含两项定论改写（图证据价值语料依赖、graph 单模墙多级损耗复合）。后续新需求重新立项。

| 优先级 | 目标 | 周期 | 状态 | 交付 |
|---|---|---|---|---|
| P0 | 查询时嵌入评分选桥 | 1 周 | ✅ 完成（v1.5.0） | 桥边专查候选窗 200 + 关系行向量×问句余弦排序保送，替代任意序 LIMIT；金桥块供给 9/38→14/38（24%→37%）；端到端 CR 噪声带内持平——排序层瓶颈击穿，墙残余定位为「链接缺口 19/38 + 富化/精排窗损耗」（见 §4） |
| P1 | mix 抗幻觉产品化 | 3 天 | ✅ 完成（v1.5.0） | 检索预设注册表 + `/qa-config/defaults/presets` + 前端场景预设一键应用；幻觉敏感 preset 默认 mix（n=38 依据写入描述）；跨语料复验后描述已限定「新闻/事实类语料」 |
| P2 | 全局聚合题 query 分解 | 2 周 | ✅ 完成·定论不可分辨（v1.5.0） | 聚合问句拆 2~4 条子查询多路稠密召回 + 稠密族分摊权重 RRF + 类型 7 模板；全局题集 n=29 同码摆幅 ±0.06 >> 组间差（开 0.638/0.698/0.704 vs 关 0.681 vs 基线 0.716），未收口 CR 缺口亦无负向；默认关闭，启用需 n≥100 复验 |
| P2 | 第二语料向量难题集 | 1 周 | ✅ 完成·结论改写（v1.5.0） | 凡人修仙_多跳题集V1向量难（30 题，333 链→135 对抗验证通过→30 终选）；**mix 抗幻觉结论跨语料不稳健**：fanren mix F 0.591 vs hybrid 0.765（-0.174，逐题 6:11），CR 持平——图证据价值为语料依赖（见附录 A） |
| P3 | 同租户多 Collection 问答 | 待排期 | ✅ 完成（v1.5.0） | 路径 A 落地：`collection_names` 集合组并行召回 + `{collection}::{id}` 防撞前缀 + 等权 RRF 融合 + 引用逐块透传 `collection_name`；图路径收缩主集合、副集合 fail-open；前端：ChatConfig「附加集合」选择器（同维度过滤 + 图索引集合排除）→ 问答页透传 + 证据面板来源集合徽标；真实双集合线上验证通过 |
| P3 | 多租户 / 时间感知检索 | 待立项 | ✅ 增益论证完成（v1.5.0） | `docs/tenant-time-aware-retrieval-feasibility.md`：两项收益在当前语料/题集均不可度量（期权价值非当期收益）；成本主项为图谱契约变更+全量重建（缓存可复用近零 token）；给出立项触发条件，建议暂不立项 |

---

## 3. 检索模式

### 3.1 模式说明

| 模式 | 路径集合 | 中文名 | 使用场景 |
|---|---|---|---|
| `vector` | {dense} | 向量检索 | 语义改写题（问句与原文措辞差异大）；无稀疏索引的集合；检索链路对照调试 |
| `hybrid`（默认） | {dense, sparse} | 混合检索 | **通用默认**：新闻/文档事实问答主力，语义+关键词双命中；含专有名词/数字/型号的精确匹配题 |
| `local` | {graph_local} | 图局部检索 | 实体邻域题（「X 的关系/隶属/属性」）；多跳关系链题的 ablation 对照 |
| `global` | {graph_global} | 图全局检索 | 宏观/主题概括题（「知识库中 X 主要涉及什么」）；跨文档聚合视角 |
| `graph` | {graph_local, graph_global} | 图谱检索 | 纯图证据需求（不掺向量的对照评测）；关系密集领域（知识图谱本体明确时） |
| `mix` | 全四路径 | 综合检索 | **幻觉敏感/对抗性/桥接类问题推荐默认**（新闻/事实类语料 F +0.097 定论）；最大召回面需求；小说/叙事类语料增益不成立（fanren F -0.174，改用 hybrid） |

共用治理：可用性=产物登记（graph_local←图谱 / graph_global←图索引）；缺失自动收缩 fail-open 回 hybrid；模式=召回面、融合=加权 RRF，两层分离。

### 3.2 模式基线（v2 工作点，20261003 冻结；v1.5.0 追加迭代验收行；P95 为评测并发口径）

| 模式@题集 | 任务批次 | F | AR | CP | CR | 引用 | P95 |
|---|---|---|---|---|---|---|---|
| hybrid@Golden V4 | run 144 | 🟢 0.932 | 🟢 0.801 | 🟢 0.970 | 🟢 0.916 | 🟢 1.00 | 21.9s |
| local@Golden V4 | run 135 | 🟠 0.838 | 🟠 0.521 | 🟢 0.765 | 🟠 0.595 | 🟢 0.80 | 18.0s |
| global@Golden V4 | run 136 | 🟢 0.863 | 🟠 0.668 | 🟢 0.880 | 🟠 0.729 | 🟢 0.93 | 16.1s |
| graph@Golden V4 | run 134 | 🟢 0.922 | 🟠 0.676 | 🟢 0.900 | 🟠 0.782 | 🟢 0.94 | 22.1s |
| graph@Golden V4（桥边专查版） | run 169 | 🟢 0.908 | 🟠 0.711 | 🟢 0.923 | 🟢 0.820 | 🟢 0.95 | 20.3s |
| mix@Golden V4 | run 140 | 🟢 0.914 | 🟢 0.775 | 🟢 0.935 | 🟢 0.928 | 🟢 1.00 | 21.7s |
| hybrid@多跳一期 | run 145 | 🟢 0.931 | 🟢 0.734 | 🟢 0.988 | 🟢 0.963 | 🟢 1.00 | 17.0s |
| graph@多跳一期 | run 141 | 🟢 0.942 | 🟠 0.675 | 🟢 0.974 | 🟢 0.897 | 🟢 0.93 | 14.2s |
| hybrid@全局题集 | run 146 | 🟢 0.844 | 🟢 0.795 | 🟢 0.914 | 🟠 0.716 | 🟢 1.00 | 25.7s |
| global@全局题集 | run 142 | 🟠 0.793 | 🟠 0.727 | 🟢 0.759 | 🟠 0.571 | 🟢 0.93 | 20.3s |
| mix@全局题集 | run 143 | 🟠 0.831 | 🟢 0.757 | 🟢 0.862 | 🟠 0.606 | 🟢 1.00 | 28.6s |
| hybrid@向量难 n=38 | run 160 | 🟠 0.703 | 🟠 0.566 | 🟢 0.763 | 🟠 0.743 | 🟢 0.82 | 56.5s |
| mix@向量难 n=38 | run 161 | 🟠 0.800 | 🟠 0.583 | 🟢 0.711 | 🟠 0.724 | 🟢 0.84 | 33.0s |
| graph@向量难 n=38 | run 162 | 🟠 0.575 | 🟠 0.298 | 🟠 0.474 | 🟠 0.290 | 🟠 0.53 | 32.6s |
| graph@向量难 n=38（桥边专查版） | run 165 | 🟠 0.577 | 🟠 0.300 | 🟠 0.434 | 🟠 0.316 | 🟠 0.50 | 28.2s |
| graph@向量难 n=38（嵌入评分选桥） | run 171 | 🟠 0.602 | 🟠 0.317 | 🟢 0.461 | 🟠 0.263 | 🟠 0.55 | 20.3s |
| graph@向量难 n=38（评分关·同码对照） | run 172 | 🟠 0.633 | 🟠 0.345 | 🟠 0.382 | 🟠 0.316 | 🟠 0.55 | 20.3s |
| graph@向量难 n=38（评分+富化窗16） | run 176 | 🟠 0.561 | 🟠 0.307 | 🟠 0.421 | 🟠 0.289 | 🟠 0.50 | 26.1s |
| graph@Golden V4（嵌入评分选桥守门） | run 173 | 🟢 0.885 | 🟠 0.692 | 🟢 0.904 | 🟢 0.784 | 🟢 0.93 | 21.4s |
| hybrid@全局题集（分解开·等权） | run 174 | 🟠 0.818 | 🟢 0.776 | 🟠 0.862 | 🟠 0.638 | 🟢 1.00 | 30.1s |
| hybrid@全局题集（分解关·同码对照） | run 175 | 🟠 0.823 | 🟢 0.811 | 🟠 0.879 | 🟠 0.681 | 🟢 1.00 | 29.0s |
| hybrid@全局题集（分解开·同码复刻） | run 179 | 🟠 0.841 | 🟢 0.784 | 🟠 0.897 | 🟠 0.698 | 🟢 1.00 | 35.8s |
| hybrid@全局题集（分解开·族分摊权重） | run 180 | 🟢 0.848 | 🟢 0.780 | 🟠 0.862 | 🟠 0.704 | 🟢 1.00 | 38.0s |
| hybrid@凡人向量难 n=30 | run 177 | 🟢 0.765 | 🟠 0.582 | 🟠 0.600 | 🟠 0.592 | 🟢 0.83 | 59.7s |
| mix@凡人向量难 n=30 | run 178 | 🟠 0.591 | 🟠 0.517 | 🟠 0.550 | 🟠 0.592 | 🟢 0.77 | 48.3s |

注：① 向量难题集为**对抗性构造**（稠密 top-15 金块排除），hybrid 低分属预期设计而非缺陷；② graph@向量难多行为桥边专查→嵌入评分选桥的迭代对照；③ 任务批次 = 评测 run id，可在评测页审计；④ RAGAS 逐题判分存在 0↔1 翻转级噪声（同码双跑实证 ±0.06/29 题），行间差异小于该摆幅时不作结论。

**定论摘要**：
1. Golden V4 单跳：hybrid/mix 全绿；mix 门禁达标（同题配对噪声内、CR 反超）
2. 多跳：graph F +1.1pp vs hybrid，属业内图增益量级（文献 1~3pp）
3. 向量难 n=38（新闻语料）：**mix 忠实度 +0.097（符号 11:4）= 图证据抗幻觉定论**，召回持平、零退步；**跨语料不稳健**（凡人修仙 n=30：mix F 0.591 vs hybrid 0.765，逐题 6:11）——图证据价值为语料依赖（新闻/事实类 +，小说/叙事类 −），幻觉敏感 preset 适用范围据此限定
4. graph 单模墙 ≈0.3（向量难题）：嵌入评分选桥击穿「排序层」瓶颈（金桥块供给 24%→37%），端到端持平——墙为多级损耗复合（链接缺口 19/38 + 富化/精排窗损耗 14 供给→5 入上下文），定位为 mix 证据供体 + ablation 资产
5. 查询分解（全局聚合）：同码摆幅 ±0.06（174 vs 179 同配置 CR 0.638/0.698）>> 组间差，效应不可分辨；族分摊权重版（run 180 CR 0.704）与基线 0.716 噪声带内持平，未收口亦无负向，默认关闭

---

## 4. 风险与措施

| 风险 | 影响 | 措施 |
|---|---|---|
| 基线题集漂移 | 高 | 题集与指标对照冻结于本文档；改检索必须同尺回归 + trace 核查 graph ok 率（防 fail-open 伪装） |
| 测量噪声误判 | 高 | 图模式质量结论需 n≥100 或同码双跑校准（同码漂移实测 ±0.04/25 题；v1.5.0 又证 ±0.06/29 题、RAGAS 逐题 F 0↔1 翻转常见——小于摆幅的组间差不作结论） |
| mega-hub 图路截断 | 中 | 直达边保送 + 桥边专查保送 + 嵌入评分选桥已上线（金桥块供给 24%→37%）；残余缺口定位为链接覆盖（19/38 金桥不进专查候选）与富化/精排窗损耗——排序层已非瓶颈 |
| mode_routing 误开启 | 中 | 保持默认关闭——宏观→global 规则按现测有害（0.571 vs 0.716）；启用条件=图单模目标题型超 hybrid |
| 网络环境（代理退出 + IPv6 路由坏） | 中 | eval worker 固定 `scripts/run_eval_worker.py` 启动（IPv4 兜底 + 沙箱子进程补丁注入） |
| RAGAS 评分缺指标 | 中 | 完整指标预算 300s + 缺失指标独立沙箱定向重试（已上线） |
| 抽取成本高 | 中 | 章节窗口 + rag_llm_cache 全量缓存复用 + 增量同步 |
| 共指漏判 | 中 | 别名属性 + 包含回退（带长度比闸门）+ 纠偏编辑 MVP；向量难 n=38 漏斗实测 19/38 金桥因问句链接缺口不进专查候选——graph 单模墙残余主因，升级为图路增益的下一杠杆 |

---

## 附录 A. 核心决策备忘

| 决策 | 结论 | 依据 |
|---|---|---|
| 混合检索定义 | 双路全库（稠密∥稀疏）+ 客户端加权 RRF；禁止「稠密池内 BM25」冒充混合 | IR 标准义，与 enable_hybrid_search 语义对齐 |
| 模式词汇锚定 | local/global 出自 GraphRAG 论文、hybrid 取 IR 标准义；不采纳 社区开源 RAG 框架 的 hybrid 图内两级语义；模式=路径命名集合 | 术语不漂移原则 |
| 去社区化（20261001） | 社区体系全链退役，global 换装轻图内核 | 社区摘要空置率高（2286/2595 无摘要）、逐社区 LLM 成本重；六框架源码调研（社区开源 RAG 框架/社区开源知识库框架/HippoRAG/RAGFlow/Graphiti/nano）均无社区或可选；LazyGraphRAG 以 ~0.1% 索引成本达可比质量 |
| 检索模式体系（20261002） | 不砍模式（评测 ablation 资产）；对外默认 hybrid；graph 为图检索主推形态；编排内联已拆 graph_orchestrator | 与 社区开源 RAG 框架 API 同构（naive/local/global/hybrid/mix） |
| 专用题集建设（20261002） | 命题材料用源块原文（非关系 quote）；规模质优先；评测前必须重启 worker | 图谱 sources 未存 quote 的契约现状 + fail-open 伪装教训 |
| 图证据双表征 | 保留双表征（图块与同源向量块不去重） | G2 实测 token 成本 ≈1.1k/题无膨胀 |
| ragas llm_factory | 暂不迁移（legacy 指标与 v2 collections 类型不互传）；继续 LangchainLLMWrapper | 0.3.x 现状；重评估触发条件见 git 历史 |
| PMI chunk 共现 | 不采纳 | 社区开源知识库框架 机制，与增量同步冲突（预建统计随文档增删过期） |
| 图证据价值（20261005 修订） | 抗幻觉而非召回提升，**且为语料依赖**：新闻/事实类语料 +0.097，小说/叙事类语料 -0.174 | n=38 新闻向量难 mix F +0.097（符号 11:4）；凡人修仙 n=30 mix F 0.591 vs hybrid 0.765（逐题 6:11、CR 持平）——「mix 抗幻觉」不作跨语料通用结论，幻觉敏感 preset 适用范围限定新闻/事实类 |
| `v1.5.6` | 20261014 | 1. **凭据连通性测试按厂商分类探测**：新增 `credential_connection_probe` 服务——向量库厂商（DashVector/Milvus/Qdrant/Weaviate/ES/OpenSearch/Doris/腾讯向量库/PostgreSQL 系）复用真连接探针（SDK/协议级，接入点实例专属 → 凭据须填 Endpoint，PG 系回落 DATABASE_URL）；模型厂商 OpenAI 兼容 `GET {base}/models` 轻量探测（凭据 Endpoint 优先覆盖厂商默认端点）；百度千帆 AK·SK 走 OAuth access_token 免费探测。不可测/缺端点/网络失败一律 `ok=false` + 人类可读原因（200 返回，退役 503/422 错误体）<br>2. **厂商选项透出可测试性**：ProviderOption 增 `credential_test_supported / credential_test_requires_endpoint / credential_test_note`（契约 + orval + J1 清单 + 基线同步刷新），前端据此屏蔽不可测厂商（联网搜索验证耗搜索配额 / 本地推理无固定端点 / 未入册自定义标识）的测试按钮，悬浮展示原因<br>3. 修复「厂商 dashvector 无可探测的默认端点」：DashVector 类实例专属接入点厂商填写 Endpoint 后即可真连测试 | 1. 后端全量 2343 passed（新增探测服务单测 + 路由用例）+ 前端 vitest 73 passed + TS 零错<br>2. 契约 140/140 对齐、API 基线一致 |
| 增益门禁口径（20261004） | 弃 +35%/+25% 相对目标，改业内映射（mix 配对不低于 hybrid / 图模式 F≥0.85 / 多跳 ±2pp 视为业内量级） | 题集构造使 hybrid 锚点近天花板（CR 0.96/0.72），相对增益结构性不可达 |
| 查询分解（20261005） | 能力上线、默认关闭；全局题集效应不可分辨，不作收口结论 | run 174/179 同码同配置 CR 0.638/0.698（摆幅 ±0.06）vs 关 0.681 vs 基线 0.716；族分摊权重版 0.704 噪声带内持平；启用条件 = n≥100 复验出显著增益 |
| 桥边排序语义（20261005） | 专查候选按「桥边关系行向量 × 问句嵌入」余弦排序保送，落选不回流换席；稠密族多查询时 dense_weight 按路径权重族内分摊 | 金桥块供给 24%→37%（同码 A/B）；等权多查询稀释主问句排序（分解首验 CR -0.043 归因）反例实证 |
| 多集合问答边界（20261005） | 路径 A：集合组并行召回 + 防撞前缀 RRF + 来源透传；图路径只挂主集合 | 图作用域按集合登记产物，副集合无图谱产物时展开无意义；各集合主键独立自增，裸 id 跨集合必撞 |
| 后端领域化（20261009） | foundation 改按「能力层 + 领域层」两层组织：`engine/`（可插拔能力，含 `providers/` 厂商目录）+ `domains/{ai_config,pipeline,graph,eval,qa}`（有业务语义的 model/schema/service，5 域非 6 域）；四包依赖收紧为星形 `server/ingest/benchmark → foundation`，服务间横跨耦合归零并由架构测试禁止 | 跨包引用仅 5 处/6596 行且全是领域服务非 HTTP 适配器；社区开源 RAG 框架 `kg/factory.py`「目录跟能力走」范式（能力目录随能力、不随配置域）；见 `docs/后端领域化重构建议.md` |
| 启动迁移版本戳（20261010） | `init_db` 增加快路径：库内 `db_schema_version` 与代码 `_SCHEMA_VERSION` 一致（绝大多数重启）时零锁零迁移直接返回；迁移全部干净完成才落戳，任一降级段告警不落、下次启动重试自愈；锁忙重试前 2 次降为 INFO、持续拿不到才 WARN。改迁移逻辑必须同步 `_SCHEMA_VERSION` +1 | API/ingest/benchmark 三进程并发启动时迁移锁竞争（`pg_advisory_lock` 第 N/6 次忙）为高频启动噪声；稳态重启不再触碰咨询锁，竞争从源头消除；运维逃生口 `DELETE FROM db_schema_version` 强制重迁移 |
