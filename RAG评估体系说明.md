# RAG 系统评估体系说明

> RAG（Retrieval-Augmented Generation）系统评估指标与框架详解

---

## 一、检索评估 (Retrieval Evaluation)

检索评估关注的是：给定用户查询，检索系统是否能找到相关的文档。

### 1.1 基础指标

#### Precision (精确率)

**定义**：检索出的文档中，相关文档所占的比例

```
Precision = 相关文档数 / 检索出的文档总数
```

**示例**：
```
查询: "机器学习的基本概念"
检索结果: 10个文档
其中相关: 8个

Precision = 8/10 = 0.8 (80%)
```

**Python实现**：
```python
def precision_at_k(retrieved_docs: List[str], relevant_docs: Set[str], k: int) -> float:
    """
    计算Precision@K

    Args:
        retrieved_docs: 检索出的文档列表（按相关性排序）
        relevant_docs: 相关文档的集合
        k: 考察前K个结果

    Returns:
        Precision@K值
    """
    retrieved_k = retrieved_docs[:k]
    relevant_retrieved = sum(1 for doc in retrieved_k if doc in relevant_docs)
    return relevant_retrieved / k if k > 0 else 0.0

# 示例
retrieved = ["doc1", "doc2", "doc3", "doc4", "doc5"]
relevant = {"doc1", "doc3", "doc4", "doc7", "doc8"}

precision_5 = precision_at_k(retrieved, relevant, 5)  # 0.6
```

**优缺点**：
- ✅ 直观易懂
- ❌ 不能反映召回了多少相关文档
- ❌ 对K值敏感

---

#### Recall (召回率)

**定义**：相关文档中，被检索出的比例

```
Recall = 检索出的相关文档数 / 总相关文档数
```

**示例**：
```
查询: "机器学习的基本概念"
总相关文档: 20个
检索出的相关文档: 8个

Recall = 8/20 = 0.4 (40%)
```

**Python实现**：
```python
def recall_at_k(retrieved_docs: List[str], relevant_docs: Set[str], k: int) -> float:
    """
    计算Recall@K

    Args:
        retrieved_docs: 检索出的文档列表
        relevant_docs: 相关文档的集合
        k: 考察前K个结果

    Returns:
        Recall@K值
    """
    retrieved_k = retrieved_docs[:k]
    relevant_retrieved = sum(1 for doc in retrieved_k if doc in relevant_docs)
    return relevant_retrieved / len(relevant_docs) if relevant_docs else 0.0

# 示例
retrieved = ["doc1", "doc2", "doc3", "doc4", "doc5"]
relevant = {"doc1", "doc3", "doc4", "doc7", "doc8"}

recall_5 = recall_at_k(retrieved, relevant, 5)  # 0.6 (3/5)
```

**优缺点**：
- ✅ 反映了检索完整性
- ❌ 需要知道所有相关文档（实际场景中很难获取）
- ❌ 未考虑排序质量

---

#### F1-Score

**定义**：Precision和Recall的调和平均数

```
F1 = 2 * (Precision * Recall) / (Precision + Recall)
```

**Python实现**：
```python
def f1_score(precision: float, recall: float) -> float:
    """
    计算F1分数

    Returns:
        F1值
    """
    if precision + recall == 0:
        return 0.0
    return 2 * (precision * recall) / (precision + recall)
```

---

### 1.2 排序质量指标

#### NDCG (Normalized Discounted Cumulative Gain)

**定义**：归一化折损累计增益，考虑文档的相关性等级和排序位置

**核心思想**：
1. **CG (Cumulative Gain)**: 累计增益，只考虑相关性得分
   ```
   CG@K = Σ rel_i (i=1 to K)
   ```

2. **DCG (Discounted Cumulative Gain)**: 折损累计增益，位置越靠前权重越高
   ```
   DCG@K = rel_1 + Σ rel_i / log2(i) (i=2 to K)
   ```

3. **NDCG**: 归一化DCG，除以理想DCG
   ```
   NDCG@K = DCG@K / IDCG@K
   ```

**相关性等级**：
- 3：高度相关（完美答案）
- 2：相关（有用信息）
- 1：部分相关（有些帮助）
- 0：不相关

