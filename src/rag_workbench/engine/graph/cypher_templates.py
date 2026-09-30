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

# ── 批量入图（G1 收口优化）：UNWIND 单次提交，消除逐条网络往返 ──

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

# ── 社区（G3）：Community 节点 + IN_COMMUNITY 成员边 ──────────────────────

UPSERT_COMMUNITY_BATCH = """
UNWIND $rows AS row
MERGE (c:Community {graph_id: $graph_id, id: row.id})
SET c.level = row.level,
    c.parent_id = row.parent_id,
    c.title = row.title,
    c.summary = row.summary,
    c.size = size(row.entity_ids)
WITH c, row
UNWIND row.entity_ids AS eid
MATCH (e:Entity {graph_id: $graph_id, id: eid})
MERGE (e)-[m:IN_COMMUNITY]->(c)
SET m.level = row.level
"""

# 社区摘要回填（检测先行落社区，摘要生成后按 id 补写）
UPDATE_COMMUNITY_SUMMARY = """
MATCH (c:Community {graph_id: $graph_id, id: $id})
SET c.title = $title, c.summary = $summary
"""

DELETE_COMMUNITIES = """
MATCH (c:Community {graph_id: $graph_id})
DETACH DELETE c
"""

GET_COMMUNITIES = """
MATCH (c:Community {graph_id: $graph_id})
WHERE $level IS NULL OR c.level = $level
RETURN c.id AS id, c.level AS level, c.parent_id AS parent_id,
       c.title AS title, c.summary AS summary, c.size AS size
ORDER BY c.level ASC, c.size DESC, c.id ASC
LIMIT $limit
"""

GET_COMMUNITY_CHILDREN = """
MATCH (c:Community {graph_id: $graph_id, parent_id: $parent_id})
RETURN c.id AS id, c.level AS level, c.parent_id AS parent_id,
       c.title AS title, c.summary AS summary, c.size AS size
ORDER BY c.size DESC, c.id ASC
"""

GET_COMMUNITY_ENTITIES = """
MATCH (e:Entity {graph_id: $graph_id})-[:IN_COMMUNITY]->(c:Community {graph_id: $graph_id, id: $id})
RETURN e.id AS id, properties(e) AS data
LIMIT $limit
"""

COMMUNITY_STATS = """
MATCH (c:Community {graph_id: $graph_id})
RETURN c.level AS level, count(c) AS communities
ORDER BY c.level ASC
"""

# P3.5 描述合并回写：按实体 id 批量覆盖单一 description
UPDATE_ENTITY_DESCRIPTIONS = """
UNWIND $rows AS row
MATCH (e:Entity {graph_id: $graph_id, id: row.id})
SET e.description = row.description
"""

# 问题实体对直达边专查（G2 缺陷修复）：链接实体两两之间的全部边。
# hub 实体（如主角 7512 度）的无界 BFS 会被任意序截断，问句最想要的
# 「实体对直接关系」反而进不了子图——直达边专查 + 保送是关系型问题的
# 确定性答案来源（对齐 MS local search「只取链接实体直接相关关系」口径）
PAIR_EDGES = """
MATCH (a:Entity {graph_id: $graph_id})-[r]->(b:Entity {graph_id: $graph_id})
WHERE r.graph_id = $graph_id AND a.id IN $ids AND b.id IN $ids
RETURN r.id AS id, a.id AS from_id, b.id AS to_id, properties(r) AS data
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
