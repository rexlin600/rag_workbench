"""参数化 Cypher 模板：禁止拼接 LLM 输出。"""

UPSERT_ENTITY = """
MERGE (e:Entity {graph_id: $graph_id, id: $id})
SET e.name = $name,
    e.type = $type,
    e.aliases = apoc.coll.toSet(coalesce(e.aliases, []) + $aliases),
    e.props_json = $props_json,
    e += $native
WITH e
UNWIND $sources AS s
MERGE (c:Chunk {graph_id: $graph_id, doc_id: s.doc_id, chunk_id: s.chunk_id})
SET c.quote = coalesce(s.quote, c.quote)
MERGE (e)-[:SOURCED_FROM]->(c)
"""

UPSERT_RELATION = """
MATCH (a:Entity {graph_id: $graph_id, id: $from_id})
MATCH (b:Entity {graph_id: $graph_id, id: $to_id})
MERGE (a)-[r:REL {graph_id: $graph_id, id: $id}]->(b)
SET r.type = $type,
    r.confidence = $confidence,
    r.props_json = $props_json
WITH r
UNWIND $sources AS s
MERGE (c:Chunk {graph_id: $graph_id, doc_id: s.doc_id, chunk_id: s.chunk_id})
SET c.quote = coalesce(s.quote, c.quote)
MERGE (r)-[:SOURCED_FROM]->(c)
"""

# 关系上挂 SOURCED_FROM 在 Neo4j 中需关系作起点——部分版本不支持。
# G0 改用关系属性 sources_json 存溯源，Chunk 仍由实体边关联。
UPSERT_RELATION_V2 = """
MATCH (a:Entity {graph_id: $graph_id, id: $from_id})
MATCH (b:Entity {graph_id: $graph_id, id: $to_id})
MERGE (a)-[r:REL {graph_id: $graph_id, id: $id}]->(b)
SET r.type = $type,
    r.confidence = $confidence,
    r.props_json = $props_json,
    r.sources_json = $sources_json
"""

LINK_BY_NAME = """
MATCH (e:Entity {graph_id: $graph_id})
WHERE toLower(e.name) IN $names
   OR ANY(a IN coalesce(e.aliases, []) WHERE toLower(a) IN $names)
RETURN e.id AS id, e.name AS name, e.type AS type,
       coalesce(e.aliases, []) AS aliases, coalesce(e.props_json, '{}') AS props_json
"""

EXPAND_1HOP = """
MATCH (start:Entity {graph_id: $graph_id})
WHERE start.id IN $entity_ids
MATCH p = (start)-[r:REL]-(other:Entity {graph_id: $graph_id})
WHERE r.graph_id = $graph_id
  AND (size($edge_types) = 0 OR r.type IN $edge_types)
RETURN p
LIMIT $limit
"""

EXPAND_2HOP = """
MATCH (start:Entity {graph_id: $graph_id})
WHERE start.id IN $entity_ids
MATCH p = (start)-[rels:REL*1..2]-(other:Entity {graph_id: $graph_id})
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
WHERE remain = 0 AND NOT (e)-[:REL {graph_id: $graph_id}]-()
DETACH DELETE e
"""

DELETE_ORPHAN_RELS = """
MATCH ()-[r:REL {graph_id: $graph_id}]->()
WHERE r.sources_json CONTAINS $doc_id_token
WITH r, r.sources_json AS sj
DELETE r
"""

DELETE_CHUNK_NODES = """
MATCH (c:Chunk {graph_id: $graph_id, doc_id: $doc_id})
DETACH DELETE c
"""