**Python实现**：
```python
import math

def dcg_at_k(retrieved_docs: List[Tuple[str, int]], k: int) -> float:
    """
    计算DCG@K

    Args:
        retrieved_docs: [(doc_id, relevance_score)] 列表，按排序顺序
        k: 考察前K个结果

    Returns:
        DCG@K值
    """
    dcg = 0.0
    for i, (doc_id, rel) in enumerate(retrieved_docs[:k]):
        if i == 0:
            dcg += rel
        else:
            dcg += rel / math.log2(i + 1)
    return dcg

def ndcg_at_k(retrieved_docs: List[Tuple[str, int]],
              ideal_docs: List[Tuple[str, int]],
              k: int) -> float:
    """
    计算NDCG@K

    Args:
        retrieved_docs: 检索结果 [(doc_id, relevance_score)]
        ideal_docs: 理想排序 [(doc_id, relevance_score)]
        k: 考察前K个结果

    Returns:
        NDCG@K值 (0-1之间)
    """
    # 实际DCG
    actual_dcg = dcg_at_k(retrieved_docs, k)

    # 理想DCG（完美排序）
    ideal_dcg = dcg_at_k(ideal_docs, k)

    if ideal_dcg == 0:
        return 0.0

    return actual_dcg / ideal_dcg

# 示例
retrieved = [
    ("doc1", 3),  # 高度相关
    ("doc2", 2),  # 相关
    ("doc3", 1),  # 部分相关
    ("doc4", 0),  # 不相关
    ("doc5", 2),  # 相关
]

ideal = [
    ("doc1", 3),
    ("doc5", 2),
    ("doc2", 2),
    ("doc3", 1),
    ("doc4", 0),
]

ndcg_5 = ndcg_at_k(retrieved, ideal, 5)  # 约0.85
```

**优缺点**：
- ✅ 考虑了相关性等级
- ✅ 考虑了排序位置
- ✅ 归一化，便于比较
- ❌ 需要人工标注相关性等级

---

#### MRR (Mean Reciprocal Rank)

**定义**：第一个相关文档排名的倒数平均值

```
MRR = 1 / rank_of_first_relevant_doc
```

**应用场景**：
- 用户只看第一个结果
- 寻找单一答案的查询

**Python实现**：
```python
def mrr(retrieved_docs_list: List[List[str]],
        relevant_docs_list: List[Set[str]]) -> float:
    """
    计算MRR

    Args:
        retrieved_docs_list: 多个查询的检索结果列表
        relevant_docs_list: 对应的相关文档集合列表

    Returns:
        MRR值
    """
    reciprocal_ranks = []

    for retrieved, relevant in zip(retrieved_docs_list, relevant_docs_list):
        # 找到第一个相关文档的位置
        for rank, doc in enumerate(retrieved, start=1):
            if doc in relevant:
                reciprocal_ranks.append(1.0 / rank)
                break
        else:
            # 没有相关文档
            reciprocal_ranks.append(0.0)

    return sum(reciprocal_ranks) / len(reciprocal_ranks)

# 示例
queries = [
    (["doc1", "doc2", "doc3"], {"doc2", "doc5"}),  # 第一个相关在位置2
    (["doc3", "doc1", "doc2"], {"doc3", "doc4"}),  # 第一个相关在位置1
    (["doc5", "doc4", "doc2"], {"doc1", "doc3"}),  # 没有相关文档
]

mrr_value = mrr(*zip(*queries))  # (1/2 + 1/1 + 0) / 3 = 0.5
```

---

#### MAP (Mean Average Precision)

**定义**：平均精确率的平均值

**计算步骤**：
1. 对每个查询计算AP（Average Precision）
2. 对所有查询的AP求平均

```
AP = Σ (Precision@k * rel_k) / 总相关文档数
MAP = Σ AP_q / 查询总数
```

**Python实现**：
```python
def average_precision(retrieved_docs: List[str],
                      relevant_docs: Set[str]) -> float:
    """
    计算单个查询的平均精确率

    Returns:
        AP值
    """
    precisions = []
    relevant_count = 0

    for i, doc in enumerate(retrieved_docs, start=1):
        if doc in relevant_docs:
            relevant_count += 1
            precision_at_i = relevant_count / i
            precisions.append(precision_at_i)

    if not precisions:
        return 0.0

    return sum(precisions) / len(relevant_docs)

def mean_average_precision(retrieved_docs_list: List[List[str]],
                           relevant_docs_list: List[Set[str]]) -> float:
    """
    计算MAP

    Returns:
        MAP值
    """
    aps = []
    for retrieved, relevant in zip(retrieved_docs_list, relevant_docs_list):
        ap = average_precision(retrieved, relevant)
        aps.append(ap)

    return sum(aps) / len(aps)
```

---

### 1.3 检索评估总结

| 指标 | 适用场景 | 优点 | 缺点 |
|------|----------|------|------|
| **Precision@K** | 关注结果准确性 | 直观简单 | 不考虑召回 |
| **Recall@K** | 关注结果完整性 | 反映召回情况 | 需要全部相关文档 |
| **F1-Score** | 平衡精确和召回 | 综合指标 | 未考虑排序 |
| **NDCG@K** | 多级相关性排序 | 考虑等级和位置 | 需要等级标注 |
| **MRR** | 单答案查询 | 简单有效 | 只考虑第一个相关 |
| **MAP** | 整体质量评估 | 考虑所有相关文档 | 计算复杂 |

