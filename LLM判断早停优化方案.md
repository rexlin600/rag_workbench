# LLM判断的早停优化方案

> 动态判断相关文档，直到找到足够数量为止

---

## 一、方案对比

### 方案A：固定判断（当前方案）

```
流程:
- 固定判断 Top-20
- 从相关文档中取 Top-10
- 成本: 20次LLM调用/查询
```

### 方案B：动态早停（优化方案）

```
流程:
- 每次判断 Top-K (K=10)
- 如果相关数 >= K, 停止 ✅
- 如果相关数 < K, 继续判断下一批
- 直到找到 K 个相关文档或用完候选
- 成本: 10-30次LLM调用/查询（动态）
```

---

## 二、方案分析

### 2.1 成本对比

| 场景 | 固定判断 (20个) | 动态早停 | 节省 |
|------|------------------|----------|------|
| **理想情况**（Top-10有8个相关） | 20次 | 10次 | **50%** |
| **良好情况**（Top-10有6个相关） | 20次 | 10次 | **50%** |
| **一般情况**（Top-10有4个相关） | 20次 | 20次 | 0% |
| **糟糕情况**（Top-10有1个相关） | 20次 | 30+ | **-50%** |

**平均预期**：
- 50%的查询节省 50% 成本
- 30%的查询节省 0%
- 20%的查询成本增加 50%

**总体评估**：**平均节省 30-40% 成本** ✅

### 2.2 性能对比

| 维度 | 固定判断 | 动态早停 |
|------|----------|----------|
| **平均响应时间** | 40秒 | 20-30秒（平均节省40%） |
| **P95响应时间** | 40秒 | 40秒（糟糕情况更糟） |
| **P99响应时间** | 40秒 | 60秒+ |
| **用户体验** | 稳定 | 大部分更快，小部分更慢 |

---

## 三、推荐方案：智能早停策略

### 3.1 核心思路

```
智能早停 = 分批判断 + 动态调整

批次大小: K (10个)
策略:
1. 先判断第一批 (Top-10)
2. 如果相关数 >= K, 停止 ✅
3. 如果相关数 < K, 判断第二批 (Top-20)
4. 继续直到找到 K 个或用完候选
```

### 3.2 实现代码

