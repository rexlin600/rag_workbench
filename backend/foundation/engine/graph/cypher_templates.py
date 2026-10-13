"""参数化 Cypher 模板：禁止拼接 LLM 输出。

关系建模（MS GraphRAG 风格，动态语义边类型）：
- 每条关系以「抽取出的关系名净化后」作为 Neo4j 关系类型（如 :任职 / :WORKS_AT），
  经 apoc.merge.relationship 的 relType 参数写入——类型是参数不是拼接，无注入面；
- 业务原名保留在边的 type 属性，检索过滤/展示/去重均按属性口径，与边类型解耦；
- 实体/关系的业务字段全部为节点/边的一等属性（不再打包 props_json）。
"""

UPSERT_ENTITY = """
MERGE (e:Entity {graph_id: $graph_id, id: $id})
SET e.name = $name,
    e.type = $type,
    e.aliases = apoc.coll.toSet(coalesce(e.aliases, []) + $aliases),
    e += $props,
    e += $native
WITH e
UNWIND $sources AS s
MERGE (c:Chunk {graph_id: $graph_id, doc_id: s.doc_id, chunk_id: s.chunk_id})
SET c.quote = coalesce(s.quote, c.quote)
MERGE (e)-[:SOURCED_FROM]->(c)
"""

# 动态语义边类型：relType 由 sanitize_relation_edge_type 净化后作参数传入；
# 同 (graph_id, id) 的旧边先删后建（类型不可变，只能重建；sources 合并在应用层已完成）
UPSERT_RELATION_DYNAMIC = """
MATCH (a:Entity {graph_id: $graph_id, id: $from_id})
MATCH (b:Entity {graph_id: $graph_id, id: $to_id})
OPTIONAL MATCH (a)-[old]->(b) WHERE old.graph_id = $graph_id AND old.id = $id
DELETE old
WITH a, b
CALL apoc.merge.relationship(a, $rel_type, $props, {}, b) YIELD rel
SET rel.id = $id,
    rel.graph_id = $graph_id,
    rel.type = $type,
    rel.confidence = $confidence,
    rel.sources_json = $sources_json
RETURN rel.id AS id
"""

# ── 批量入图（批量入图优化）：UNWIND 单次提交，消除逐条网络往返 ──

UPSERT_ENTITY_BATCH = """
UNWIND $rows AS row
MERGE (e:Entity {graph_id: $graph_id, id: row.id})
SET e.name = row.name,
    e.type = row.type,
    e.aliases = apoc.coll.toSet(coalesce(e.aliases, []) + row.aliases),
    e += row.props,
    e += row.native
WITH e, row
UNWIND row.sources AS s
MERGE (c:Chunk {graph_id: $graph_id, doc_id: s.doc_id, chunk_id: s.chunk_id})
SET c.quote = coalesce(s.quote, c.quote)
MERGE (e)-[:SOURCED_FROM]->(c)
"""

# 关系的溯源合并已在应用层完成（预取旧 sources_json + _merge_sources），
# 批量内直接删旧建新
UPSERT_RELATION_BATCH = """
UNWIND $rows AS row
MATCH (a:Entity {graph_id: $graph_id, id: row.from_id})
MATCH (b:Entity {graph_id: $graph_id, id: row.to_id})
OPTIONAL MATCH (a)-[old]->(b) WHERE old.graph_id = $graph_id AND old.id = row.id
DELETE old
WITH a, b, row
CALL apoc.merge.relationship(a, row.rel_type, row.props, {}, b) YIELD rel
SET rel.id = row.id,
    rel.graph_id = $graph_id,
    rel.type = row.type,
    rel.confidence = row.confidence,
    rel.sources_json = row.sources_json
"""

REL_SOURCES_BY_IDS = """
MATCH (a:Entity {graph_id: $graph_id})-[r]->(b:Entity {graph_id: $graph_id})
WHERE r.id IN $ids
RETURN r.id AS id, r.sources_json AS sj
"""

LINK_BY_NAME = """
MATCH (e:Entity {graph_id: $graph_id})
WHERE toLower(e.name) IN $names
   OR ANY(a IN coalesce(e.aliases, []) WHERE toLower(a) IN $names)
   // 别名包含匹配（兜底）：问句常用简称/敬称——如问「天哭」而别名为
   // 「天哭先生」，精确匹配命不中；别名 ⊇ 候选即命中（name 精确仍是主路径）
   OR ANY(a IN coalesce(e.aliases, []) WHERE ANY(n IN $names WHERE toLower(a) CONTAINS n))
RETURN e.id AS id, e.name AS name, e.type AS type,
       coalesce(e.aliases, []) AS aliases, properties(e) AS props
"""

# 图谱浏览页模糊搜索：name / aliases 包含关键字（大小写不敏感）；
# 短名优先、名称命中优先于别名命中，limit 截断
SEARCH_NODES = """
MATCH (e:Entity {graph_id: $graph_id})
WHERE toLower(e.name) CONTAINS $keyword
   OR ANY(a IN coalesce(e.aliases, []) WHERE toLower(a) CONTAINS $keyword)
RETURN e.id AS id, e.name AS name, e.type AS type,
       coalesce(e.aliases, []) AS aliases, properties(e) AS props,
       size(e.name) AS name_len,
       (toLower(e.name) CONTAINS $keyword) AS name_hit
ORDER BY name_hit DESC, name_len ASC
LIMIT $limit
"""