**常用K值**：
- NDCG@5: 关注前5个结果（移动端常见）
- NDCG@10: 关注前10个结果（PC端常见）
- Recall@100: 关注召回率

---

## 二、生成评估 (Generation Evaluation / LLM-as-Judge)

生成评估关注的是：LLM生成的答案质量如何。

### 2.1 Faithfulness (忠实度 / 事实一致性)

**定义**：生成的内容是否与检索到的上下文一致，是否存在幻觉（Hallucination）

**评估维度**：
1. **事实一致性**：生成的陈述是否都能在上下文中找到依据
2. **无幻觉**：是否编造了上下文中没有的信息
3. **逻辑一致性**：推理过程是否合理

**评估方法**：

#### 方法1：基于规则的拆解评估

```python
def evaluate_faithfulness(answer: str, context: List[str]) -> Dict[str, Any]:
    """
    评估答案的忠实度

    Approach:
    1. 将答案拆解为多个陈述（claims）
    2. 检查每个陈述是否能在上下文中找到支持
    3. 计算支持度比例

    Returns:
        {
            "faithfulness_score": 0.85,  # 85%的陈述有支持
            "total_claims": 20,
            "supported_claims": 17,
            "unsupported_claims": 3,
            "claim_details": [...]
        }
    """
    # Step 1: 拆解答案为陈述
    claims = extract_claims(answer)

    # Step 2: 检查每个陈述的支持度
    supported = 0
    claim_details = []

    for claim in claims:
        is_supported = verify_claim_in_context(claim, context)

        claim_details.append({
            "claim": claim,
            "supported": is_supported,
            "evidence": find_evidence(claim, context) if is_supported else None
        })

        if is_supported:
            supported += 1

    # Step 3: 计算分数
    faithfulness = supported / len(claims) if claims else 0.0

    return {
        "faithfulness_score": faithfulness,
        "total_claims": len(claims),
        "supported_claims": supported,
        "unsupported_claims": len(claims) - supported,
        "claim_details": claim_details
    }

def verify_claim_in_context(claim: str, context: List[str]) -> bool:
    """
    检查陈述是否能在上下文中找到支持

    Methods:
    1. 精确匹配
    2. 语义相似度匹配
    3. NLI (Natural Language Inference)
    """
    # 简化版本：使用语义相似度
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity

    vectorizer = TfidfVectorizer()
    texts = [claim] + context

    tfidf_matrix = vectorizer.fit_transform(texts)
    claim_vector = tfidf_matrix[0:1]
    context_vectors = tfidf_matrix[1:]

    similarities = cosine_similarity(claim_vector, context_vectors)[0]

    # 如果任一上下文片段相似度>阈值，认为有支持
    return max(similarities) > 0.6
```

#### 方法2：LLM-as-Judge

```python
async def evaluate_faithfulness_llm(
    answer: str,
    context: List[str],
    llm_service: LLMService
) -> float:
    """
    使用LLM评估忠实度

    Prompt设计:
    1. 给定上下文
    2. 给定答案
    3. 让LLM判断答案是否基于上下文
    """
    context_text = "\n".join([f"[{i+1}] {c}" for i, c in enumerate(context)])

    prompt = f"""
你是一个专业的答案质量评估专家。请评估以下答案是否忠实地基于给定的上下文。

【上下文】
{context_text}

【答案】
{answer}

请评估：
1. 答案中的所有陈述是否都能在上下文中找到支持？
2. 答案是否包含上下文中没有的信息（幻觉）？
3. 答案的推理是否合理？

请给出一个0-1之间的忠实度分数，并说明理由。

格式：
分数: 0.XX
理由: [简要说明]
"""

    response = await llm_service.generate(prompt)

    # 解析LLM返回
    score = parse_score_from_response(response)
    return score

def parse_score_from_response(response: str) -> float:
    """从LLM响应中解析分数"""
    import re

    # 匹配 "分数: 0.XX" 或 "分数:0.XX"
    match = re.search(r'分数[:\s]*([0-9.]+)', response)
    if match:
        return float(match.group(1))

    # 备用：查找第一个小数
    matches = re.findall(r'\d+\.\d+', response)
    if matches:
        score = float(matches[0])
        return min(max(score, 0.0), 1.0)  # 确保在0-1之间

    return 0.5  # 默认分数
```

**Faithfulness评估标准**：
- **0.9-1.0**: 优秀，答案完全基于上下文，无幻觉
- **0.7-0.9**: 良好，大部分陈述有支持
- **0.5-0.7**: 及格，约半数陈述有支持
- **0.3-0.5**: 较差，较多幻觉
- **0.0-0.3**: 很差，大部分内容是幻觉

---

### 2.2 Answer Relevance (答案相关性)

**定义**：生成的答案是否有效地回答了用户的问题

**评估维度**：
1. **直接性**：是否直接回答问题
2. **完整性**：是否涵盖了问题的各个方面
3. **有用性**：对用户是否有实际帮助

