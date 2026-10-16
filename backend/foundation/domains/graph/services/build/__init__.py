"""图谱构建链路：LLM 抽取 → 文档级同步 → 删除联动清理。

- extract：切块 JSONL → 逐块 LLM 抽取 → 确定性 ID → 入图
- sync：文档级增量同步编排（skip / 新增 / 更新 / 对账清理）
- ledger：文档级增量簿记（knowledge_operations(graph_build) 的
  progress.document_ledger；阶段 5 接替 graph_build_state 表）
- cleanup：集合删除时的清图与索引/缓存联动失效
- llm_cache：抽取期幂等昂贵调用的响应缓存
"""
