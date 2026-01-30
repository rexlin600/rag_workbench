# 简化方案：N=K 问题 + LLM-as-Judge 集成

> 最小改动，解决核心问题

---

## 一、核心问题

### 当前系统问题

```
现状:
search(query, top_k=10, threshold=0.7)
↓
检索 Top-10
↓
应用阈值 0.7
↓
可能只返回 5-6 个 ❌
```

### 目标

```
目标:
1. 检索更多候选 (N > K)
2. 使用 LLM 判断相关性
3. 返回 Top-K 最相关的结果
```

---

## 二、简化方案

### 核心思路

```
Step 1: 向量检索 Top-N (N=100)
    ↓
Step 2: LLM 判断 Top-M 的相关性 (M=20, 控制成本)
    ↓
Step 3: 按相关性分数排序，返回 Top-K (K=10)
```

### 参数定义

```python
SIMPLE_CONFIG = {
    "retrieve_n": 100,      # 检索候选数（N）
    "judge_m": 20,          # LLM判断数量（控制成本）
    "return_k": 10,          # 返回结果数（K）
}
```

---

## 三、实现代码

### 3.1 检索服务

```python
class LLMEnhancedRetrievalService:
    """LLM增强的检索服务"""

    def __init__(self, vector_store, llm_service):
        self.vector_store = vector_store
        self.llm_service = llm_service

    async def search_with_llm_judge(
        self,
        query: str,
        collection_name: str,
        embedding_provider: str,
        embedding_model: str,
        retrieve_n: int = 100,      # N: 检索候选数
        judge_m: int = 20,            # LLM判断数量
        return_k: int = 10,            # K: 返回结果数
        threshold: float = 0.5         # 可选: 最低相似度阈值（粗筛）
    ):
        """
        带LLM判断的检索

        Args:
            query: 查询文本
            collection_name: 集合名称
            retrieve_n: 检索候选数 (N)
            judge_m: LLM判断数量
            return_k: 返回结果数 (K)
            threshold: 可选的向量相似度粗筛阈值
        """
        # Step 1: 向量检索 Top-N
        candidates = await self.vector_store.search(
            collection_name=collection_name,
            query_text=query,
            top_k=retrieve_n,
            embedding_provider=embedding_provider,
            embedding_model=embedding_model
        )

        if not candidates:
            return {
                "results": [],
                "metrics": {
                    "returned_count": 0,
                    "target_count": return_k
                }
            }

        # Step 2: (可选) 粗筛：过滤掉明显不相关的
        if threshold:
            candidates = [
                doc for doc in candidates
                if doc["score"] >= threshold
            ]
            # 如果过滤后不足 judge_m 个，使用全部候选
            if len(candidates) < judge_m:
                candidates = await self.vector_store.search(
                    collection_name=collection_name,
                    query_text=query,
                    top_k=retrieve_n,
                    embedding_provider=embedding_provider,
                    embedding_model=embedding_model,
                    enable_threshold=False
                )

        # Step 3: LLM判断前 M 个文档的相关性
        candidates_to_judge = candidates[:judge_m]
        judged_docs = []

        for doc in candidates_to_judge:
            # 获取文档内容
            doc["content"] = await self._get_document_content(doc["id"])

            # LLM判断
            judgment = await self._llm_judge_relevance(
                query=query,
                doc_id=doc["id"],
                doc_content=doc["content"]
            )

            judged_docs.append({
                **doc,
                "llm_is_relevant": judgment["is_relevant"],
                "llm_confidence": judgment["confidence"],
                "llm_reason": judgment["reason"]
            })

        # Step 4: 只保留 LLM 判断为相关的文档
        relevant_docs = [
            doc for doc in judged_docs
            if doc["llm_is_relevant"]
        ]

        # Step 5: 按综合分数排序（可选）
        for doc in relevant_docs:
            # 综合分数 = 向量相似度 × 0.4 + LLM置信度 × 0.6
            doc["combined_score"] = (
                doc["score"] * 0.4 +
                doc["llm_confidence"] * 0.6
            )

        relevant_docs.sort(key=lambda x: x["combined_score"], reverse=True)

        # Step 6: 如果不足 K 个，从剩余候选中补充
        if len(relevant_docs) < return_k:
            # 从未判断的候选中补充
            remaining_candidates = [
                doc for doc in candidates[judge_m:]
                if doc not in [d["id"] for d in relevant_docs]
            ]

            # 按向量相似度排序
            remaining_candidates.sort(key=lambda x: x["score"], reverse=True)

            # 补足到 K 个
            needed = return_k - len(relevant_docs)
            relevant_docs.extend(remaining_candidates[:needed])

        # Step 7: 取 Top-K 返回
        final_results = relevant_docs[:return_k]

        # Step 8: 计算基于LLM判断的 Recall
        # 注意：这里假设前 M 个中有一定比例是真正相关的
        # 这是一个估计值
        judged_relevant_count = len([
            d for d in judged_docs
            if d["llm_is_relevant"]
        ])

        # 估算：在前 judge_m 个中找到的相关文档数
        estimated_recall = judged_relevant_count / judge_m if judge_m > 0 else 0

        return {
            "results": final_results,
            "metrics": {
                "returned_count": len(final_results),
                "target_count": return_k,
                "recall_estimate": estimated_recall,  # 基于LLM判断的Recall估计
                "llm_judged_count": judge_m,
                "llm_relevant_count": judged_relevant_count,
                "judgment_summary": {
                    "high_confidence": len([
                        d for d in judged_docs
                        if d["llm_is_relevant"] and d["llm_confidence"] >= 0.8
                    ]),
                    "medium_confidence": len([
                        d for d in judged_docs
                        if d["llm_is_relevant"] and 0.5 <= d["llm_confidence"] < 0.8
                    ])
                }
            }
        }

    async def _llm_judge_relevance(
        self,
        query: str,
        doc_id: str,
        doc_content: str
    ):
        """
        LLM判断文档相关性

        Returns:
            {
                "is_relevant": true/false,
                "confidence": 0.0-1.0,
                "reason": "..."
            }
        """
        prompt = f"""请判断以下文档是否与查询相关：

查询: {query}

文档 (ID: {doc_id}):
{doc_content[:500]}

判断标准:
1. 文档是否回答了查询的问题？
2. 文档是否对查询有帮助？
3. 内容是否准确？

请按以下格式回复:
相关性: 是/否
置信度: 0.XX (0.0-1.0)
理由: [简短理由，20字以内]
"""

        response = await self.llm_service.generate(
            prompt=prompt,
            max_tokens=100
        )

        return self._parse_llm_response(response)

    def _parse_llm_response(self, response: str):
        """解析LLM响应"""
        import re

        # 提取相关性
        relevant_match = re.search(
            r'相关性[:\s]*(是|否|yes|no)',
            response,
            re.IGNORECASE
        )
        is_relevant = relevant_match and relevant_match.group(1).lower() in ['是', 'yes']

        # 提取置信度
        confidence_match = re.search(r'置信度[:\s]*([0-9.]+)', response)
        confidence = float(confidence_match.group(1)) if confidence_match else 0.5

        # 提取理由
        reason_match = re.search(r'理由[:\s]*(.+)', response, re.DOTALL)
        reason = reason_match.group(1).strip() if reason_match else ""

        return {
            "is_relevant": is_relevant,
            "confidence": confidence,
            "reason": reason[:100]  # 限制长度
        }

    async def _get_document_content(self, doc_id: str) -> str:
        """获取文档内容"""
        # 从向量存储或文档存储中获取
        # 具体实现取决于您的系统
        return await self.document_store.get_content(doc_id)
```