**评估方法**：

#### LLM-as-Judge方法

```python
async def evaluate_answer_relevance(
    question: str,
    answer: str,
    llm_service: LLMService
) -> Dict[str, Any]:
    """
    评估答案相关性

    Returns:
        {
            "relevance_score": 0.85,
            "directness": 0.9,
            "completeness": 0.8,
            "helpfulness": 0.85,
            "reasoning": "..."
        }
    """
    prompt = f"""
你是一个专业的答案质量评估专家。请评估以下答案对问题的相关性。

【问题】
{question}

【答案】
{answer}

请从以下维度评分（0-1之间）：

1. **直接性**: 答案是否直接回答了问题，没有跑题？
2. **完整性**: 答案是否完整地回答了问题的所有方面？
3. **有用性**: 答案对用户是否有实际帮助和价值？

请按以下格式输出：

直接性: 0.XX
完整性: 0.XX
有用性: 0.XX
综合相关性: 0.XX
理由: [100字以内的简要说明]
"""

    response = await llm_service.generate(prompt)

    # 解析响应
    scores = parse_relevance_response(response)

    # 综合分数（加权平均）
    weights = {"directness": 0.4, "completeness": 0.3, "helpfulness": 0.3}
    relevance = (
        scores["directness"] * weights["directness"] +
        scores["completeness"] * weights["completeness"] +
        scores["helpfulness"] * weights["helpfulness"]
    )

    return {
        "relevance_score": relevance,
        **scores,
        "reasoning": extract_reasoning(response)
    }

def parse_relevance_response(response: str) -> Dict[str, float]:
    """解析相关性评估响应"""
    import re

    scores = {}
    labels = {
        "直接性": "directness",
        "完整性": "completeness",
        "有用性": "helpfulness",
        "综合相关性": "relevance"
    }

    for zh_label, en_key in labels.items():
        pattern = f"{zh_label}[:\\s]*([0-9.]+)"
        match = re.search(pattern, response)
        if match:
            scores[en_key] = float(match.group(1))
        else:
            scores[en_key] = 0.5  # 默认值

    return scores
```

**Answer Relevance评估标准**：
- **0.9-1.0**: 优秀，直接、完整、有用的答案
- **0.7-0.9**: 良好，基本满足需求
- **0.5-0.7**: 及格，部分回答了问题
- **0.3-0.5**: 较差，答非所问或不完整
- **0.0-0.3**: 很差，完全无关

---

### 2.3 Context Relevance (上下文相关性)

**定义**：检索到的上下文是否与问题相关

**评估方法**：

```python
async def evaluate_context_relevance(
    question: str,
    context: List[str],
    llm_service: LLMService
) -> float:
    """
    评估上下文相关性

    判断检索到的文档片段是否与问题相关
    """
    context_text = "\n".join([f"[{i+1}] {c}" for i, c in enumerate(context)])

    prompt = f"""
请评估以下上下文片段与问题的相关性。

【问题】
{question}

【上下文片段】
{context_text}

请评估：
1. 有多少比例的上下文片段与问题直接相关？
2. 这些片段是否包含回答问题所需的关键信息？

请给出一个0-1之间的相关性分数。

格式：
分数: 0.XX
理由: [简要说明]
"""

    response = await llm_service.generate(prompt)
    score = parse_score_from_response(response)

    return score
```

---

### 2.4 生成评估总结

| 指标 | 评估目标 | 评估方法 | 难度 |
|------|----------|----------|------|
| **Faithfulness** | 答案是否基于上下文，无幻觉 | 规则拆解 / LLM-as-Judge | 中 |
| **Answer Relevance** | 答案是否有效回答问题 | LLM-as-Judge | 低 |
| **Context Relevance** | 检索的上下文是否相关 | LLM-as-Judge | 低 |
| **Coherence** | 答案是否通顺连贯 | LLM-as-Judge | 低 |

**LLM-as-Judge最佳实践**：
1. **使用强大的LLM**：如GPT-4、Claude等，保证评估质量
2. **详细的Prompt**：明确评分标准，给出示例
3. **多次评估取平均**：减少LLM输出的随机性
4. **人类校验**：定期抽查LLM评估的准确性

---

## 三、RAGAS 框架集成

RAGAS (Retrieval Augmented Generation Assessment) 是一个专门用于评估RAG系统的开源框架。

### 3.1 RAGAS 简介

**GitHub**: https://github.com/explodinggradients/ragas

**特点**：
- 专门为RAG系统设计
- 提供多种评估指标
- 支持LLM-as-Judge
- 易于集成和使用

### 3.2 RAGAS 核心指标

#### Faithfulness (忠实度)

