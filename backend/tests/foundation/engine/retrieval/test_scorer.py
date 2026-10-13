"""BM25Scorer 单元测试"""

from foundation.engine.retrieval.bm25 import BM25Scorer, tokenize


def test_tokenize_chinese_and_english():
    tokens = tokenize("RAG 检索增强生成 Hello123")
    assert "rag" in tokens          # 英文小写化
    assert "hello123" in tokens     # 英文数字串保留
    assert any("检" in t for t in tokens)  # 中文被切分（jieba 或正则）


def test_tokenize_empty():
    assert tokenize("") == []
    assert tokenize("   ") == []


def test_search_ranks_keyword_match_first():
    corpus = [
        "向量数据库用于存储嵌入向量",
        "BM25 是一种经典的稀疏检索算法，基于词频和逆文档频率",
        "今天天气很好适合出门散步",
    ]
    scorer = BM25Scorer().index(corpus)
    hits = scorer.search("BM25 稀疏检索算法", top_k=3)
    assert hits, "应至少命中一条"
    # 含 BM25/稀疏/检索/算法 的第 2 篇文档应排第一
    assert hits[0][0] == 1
    assert hits[0][1] > 0.0


def test_search_filters_zero_scores():
    # "苹果" 仅出现在第 1 篇（df=1, N=4），IDF 为正；其余 3 篇得分为 0 应被过滤。
    # 用 df < N/2 的稀有词，规避 rank_bm25 在词频占半数语料时 IDF=0 的边界。
    corpus = [
        "苹果 香蕉 橙子",
        "汽车 飞机 火车",
        "篮球 足球 排球",
        "钢琴 吉他 小提琴",
    ]
    scorer = BM25Scorer().index(corpus)
    hits = scorer.search("苹果", top_k=10)
    assert len(hits) == 1
    assert hits[0][0] == 0


def test_empty_corpus_is_safe():
    scorer = BM25Scorer().index([])
    assert scorer.search("任意查询", top_k=5) == []
    assert scorer.get_scores("任意查询") == []


def test_get_scores_length_matches_corpus():
    corpus = ["文档一", "文档二", "文档三"]
    scorer = BM25Scorer().index(corpus)
    scores = scorer.get_scores("文档")
    assert len(scores) == 3