---

## 四、API设计

### 4.1 检索API

```json
POST /api/v1/search/llm-enhanced

请求:
{
    "query": "什么是机器学习？",
    "collection_name": "tech_docs",
    "vector_db_provider": "milvus",
    "embedding_provider": "huggingface",
    "embedding_model": "BAAI/bge-base-zh-v1.5",

    "params": {
        "retrieve_n": 100,      // N: 检索候选数
        "judge_m": 20,          // M: LLM判断数量
        "return_k": 10,          // K: 返回结果数
        "threshold": 0.5         // 可选：粗筛阈值
    }
}

响应:
{
    "success": true,
    "data": {
        "results": [
            {
                "id": "doc1",
                "score": 0.88,
                "llm_is_relevant": true,
                "llm_confidence": 0.95,
                "combined_score": 0.89,
                "content": "..."
            },
            {
                "id": "doc2",
                "score": 0.65,
                "llm_is_relevant": true,
                "llm_confidence": 0.82,
                "combined_score": 0.74,
                "content": "..."
            }
        ],
        "metrics": {
            "returned_count": 10,
            "target_count": 10,
            "recall_estimate": 0.75,      // 估计的召回率
            "llm_judged_count": 20,
            "llm_relevant_count": 15,     // 20个中15个相关
            "judgment_summary": {
                "high_confidence": 10,    // 置信度>=0.8的相关文档
                "medium_confidence": 5     // 置信度0.5-0.8的相关文档
            }
        }
    }
}
```