```python
from ragas import evaluate
from ragas.metrics import faithfulness

# 准备数据
dataset = [
    {
        "question": "什么是机器学习？",
        "answer": "机器学习是人工智能的一个分支...",
        "contexts": ["机器学习是...", "AI领域包括..."],
        "ground_truth": "机器学习是..."
    }
]

# 评估
result = evaluate(
    dataset=dataset,
    metrics=[faithfulness]
)

print(result["faithfulness"])  # 0.85
```

#### Answer Relevancy (答案相关性)

```python
from ragas.metrics import answer_relevancy

result = evaluate(
    dataset=dataset,
    metrics=[answer_relevancy]
)

print(result["answer_relevancy"])  # 0.78
```

#### Context Precision (上下文精确率)

```python
from ragas.metrics import context_precision

result = evaluate(
    dataset=dataset,
    metrics=[context_precision]
)

print(result["context_precision"])  # 0.82
```

#### Context Recall (上下文召回率)

```python
from ragas.metrics import context_recall

result = evaluate(
    dataset=dataset,
    metrics=[context_recall]
)

print(result["context_recall"])  # 0.75
```

### 3.3 完整评估流程

```python
from ragas import evaluate
from ragas.metrics import (
    faithfulness,
    answer_relevancy,
    context_precision,
    context_recall
)

# 准备评估数据
eval_dataset = [
    {
        "question": "问题1",
        "answer": "生成的答案1",
        "contexts": ["上下文1", "上下文2"],
        "ground_truth": "参考答案1"
    },
    {
        "question": "问题2",
        "answer": "生成的答案2",
        "contexts": ["上下文3", "上下文4"],
        "ground_truth": "参考答案2"
    },
    # ... 更多样本
]

# 执行评估
result = evaluate(
    dataset=eval_dataset,
    metrics=[
        faithfulness,
        answer_relevancy,
        context_precision,
        context_recall
    )
)

# 查看结果
print(result)
#            faithfulness  answer_relevancy  context_precision  context_recall
# count            10.00             10.00              10.00           10.00
# mean              0.82              0.75               0.78           0.71
# std               0.12              0.15               0.11           0.18
```

### 3.4 集成到现有系统

```python
# api/src/services/evaluation/ragas_service.py

from ragas import evaluate
from ragas.metrics import (
    faithfulness,
    answer_relevancy,
    context_precision,
    context_recall,
    context_relevancy
)

class RAGASEvaluationService:
    """RAGAS评估服务"""

    def __init__(self, llm_service, embedding_service):
        self.llm_service = llm_service
        self.embedding_service = embedding_service

        # 配置RAGAS使用我们的LLM服务
        from ragas.llms import LLMWrapper
        from ragas.embeddings import EmbeddingWrapper

        self.ragas_llm = LLMWrapper(self.llm_service)
        self.ragas_embedding = EmbeddingWrapper(self.embedding_service)

    async def evaluate_rag_system(
        self,
        qa_pairs: List[QAPair],
        metrics: List[str] = None
    ) -> Dict[str, float]:
        """
        评估RAG系统

        Args:
            qa_pairs: 问答对列表
            metrics: 要评估的指标列表

        Returns:
            评估结果
        """
        if metrics is None:
            metrics = ["faithfulness", "answer_relevancy",
                      "context_precision", "context_recall"]

        # 准备RAGAS数据格式
        dataset = []
        for pair in qa_pairs:
            dataset.append({
                "question": pair.question,
                "answer": pair.generated_answer,
                "contexts": pair.retrieved_contexts,
                "ground_truth": pair.reference_answer
            })

        # 映射指标
        metric_map = {
            "faithfulness": faithfulness,
            "answer_relevancy": answer_relevancy,
            "context_precision": context_precision,
            "context_recall": context_recall,
            "context_relevancy": context_relevancy
        }

        selected_metrics = [metric_map[m] for m in metrics if m in metric_map]

        # 执行评估
        result = evaluate(
            dataset=dataset,
            metrics=selected_metrics,
            llm=self.ragas_llm,
            embedding=self.ragas_embedding
        )

        # 提取结果
        scores = {}
        for metric in metrics:
            if metric in result:
                scores[metric] = result[metric].mean()

        return scores

    async def evaluate_single_query(
        self,
        question: str,
        answer: str,
        contexts: List[str],
        reference_answer: str = None
    ) -> Dict[str, float]:
        """
        评估单个查询

        Returns:
            该查询的各项评估分数
        """
        dataset = [{
            "question": question,
            "answer": answer,
            "contexts": contexts,
            "ground_truth": reference_answer or ""
        }]

        result = evaluate(
            dataset=dataset,
            metrics=[
                faithfulness,
                answer_relevancy,
                context_precision
            ],
            llm=self.ragas_llm
        )

        return {
            "faithfulness": result["faithfulness"].mean(),
            "answer_relevancy": result["answer_relevancy"].mean(),
            "context_precision": result["context_precision"].mean()
        }
```

### 3.5 RAGAS API设计

