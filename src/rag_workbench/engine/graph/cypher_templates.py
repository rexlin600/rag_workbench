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

LINK_BY_NAME = """
MATCH (e:Entity {graph_id: $graph_id})
WHERE toLower(e.name) IN $names
   OR ANY(a IN coalesce(e.aliases, []) WHERE toLower(a) IN $names)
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