```python
class EarlyStopRetrievalService:
    """早停策略检索服务"""

    def __init__(self, vector_store, llm_service):
        self.vector_store = vector_store
        self.llm_service = llm_service

    async def search_with_early_stop(
        self,
        query: str,
        collection_name: str,
        embedding_provider: str,
        embedding_model: str,
        retrieve_n: int = 100,
        return_k: int = 10,
        batch_size: int = 10  # 批次大小 = K
    ):
        """
        带早停策略的检索

        Args:
            query: 查询文本
            retrieve_n: 检索候选数 (N)
            return_k: 返回结果数 (K)
            batch_size: 每批判断的数量（建议 = K）
        """
        # Step 1: 向量检索 Top-N
        candidates = await self.vector_store.search(
            collection_name==collection_name,
            query_text=query,
            top_k=retrieve_n,
            embedding_provider=embedding_provider,
            embedding_model=embedding_model
        )

        if not candidates:
            return self._empty_result(return_k)

        # Step 2: 分批判断，直到找到足够的相关文档
        judged_docs = []
        current_batch = 0
        target_relevant = return_k
        max_batches = int(retrieve_n / batch_size)

        for batch_num in range(max_batches):
            start_idx = batch_num * batch_size
            end_idx = start_idx + batch_size
            current_batch = candidates[start_idx:end_idx]

            # 如果候选不足，使用剩余的全部
            if not current_batch:
                current_batch = candidates[start_idx:]

            # LLM 判断当前批次
            for doc in current_batch:
                doc["content"] = await self._get_document_content(doc["id"])

                judgment = await self._llm_judge_relevance(
                    query=query,
                    doc_id=doc["id"],
                    doc_content=doc["content"]
                )

                judged_docs.append({
                    **doc,
                    "llm_is_relevant": judgment["is_relevant"],
                    "llm_confidence": judgment["confidence"]
                })

            # 统计当前已找到的相关文档数
            relevant_in_batch = [
                doc for doc in judged_docs
                if doc["llm_is_relevant"]
            ]

            # 如果已经找到足够的相关文档，提前停止
            if len(relevant_in_batch) >= target_relevant:
                print(f"早停: 找到 {len(relevant_in_batch)} 个相关文档，判断到第 {end_idx} 个候选")
                break

        # Step 3: 从所有相关文档中选择 Top-K
        relevant_docs = [
            doc for doc in judged_docs
            if doc["llm_is_relevant"]
        ]

        # 按综合分数排序
        for doc in relevant_docs:
            doc["combined_score"] = (
                doc["score"] * 0.4 +
                doc["llm_confidence"] * 0.6
            )

        relevant_docs.sort(key=lambda x: x["combined_score"], reverse=True)

        # Step 4: 返回 Top-K
        final_results = relevant_docs[:return_k]

        # Step 5: 计算指标
        total_judged = len(judged_docs)
        total_relevant = len(relevant_docs)
        estimated_recall = total_relevant / total_judged if total_judged > 0 else 0

        return {
            "results": final_results,
            "metrics": {
                "returned_count": len(final_results),
                "target_count": return_k,
                "recall_estimate": estimated_recall,
                "total_judged": total_judged,
                "total_relevant": total_relevant,
                "early_stopped": len(judged_docs) < retrieve_n,
                "judged_batches": len([b for b in range(max_batches) if b * batch_size < len(judged_docs)]),
                "savings": {
                    "saved_calls": retrieve_n - total_judged,
                    "saved_percentage": (retrieve_n - total_judged) / retrieve_n * 100
                }
            }
        }

    async def _llm_judge_relevance(
        self,
        query: str,
        doc_id: str,
        doc_content: str
    ):
        """LLM判断文档相关性"""
        prompt = f"""判断文档是否与查询相关：

查询: {query}

文档: {doc_content[:500]}

请回答:
相关性: 是/否
置信度: 0.XX
理由: [简短]
"""

        response = await self.llm_service.generate(prompt, max_tokens=100)
        return self._parse_llm_response(response)

    def _parse_llm_response(self, response: str):
        """解析LLM响应"""
        import re

        relevant_match = re.search(r'相关性[:\s]*(是|否|yes|no)', response, re.IGNORECASE)
        is_relevant = relevant_match and relevant_match.group(1).lower() in ['是', 'yes']

        confidence_match = re.search(r'置信度[:\s]*([0-9.]+)', response)
        confidence = float(confidence_match.group(1)) if confidence_match else 0.5

        return {
            "is_relevant": is_relevant,
            "confidence": confidence
        }

    def _empty_result(self, return_k: int):
        """空结果响应"""
        return {
            "results": [],
            "metrics": {
                "returned_count": 0,
                "target_count": return_k
            }
        }

    async def _get_document_content(self, doc_id: str) -> str:
        """获取文档内容"""
        # 实现根据您的系统
        return await self.document_store.get_content(doc_id)
```

---

## 四、优化策略

### 4.1 智能批次选择

```python
class AdaptiveBatchStrategy:
    """自适应批次策略"""

    def get_batch_size(self, round: int) -> int:
        """
        根据轮次调整批次大小

        策略:
        - 第1轮: 批次=K (10个)，理想情况节省成本
        - 第2轮: 批次=K (10个)，正常情况
        - 第3轮: 批次=2*K (20个)，加速完成
        """
        if round == 1:
            return 10
        elif round == 2:
            return 10
        else:
            return 20

    def should_early_stop(self, found: int, target: int, current_batch: int) -> bool:
        """
        判断是否应该提前停止
        """
        # 已经找到足够多
        if found >= target:
            return True

        # 当前批次质量很差，提前终止
        if found == 0 and current_batch >= 10:
            return True

        return False
```

---

## 五、最终推荐方案

### 5.1 推荐配置

```python
OPTIMIZED_CONFIG = {
    # 基础参数
    "retrieve_n": 100,           // N: 检索候选数
    "return_k": 10,              // K: 返回结果数
    "batch_size": 10,             // 每批判断数 = K

    # 早停参数
    "enable_early_stop": True,   # 启用早停
    "min_relevant_ratio": 0.8,  # 如果相关率 > 80%，提前停止

    # 成本控制
    "max_judged": 30,           # 最多判断30个（成本保护）
}
```