```python
# api/src/controller/evaluation/ragas_api.py

from fastapi import APIRouter, HTTPException
from typing import List, Dict, Optional

router = APIRouter(prefix="/api/v1/evaluation/ragas", tags=["Evaluation"])

@router.post("/evaluate")
async def evaluate_rag_system(request: RAGASEvaluationRequest):
    """
    使用RAGAS评估RAG系统

    请求体:
    {
        "qa_pairs": [
            {
                "question": "问题",
                "answer": "生成的答案",
                "contexts": ["上下文1", "上下文2"],
                "ground_truth": "参考答案（可选）"
            }
        ],
        "metrics": ["faithfulness", "answer_relevancy", ...]
    }

    响应:
    {
        "success": true,
        "data": {
            "faithfulness": 0.82,
            "answer_relevancy": 0.75,
            "context_precision": 0.78,
            "context_recall": 0.71
        }
    }
    """
    try:
        service = RAGASEvaluationService(
            llm_service=get_llm_service(),
            embedding_service=get_embedding_service()
        )

        # 构建QA对列表
        qa_pairs = [QAPair(**pair) for pair in request.qa_pairs]

        # 执行评估
        scores = await service.evaluate_rag_system(
            qa_pairs=qa_pairs,
            metrics=request.metrics
        )

        return {
            "success": True,
            "data": scores
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/evaluate-single")
async def evaluate_single_query(request: SingleQueryEvaluationRequest):
    """
    评估单个查询的RAG质量

    适用于实时评估场景
    """
    service = RAGASEvaluationService(...)

    scores = await service.evaluate_single_query(
        question=request.question,
        answer=request.answer,
        contexts=request.contexts,
        reference_answer=request.ground_truth
    )

    return {"success": True, "data": scores}
```

---

## 四、Baseline 测量

Baseline测量用于建立系统当前性能基线，便于后续优化效果的对比。

### 4.1 测量维度

#### 检索性能Baseline

```python
async def measure_retrieval_baseline(
    test_queries: List[str],
    vector_db_provider: str,
    collection_name: str,
    embedding_model: str
) -> Dict[str, float]:
    """
    测量检索性能Baseline

    Returns:
        {
            "ndcg@5": 0.75,
            "ndcg@10": 0.82,
            "recall@10": 0.68,
            "recall@50": 0.85,
            "mrr": 0.70,
            "map": 0.72,
            "avg_search_time": 120  # ms
        }
    """
    results = []

    for query in test_queries:
        # 执行检索
        start_time = time.time()
        search_results = await vector_store.search(
            collection_name=collection_name,
            query_text=query,
            top_k=50
        )
        search_time = (time.time() - start_time) * 1000

        # 获取相关文档（假设已有标注）
        relevant_docs = get_relevant_docs(query)

        # 计算指标
        retrieved_ids = [r.id for r in search_results]
        result = {
            "ndcg@5": ndcg_at_k(retrieved_ids[:5], relevant_docs, 5),
            "ndcg@10": ndcg_at_k(retrieved_ids[:10], relevant_docs, 10),
            "recall@10": recall_at_k(retrieved_ids, relevant_docs, 10),
            "recall@50": recall_at_k(retrieved_ids, relevant_docs, 50),
            "search_time": search_time
        }

        results.append(result)

    # 计算平均值
    baseline = {
        "ndcg@5": np.mean([r["ndcg@5"] for r in results]),
        "ndcg@10": np.mean([r["ndcg@10"] for r in results]),
        "recall@10": np.mean([r["recall@10"] for r in results]),
        "recall@50": np.mean([r["recall@50"] for r in results]),
        "avg_search_time": np.mean([r["search_time"] for r in results])
    }

    return baseline
```

#### 端到端RAG性能Baseline

```python
async def measure_rag_baseline(
    test_queries: List[str],
    rag_config: RAGConfig
) -> Dict[str, float]:
    """
    测量端到端RAG性能Baseline

    Returns:
        {
            # 检索指标
            "ndcg@5": 0.75,
            "recall@10": 0.68,

            # 生成指标
            "faithfulness": 0.82,
            "answer_relevancy": 0.75,
            "context_precision": 0.78,

            # 性能指标
            "avg_retrieval_time": 120,
            "avg_generation_time": 1500,
            "avg_total_time": 1620
        }
    """
    results = []

    for query in test_queries:
        # 执行完整RAG流程
        start_time = time.time()

        # Step 1: 检索
        retrieval_start = time.time()
        search_results = await document_qa_service.search(
            query=query,
            config=rag_config
        )
        retrieval_time = (time.time() - retrieval_start) * 1000

        # Step 2: 生成
        generation_start = time.time()
        answer = await document_qa_service.generate(
            query=query,
            search_results=search_results,
            config=rag_config
        )
        generation_time = (time.time() - generation_start) * 1000

        total_time = (time.time() - start_time) * 1000

        # Step 3: 评估质量
        quality = await evaluate_single_query(
            question=query,
            answer=answer,
            contexts=[r.content for r in search_results],
            reference_answer=get_reference_answer(query)
        )

        results.append({
            **quality,
            "retrieval_time": retrieval_time,
            "generation_time": generation_time,
            "total_time": total_time
        })

    # 计算平均值
    baseline = {
        k: np.mean([r[k] for r in results])
        for k in results[0].keys()
    }

    return baseline
```