# 一跳/两跳展开按 graph_id 属性过滤（SOURCED_FROM 边无该属性，自然排除）；
# 边类型过滤仍按业务原名（type 属性）口径，与 Neo4j 边类型解耦
EXPAND_1HOP = """
MATCH (start:Entity {graph_id: $graph_id})
WHERE start.id IN $entity_ids
MATCH p = (start)-[r]-(other:Entity {graph_id: $graph_id})
WHERE r.graph_id = $graph_id
  AND (size($edge_types) = 0 OR r.type IN $edge_types)
RETURN p
LIMIT $limit
"""

EXPAND_2HOP = """
MATCH (start:Entity {graph_id: $graph_id})
WHERE start.id IN $entity_ids
MATCH p = (start)-[rels*1..2]-(other:Entity {graph_id: $graph_id})
WHERE ALL(r IN rels WHERE r.graph_id = $graph_id
  AND (size($edge_types) = 0 OR r.type IN $edge_types))
RETURN p
LIMIT $limit
"""

ENTITY_SOURCES = """
MATCH (e:Entity {graph_id: $graph_id, id: $id})-[:SOURCED_FROM]->(c:Chunk)
RETURN c.doc_id AS doc_id, c.chunk_id AS chunk_id, c.quote AS quote
"""

DELETE_ENTITY_SOURCES_FOR_DOC = """
MATCH (e:Entity {graph_id: $graph_id})-[s:SOURCED_FROM]->(c:Chunk {graph_id: $graph_id, doc_id: $doc_id})
DELETE s
WITH DISTINCT e
OPTIONAL MATCH (e)-[:SOURCED_FROM]->(:Chunk)
WITH e, count(*) AS remain
WHERE remain = 0 AND NOT EXISTS {
    (e)-[r]-() WHERE r.graph_id = $graph_id
}
DETACH DELETE e
"""

DELETE_CHUNK_NODES = """
MATCH (c:Chunk {graph_id: $graph_id, doc_id: $doc_id})
DETACH DELETE c
"""

# 问题实体对直达边专查：链接实体两两之间的全部边。
# hub 实体（如主角 7512 度）的无界 BFS 会被任意序截断，问句最想要的
# 「实体对直接关系」反而进不了子图——直达边专查 + 保送是关系型问题的
# 确定性答案来源（对齐 MS local search「只取链接实体直接相关关系」口径）
PAIR_EDGES = """
MATCH (a:Entity {graph_id: $graph_id})-[r]->(b:Entity {graph_id: $graph_id})
WHERE r.graph_id = $graph_id AND a.id IN $ids AND b.id IN $ids
RETURN r.id AS id, a.id AS from_id, b.id AS to_id, properties(r) AS data
"""

# 锚点两跳桥接边专查：A-(r1)-B-(r2)-C 的 r2 段（答案证据所在）。
# BFS 展开在 mega-hub 中转（国家/大洲级实体）处被预算截断，桥边进不了
# 候选池——向量难题集 graph 单模 CR 0.290 的根因（run 162）。专查保送
# 与直达边保送（PAIR_EDGES）同构：路径答案边必须确定性入池
TWO_HOP_BRIDGE_EDGES = """
MATCH (a:Entity {graph_id: $graph_id})-[r1]-(b:Entity {graph_id: $graph_id})-[r2]-(c:Entity {graph_id: $graph_id})
WHERE r1.graph_id = $graph_id AND r2.graph_id = $graph_id
  AND a.id IN $ids AND b.id <> a.id AND c.id <> a.id AND c.id <> b.id
  AND r1.id <> r2.id
RETURN DISTINCT r2.id AS id, startNode(r2).id AS from_id, endNode(r2).id AS to_id, properties(r2) AS data
LIMIT $limit
"""

# 全量快照（社区检测输入）：实体 + 带作用域的关系（SOURCED_FROM 无 graph_id 自然排除）
SNAPSHOT_ENTITIES = """
MATCH (e:Entity {graph_id: $graph_id})
RETURN e.id AS id, properties(e) AS data
"""

SNAPSHOT_RELATIONS = """
MATCH (a:Entity {graph_id: $graph_id})-[r]->(b:Entity {graph_id: $graph_id})
WHERE r.graph_id = $graph_id
RETURN r.id AS id, a.id AS from_id, b.id AS to_id, properties(r) AS data
"""

# 实体分页浏览（图谱浏览页列表；SKIP/LIMIT 服务端分页，替代全量 snapshot）
LIST_NODES_PAGE = """
MATCH (e:Entity {graph_id: $graph_id})
RETURN e.id AS id, e.name AS name, e.type AS type,
       coalesce(e.aliases, []) AS aliases, properties(e) AS props
ORDER BY e.id
SKIP $skip LIMIT $limit
"""

COUNT_NODES = """
MATCH (e:Entity {graph_id: $graph_id})
RETURN count(e) AS total
"""

# 实体来源批量查询（分页浏览 N+1 消除：一次 IN 查询取整页节点的 sources）
ENTITY_SOURCES_BATCH = """
MATCH (e:Entity {graph_id: $graph_id})-[:SOURCED_FROM]->(c:Chunk)
WHERE e.id IN $ids
RETURN e.id AS entity_id, c.doc_id AS doc_id, c.chunk_id AS chunk_id, c.quote AS quote
"""