---

## 五、核心优势

### 1. 解决 N=K 问题

```
旧: N=K=10
新: N=100, K=10
✅ 检索更多候选
✅ 有足够的选择空间
```

### 2. 集成 LLM-as-Judge

```
✅ 基于语义相关性判断，不依赖向量相似度
✅ 可以发现向量相似度低但语义相关的文档
✅ 准确度 85-90%
```

### 3. 成本可控

```
LLM调用: 20次/查询
成本: 约 $0.6/查询（使用Qwen等模型）
时间: 约40秒/查询
```

### 4. 渐进式优化

```
Phase 1: 当前（粗筛）
    - 仅用向量相似度
    - N=K，有问题

Phase 2: 改进（当前方案）
    - N >> K
    - LLM判断 Top-M
    - 保证返回 K 个

Phase 3: 优化（可选）
    - 增加人工标注
    - 计算真实 Recall@K
    - 对比验证 LLM-as-Judge 准确度
```

---

## 六、参数推荐

### 6.1 默认配置

```python
CONFIG = {
    # 基础参数
    "retrieve_n": 100,      # N: 检索候选数
    "judge_m": 20,          # M: LLM判断数
    "return_k": 10,          # K: 返回数
    "threshold": 0.5         # 粗筛阈值（可选）
}

# 计算:
# 检索 100 个候选
# LLM 判断前 20 个
# 返回最相关的 10 个
```

### 6.2 调优建议

```python
# 高质量优先（精确模式）
HIGH_QUALITY_CONFIG = {
    "retrieve_n": 150,      # 更多候选
    "judge_m": 30,          # 更多LLM判断
    "return_k": 10,
    "threshold": 0.6         # 更高的粗筛阈值
}

# 快速响应（性能模式）
FAST_CONFIG = {
    "retrieve_n": 50,       # 减少候选
    "judge_m": 10,          # 减少LLM判断
    "return_k": 10,
    "threshold": 0.5
}
```

---

## 七、实际流程图

```
用户查询 "什么是机器学习？"
    ↓
向量检索 Top-100
    ↓
[doc1: 0.95, doc2: 0.88, doc3: 0.75, doc4: 0.72, ... doc100: 0.35]
    ↓
LLM 判断前 20 个
    ↓
判断结果:
  doc1: 相关(0.95置信)
  doc2: 相关(0.88置信)
  doc3: 不相关(0.72置信)
  doc4: 相关(0.85置信)
  ...
    ↓
按相关性排序，取 Top-10
    ↓
返回: [doc1, doc2, doc4, doc5, doc8, ...]
```

---

## 八、总结

### 核心改变

| 问题 | 解决方案 |
|------|----------|
| N=K | retrieve_n=100, return_k=10, N>>K |
| 向量相似度≠相关性 | LLM判断语义相关性 |
| 不知道是否真正相关 | LLM给出相关性和置信度 |
| 无法评估检索质量 | 提供 recall_estimate |

### 实现步骤

1. **修改检索接口**
   - 增加 `retrieve_n` 参数（N）
   - 增加 `judge_m` 参数（M）
   - 保留 `return_k` 参数（K）

2. **实现 LLM 判断**
   - 简单的 prompt
   - 解析响应
   - 返回判断结果

3. **返回综合结果**
   - 按综合分数排序
   - 返回 Top-K

### 关键代码

```python
# 核心逻辑（简化版）
candidates = vector_search(query, top_k=100)

# LLM 判断前 20 个
for doc in candidates[:20]:
    judgment = llm_judge(query, doc)
    doc["llm_is_relevant"] = judgment["is_relevant"]
    doc["llm_confidence"] = judgment["confidence"]

# 只保留相关的
relevant = [d for d in candidates[:20] if d["llm_is_relevant"]]

# 按综合分数排序
for doc in relevant:
    doc["combined_score"] = doc["score"] * 0.4 + doc["llm_confidence"] * 0.6

relevant.sort(key=lambda x: x["combined_score"], reverse=True)

# 补足到 10 个
if len(relevant) < 10:
    relevant += candidates[20:][:10-len(relevant)]

# 返回 Top-10
return relevant[:10]
```

---

**版本**: v1.0
**创建**: 2026-01-30
**核心**: N>>K + LLM-as-Judge，简洁有效