### 4.2 Baseline报告

```python
def generate_baseline_report(
    baseline_before: Dict[str, float],
    baseline_after: Dict[str, float] = None
) -> str:
    """
    生成Baseline对比报告

    Args:
        baseline_before: 优化前的基线
        baseline_after: 优化后的基线（可选）

    Returns:
        Markdown格式的报告
    """
    report = "# RAG系统性能Baseline报告\n\n"

    # Baseline数据
    report += "## 优化前Baseline\n\n"
    report += "| 指标 | 数值 |\n"
    report += "|------|------|\n"
    for key, value in baseline_before.items():
        report += f"| {key} | {value:.4f} |\n"

    # 对比数据（如果有）
    if baseline_after:
        report += "\n## 优化后Baseline\n\n"
        report += "| 指标 | 优化前 | 优化后 | 提升 |\n"
        report += "|------|--------|--------|------|\n"

        for key in baseline_before.keys():
            before = baseline_before[key]
            after = baseline_after[key]
            improvement = ((after - before) / before * 100) if before > 0 else 0

            report += f"| {key} | {before:.4f} | {after:.4f} | "
            report += f"+{improvement:.2f}% |\n"

    return report
```

### 4.3 Baseline存储与管理

```python
# api/src/models/baseline.py

from sqlalchemy import Column, Integer, Float, String, JSON, DateTime
from sqlalchemy.sql import func
from datetime import datetime

class Baseline(Base):
    """Baseline记录"""
    __tablename__ = "baselines"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)  # baseline名称
    version = Column(String(50), nullable=False)  # 版本号

    # 检索指标
    ndcg_at_5 = Column(Float)
    ndcg_at_10 = Column(Float)
    recall_at_10 = Column(Float)
    recall_at_50 = Column(Float)
    mrr = Column(Float)
    map_score = Column(Float)

    # 生成指标
    faithfulness = Column(Float)
    answer_relevancy = Column(Float)
    context_precision = Column(Float)
    context_recall = Column(Float)

    # 性能指标
    avg_retrieval_time = Column(Float)  # ms
    avg_generation_time = Column(Float)  # ms
    avg_total_time = Column(Float)  # ms

    # 元数据
    config = Column(JSON)  # RAG配置快照
    test_queries = Column(JSON)  # 测试查询列表
    test_data_size = Column(Integer)  # 测试集大小

    created_at = Column(DateTime, default=datetime.utcnow)
    notes = Column(String(500))  # 备注

    def to_dict(self):
        """转换为字典"""
        return {
            "id": self.id,
            "name": self.name,
            "version": self.version,
            "ndcg_at_5": self.ndcg_at_5,
            "ndcg_at_10": self.ndcg_at_10,
            "recall_at_10": self.recall_at_10,
            "recall_at_50": self.recall_at_50,
            "mrr": self.mrr,
            "map_score": self.map_score,
            "faithfulness": self.faithfulness,
            "answer_relevancy": self.answer_relevancy,
            "context_precision": self.context_precision,
            "context_recall": self.context_recall,
            "avg_retrieval_time": self.avg_retrieval_time,
            "avg_generation_time": self.avg_generation_time,
            "avg_total_time": self.avg_total_time,
            "created_at": self.created_at.isoformat(),
            "notes": self.notes
        }
```

```python
# api/src/services/evaluation/baseline_service.py

class BaselineService:
    """Baseline管理服务"""

    async def create_baseline(
        self,
        name: str,
        test_queries: List[str],
        config: RAGConfig
    ) -> Baseline:
        """
        创建新的Baseline记录

        Process:
        1. 执行测试查询
        2. 计算各项指标
        3. 保存到数据库
        """
        # 执行测试
        results = await self.run_test_suite(test_queries, config)

        # 保存Baseline
        baseline = Baseline(
            name=name,
            version=self._generate_version(),
            test_queries=test_queries,
            test_data_size=len(test_queries),
            config=config.dict(),
            **results
        )

        self.session.add(baseline)
        await self.session.commit()
        await self.session.refresh(baseline)

        return baseline

    async def compare_baselines(
        self,
        baseline_id_1: int,
        baseline_id_2: int
    ) -> Dict[str, Dict]:
        """
        对比两个Baseline

        Returns:
            {
                "baseline_1": {...},
                "baseline_2": {...},
                "comparison": {
                    "ndcg_at_5": {"before": 0.75, "after": 0.82, "improvement": "+9.3%"},
                    ...
                }
            }
        """
        baseline_1 = await self.get_baseline(baseline_id_1)
        baseline_2 = await self.get_baseline(baseline_id_2)

        comparison = {}
        for key in ["ndcg_at_5", "ndcg_at_10", "faithfulness", ...]:
            before_val = getattr(baseline_1, key)
            after_val = getattr(baseline_2, key)

            if before_val and after_val:
                improvement = ((after_val - before_val) / before_val) * 100
                comparison[key] = {
                    "before": before_val,
                    "after": after_val,
                    "improvement": f"+{improvement:.2f}%"
                }

        return {
            "baseline_1": baseline_1.to_dict(),
            "baseline_2": baseline_2.to_dict(),
            "comparison": comparison
        }
```

