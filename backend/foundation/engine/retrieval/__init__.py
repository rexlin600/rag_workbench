"""检索层：稀疏检索能力（与向量库品牌无关）。

- ``bm25``：BM25 词法打分器（jieba 分词 + Okapi BM25，可无第三方依赖回退）
- ``sparse``：稀疏向量编码（DashVector DashText BM25 分侧编码 + 锚点选词）
"""