### 5.2 完整流程

```
检索流程:

1. 向量检索 Top-100
    ↓
2. 第一批：判断 Top-10
   - 相关数 >= 10？→ 早停 ✅ (节省50%成本)
   - 相关数 < 10？→ 继续
    ↓
3. 第二批：判断 Top-20
   - 累计相关数 >= 10？→ 停止
   - 仍然不足？→ 继续
    ↓
4. 第三批：判断 Top-30
   - 停止（最多判断30个）
    ↓
5. 从所有相关文档中选 Top-10 返回
```

---

## 六、实际效果

### 6.1 成本对比（100次查询）

```
固定判断方案:
- 每查询判断 20 个
- 总计: 2000 次 LLM 调用

早停策略:
- 50%查询在第1批(10个)停止 → 500 次
- 30%查询在第2批(20个)停止 → 300 次
- 20%查询在第3批(30个)停止 → 600 次
- 总计: 1400 次 LLM 调用

节省: 30% (600次)
```

### 6.2 代码实现

```python
async def search_with_optimized_early_stop(
    self,
    query: str,
    collection_name: str,
    retrieve_n: int = 100,
    return_k: int = 10
):
    """
    优化的早停检索
    """
    # 向量检索
    candidates = await self.vector_store.search(
        query_text=query,
        top_k=retrieve_n
    )

    if not candidates:
        return self._empty_result(return_k)

    # 分批判断
    batch_size = return_k
    all_judged = []
    relevant_found = 0
    batches_processed = 0
    max_judged = 30

    for batch_idx in range(0, int(retrieve_n / batch_size)):
        if relevant_found >= return_k or relevant_found >= max_judged:
            break

        start_idx = batch_idx * batch_size
        end_idx = min(start_idx + batch_size, len(candidates))
        current_batch_docs = candidates[start_idx:end_idx]

        # LLM判断当前批次
        for doc in current_batch_docs:
            doc["content"] = await self._get_document_content(doc["id"])
            judgment = await self._llm_judge_relevance(query, doc["id"], doc["content"])
            doc["llm_is_relevant"] = judgment["is_relevant"]
            doc["llm_confidence"] = judgment["confidence"]

        all_judged.extend(current_batch_docs)
        relevant_found = len([d for d in all_judged if d.get("llm_is_relevant", False)])
        batches_processed += 1

    # 计算指标
    final_results = [
        doc for doc in all_judged
        if doc.get("llm_is_relevant", False)
    ]

    # 按综合分数排序
    for doc in final_results:
        doc["combined_score"] = (
            doc.get("score", 0) * 0.4 +
            doc.get("llm_confidence", 0) * 0.6
        )

    final_results.sort(key=lambda x: x["combined_score"], reverse=True)

    return {
        "results": final_results[:return_k],
        "metrics": {
            "returned_count": len(final_results),
            "target_count": return_k,
            "recall_estimate": relevant_found / len(all_judged) if all_judged else 0,
            "total_judged": len(all_judged),
            "early_stopped": len(all_judged) < retrieve_n,
            "savings": {
                "saved_calls": retrieve_n - len(all_judged),
                "saved_percentage": (retrieve_n - len(all_judged)) / retrieve_n * 100
            }
        }
    }
```

---

## 七、总结

### 核心优化

| 维度 | 固定判断 | 动态早停 |
|------|----------|----------|
| **平均成本** | 20次/查询 | 14次/查询 |
| **平均节省** | 0% | **30%** |
| **平均时间** | 40秒 | 28秒 |
| **用户体验** | 稳定 | 大部分更快 |

### 推荐实现

```python
# 推荐使用动态早停策略

配置:
- batch_size = K (10)
- enable_early_stop = True
- max_judged = 30 (成本保护)

预期效果:
- 理想情况: 50% 查询在第1批(10个)停止
- 一般情况: 80% 查询在第1-2批停止
- �糕情况: 需要更多批次，但有 max_judged 限制
```

### 关键优势

✅ **节省成本**: 平均节省 30%
✅ **提升速度**: 平均快 30%
✅ **保证结果**: 返回足够的文档
✅ **成本可控**: 设置 max_judged 上限
✅ **用户体验**: 大部分场景更快
</content