### 4.4 Baseline API设计

```python
# api/src/controller/evaluation/baseline_api.py

from fastapi import APIRouter, HTTPException
from typing import List

router = APIRouter(prefix="/api/v1/evaluation/baselines", tags=["Baselines"])

@router.post("/create")
async def create_baseline(request: CreateBaselineRequest):
    """
    创建新的Baseline

    请求体:
    {
        "name": "优化前Baseline",
        "test_queries": ["查询1", "查询2", ...],
        "config": {...}
    }

    响应:
    {
        "success": true,
        "data": {
            "id": 1,
            "name": "优化前Baseline",
            "version": "v1.0.0",
            "ndcg_at_5": 0.75,
            ...
        }
    }
    """
    service = BaselineService()
    baseline = await service.create_baseline(
        name=request.name,
        test_queries=request.test_queries,
        config=request.config
    )

    return {"success": True, "data": baseline.to_dict()}

@router.get("/list")
async def list_baselines(
    limit: int = 20,
    offset: int = 0
):
    """获取Baseline列表"""
    service = BaselineService()
    baselines = await service.list_baselines(limit, offset)

    return {
        "success": True,
        "data": {
            "items": [b.to_dict() for b in baselines.items],
            "total": baselines.total
        }
    }

@router.get("/{baseline_id}")
async def get_baseline(baseline_id: int):
    """获取Baseline详情"""
    service = BaselineService()
    baseline = await service.get_baseline(baseline_id)

    return {"success": True, "data": baseline.to_dict()}

@router.post("/compare")
async def compare_baselines(request: CompareBaselinesRequest):
    """
    对比两个Baseline

    请求体:
    {
        "baseline_id_1": 1,
        "baseline_id_2": 2
    }
    """
    service = BaselineService()
    comparison = await service.compare_baselines(
        request.baseline_id_1,
        request.baseline_id_2
    )

    return {"success": True, "data": comparison}
```

---

## 五、评估指标总结

### 5.1 指标分类

| 类别 | 指标 | 评估目标 | 适用阶段 |
|------|------|----------|----------|
| **检索质量** | Precision@K | 结果准确性 | 开发、测试 |
| | Recall@K | 结果完整性 | 测试 |
| | NDCG@K | 排序质量（多级相关） | 测试 |
| | MRR | 首个相关位置 | 测试 |
| | MAP | 整体质量 | 测试 |
| **生成质量** | Faithfulness | 事实一致性 | 测试、生产 |
| | Answer Relevance | 答案相关性 | 测试、生产 |
| | Context Relevance | 上下文相关性 | 测试 |
| **性能** | 检索延迟 | 响应速度 | 开发、测试 |
| | 生成延迟 | 响应速度 | 开发、测试 |
| | 端到端延迟 | 整体速度 | 开发、测试 |

### 5.2 评估建议

**开发阶段**：
- 使用小规模测试集（50-100个查询）
- 快速迭代，关注核心指标（NDCG@10, Faithfulness）
- 建立Baseline，跟踪变化趋势

**测试阶段**：
- 使用中等规模测试集（200-500个查询）
- 评估所有指标
- 与Baseline对比，验证优化效果

**生产阶段**：
- 采样评估（1-5%的请求）
- 关注用户体验指标（Answer Relevance）
- 持续监控，发现问题

### 5.3 目标设定

基于业界经验和RAG系统实践：

| 指标 | 最低要求 | 及格 | 良好 | 优秀 |
|------|----------|------|------|------|
| NDCG@10 | >0.60 | >0.70 | >0.80 | >0.85 |
| Recall@50 | >0.70 | >0.75 | >0.85 | >0.90 |
| Faithfulness | >0.70 | >0.80 | >0.85 | >0.90 |
| Answer Relevance | >0.65 | >0.75 | >0.85 | >0.90 |
| 端到端延迟 | <5s | <3s | <2s | <1s |

---

**文档版本**: v1.0
**创建时间**: 2026-01-30
**最后更新**: 2026-01-30
