"""图谱流水线：构建 / 索引 / 词表 / 状态，以及构建页状态查询（status_service）。

与 ``foundation.engine.provider.graph`` 的分工：
- ``engine.graph`` = 图数据库访问层（BaseGraphStorage + Neo4j 策略 + Cypher 模板）
- ``domains.graph.services`` = 图谱构建与运维业务层（抽取、同步、索引、词表、状态）
"""
