
import pytest


def _make_doc(content, metadata=None):
    from foundation.domains.pipeline.schemas.dto.load_structure_dto import Document
    return Document(content=content, metadata=metadata or {})


def _make_strategy(**kwargs):
    from foundation.engine.processing.chunker.strategies.simple_chunk import SimpleChunk
    config = {"params": kwargs}
    return SimpleChunk("simple", config)


class TestSimpleChunk:
    def test_chunk_basic(self):
        strategy = _make_strategy(chunk_size=50, chunk_overlap=10)
        docs = [_make_doc("A" * 200)]
        result = strategy.chunk(docs, {})
        assert len(result) > 1

    def test_chunk_overlap_less_than_size(self):
        strategy = _make_strategy(chunk_size=100, chunk_overlap=20)
        docs = [_make_doc("word " * 100)]
        result = strategy.chunk(docs, {})
        assert all(len(d.content) <= 100 + 50 for d in result)

    def test_chunk_empty_text_returns_empty(self):
        strategy = _make_strategy(chunk_size=100, chunk_overlap=0)
        docs = [_make_doc("")]
        result = strategy.chunk(docs, {})
        assert isinstance(result, list)

    def test_chunk_preserves_metadata(self):
        strategy = _make_strategy(chunk_size=50, chunk_overlap=0)
        docs = [_make_doc("word " * 50, metadata={"source": "test.txt"})]
        result = strategy.chunk(docs, {})
        for chunk in result:
            assert chunk.metadata.get("source") == "test.txt"

    def test_chunk_adds_chunk_index_metadata(self):
        strategy = _make_strategy(chunk_size=30, chunk_overlap=0)
        docs = [_make_doc("word " * 30)]
        result = strategy.chunk(docs, {})
        for _i, chunk in enumerate(result):
            assert "chunk_index" in chunk.metadata

    def test_chunk_invalid_chunk_size_raises(self):
        strategy = _make_strategy()
        docs = [_make_doc("some text")]
        with pytest.raises(ValueError, match="chunk_size"):
            strategy.chunk(docs, {"chunk_size": -1, "chunk_overlap": 0})

    def test_chunk_overlap_gte_size_raises(self):
        strategy = _make_strategy()
        docs = [_make_doc("some text")]
        with pytest.raises(ValueError, match="chunk_overlap"):
            strategy.chunk(docs, {"chunk_size": 100, "chunk_overlap": 100})

    def test_chunk_override_params(self):
        strategy = _make_strategy(chunk_size=1000, chunk_overlap=200)
        docs = [_make_doc("word " * 50)]
        result = strategy.chunk(docs, {"chunk_size": 50, "chunk_overlap": 5})
        assert len(result) > 1

    def test_chunk_multiple_documents(self):
        strategy = _make_strategy(chunk_size=30, chunk_overlap=0)
        docs = [_make_doc("word " * 20), _make_doc("text " * 20)]
        result = strategy.chunk(docs, {})
        assert len(result) >= 2

    def test_chunk_size_larger_than_text_returns_single_chunk(self):
        strategy = _make_strategy(chunk_size=10000, chunk_overlap=0)
        docs = [_make_doc("short text")]
        result = strategy.chunk(docs, {})
        assert len(result) == 1
        assert result[0].content == "short text"

    def test_chunk_string_chunk_size_converted(self):
        strategy = _make_strategy()
        docs = [_make_doc("word " * 50)]
        result = strategy.chunk(docs, {"chunk_size": "50", "chunk_overlap": "5"})
        assert len(result) > 0

    def test_chunk_invalid_string_chunk_size_raises(self):
        strategy = _make_strategy()
        docs = [_make_doc("some text")]
        with pytest.raises(ValueError, match="chunk_size"):
            strategy.chunk(docs, {"chunk_size": "abc", "chunk_overlap": 0})

    def test_chunk_invalid_string_chunk_overlap_raises(self):
        strategy = _make_strategy()
        docs = [_make_doc("some text")]
        with pytest.raises(ValueError, match="chunk_overlap"):
            strategy.chunk(docs, {"chunk_size": 100, "chunk_overlap": "xyz"})

    def test_chunk_float_chunk_size_raises(self):
        strategy = _make_strategy()
        docs = [_make_doc("some text")]
        with pytest.raises(ValueError, match="chunk_size"):
            strategy.chunk(docs, {"chunk_size": 1.5, "chunk_overlap": 0})

    def test_chunk_negative_overlap_raises(self):
        strategy = _make_strategy()
        docs = [_make_doc("some text")]
        with pytest.raises(ValueError, match="chunk_overlap"):
            strategy.chunk(docs, {"chunk_size": 100, "chunk_overlap": -1})

    def test_chunk_non_list_separators_raises(self):
        strategy = _make_strategy()
        docs = [_make_doc("some text")]
        with pytest.raises(ValueError, match="separators 必须是数组"):
            strategy.chunk(docs, {"chunk_size": 100, "chunk_overlap": 0, "separators": 123})

    def test_chunk_multiline_string_separators_split_by_line(self):
        """字符串 separators 按行拆分为数组（textarea 每行一个），按条切不合并。"""
        strategy = _make_strategy(chunk_size=2000, chunk_overlap=0)
        docs = [_make_doc("段落一。\n\n段落二。\n\n段落三")]
        # 两行输入：第一行字面 \n\n（转义为真实换行），第二行 。
        result = strategy.chunk(docs, {"separators": "\\n\\n\n。", "merge_chunks": False})
        assert len(result) == 3
        # keep_separator="end" 默认把分隔符保留在上一段结尾
        assert result[0].content == "段落一。\n\n"
        assert result[2].content == "段落三"

    def test_chunk_ascii_separator_string_not_corrupted_by_base_unescape(self):
        """纯 ASCII 分隔符（\\n\\s*\\n）不被基类 unicode_escape 提前展开，
        按行拆分后仍保持正则锚点完整。"""
        strategy = _make_strategy(chunk_size=2000, chunk_overlap=0)
        docs = [_make_doc("段落一\n\n段落二\n \n段落三")]
        result = strategy.chunk(docs, {"separators": "\\n\\s*\\n", "is_separator_regex": True, "merge_chunks": False})
        assert [c.content for c in result] == ["段落一", "段落二", "段落三"]

    def test_chunk_news_timestamp_regex_separator(self):
        """正则模式 + 字符串分隔符 + 按条切：新闻语料按时间戳整条切分。"""
        strategy = _make_strategy(chunk_size=2000, chunk_overlap=0)
        text = (
            "2023-08-16 18:24:57，正文：第一条新闻内容 " + "甲" * 60 + "\n"
            "2023-08-16 19:58:26，正文：第二条新闻内容\n"
            "2023-08-16 17:53:26，正文：第三条新闻内容"
        )
        params = {
            "separators": "\\n(?=20\\d{2}-\\d{2}-\\d{2} \\d{2}:\\d{2}:\\d{2}，正文：)",
            "is_separator_regex": True,
            "merge_chunks": False,
        }
        result = strategy.chunk([_make_doc(text)], params)
        assert len(result) == 3
        assert result[0].content.startswith("2023-08-16 18:24:57")
        assert result[1].content.startswith("2023-08-16 19:58:26")
        assert result[2].content.startswith("2023-08-16 17:53:26")
        # 正则元序列不被转义破坏：\d 仍在正则中生效
        assert all("正文：" in c.content for c in result)

    def test_chunk_no_merge_keeps_small_items_separate(self):
        """按条切模式下，小于 chunk_size 的相邻段不被回填合并。"""
        strategy = _make_strategy(chunk_size=2000, chunk_overlap=0)
        docs = [_make_doc("A\n\nB\n\nC")]
        result = strategy.chunk(docs, {"merge_chunks": False})
        assert [c.content for c in result] == ["A\n\n", "B\n\n", "C"]

    def test_chunk_default_merge_chunks_keeps_backward_compat(self):
        """默认 merge_chunks=True：小片段仍回填合并到 chunk_size（旧行为）。"""
        strategy = _make_strategy(chunk_size=2000, chunk_overlap=0)
        docs = [_make_doc("A\n\nB\n\nC")]
        result = strategy.chunk(docs, {})
        assert len(result) == 1

    def test_chunk_no_merge_hard_splits_oversized_item(self):
        """按条切模式下超长段（无剩余分隔符可用）按 chunk_size 二次切割。"""
        strategy = _make_strategy(chunk_size=50, chunk_overlap=0)
        docs = [_make_doc("长" * 120)]
        result = strategy.chunk(docs, {"merge_chunks": False})
        assert all(len(c.content) <= 50 for c in result)
        assert sum(len(c.content) for c in result) == 120

    def test_chunk_separators_non_string_elements_raises(self):
        strategy = _make_strategy()
        docs = [_make_doc("some text")]
        with pytest.raises(ValueError, match="separators 数组中的所有元素"):
            strategy.chunk(docs, {"chunk_size": 100, "chunk_overlap": 0, "separators": [123, "\\n"]})

    def test_chunk_empty_separators_uses_default(self):
        strategy = _make_strategy(chunk_size=50, chunk_overlap=0)
        docs = [_make_doc("word " * 20)]
        result = strategy.chunk(docs, {"separators": []})
        assert len(result) > 0

    def test_chunk_keep_separator_false_string(self):
        strategy = _make_strategy(chunk_size=50, chunk_overlap=0)
        docs = [_make_doc("word\n" * 20)]
        result = strategy.chunk(docs, {"keep_separator": "false"})
        assert len(result) > 0

    def test_chunk_keep_separator_start_string(self):
        strategy = _make_strategy(chunk_size=50, chunk_overlap=0)
        docs = [_make_doc("word\n" * 20)]
        result = strategy.chunk(docs, {"keep_separator": "start"})
        assert len(result) > 0

    def test_chunk_keep_separator_true_string(self):
        strategy = _make_strategy(chunk_size=50, chunk_overlap=0)
        docs = [_make_doc("word\n" * 20)]
        result = strategy.chunk(docs, {"keep_separator": "true"})
        assert len(result) > 0

    def test_chunk_keep_separator_invalid_string_uses_end(self):
        strategy = _make_strategy(chunk_size=50, chunk_overlap=0)
        docs = [_make_doc("word\n" * 20)]
        result = strategy.chunk(docs, {"keep_separator": "invalid_value"})
        assert len(result) > 0

    def test_chunk_keep_separator_numeric_uses_end(self):
        strategy = _make_strategy(chunk_size=50, chunk_overlap=0)
        docs = [_make_doc("word\n" * 20)]
        result = strategy.chunk(docs, {"keep_separator": 42})
        assert len(result) > 0

    def test_chunk_separators_sorted_by_length(self):
        strategy = _make_strategy(chunk_size=100, chunk_overlap=0)
        docs = [_make_doc("para1\n\npara2\n\npara3")]
        result = strategy.chunk(docs, {
            "chunk_size": 100,
            "chunk_overlap": 0,
            "separators": ["\\n", "\\n\\n", " ", ""],
        })
        assert len(result) >= 1

    def test_chunk_length_function_callable_used(self):
        call_count = [0]

        def custom_len(text):
            call_count[0] += 1
            return len(text)

        strategy = _make_strategy(chunk_size=50, chunk_overlap=0)
        docs = [_make_doc("word " * 20)]
        strategy.chunk(docs, {"length_function": custom_len})
        assert call_count[0] > 0

    def test_chunk_length_function_none_uses_default(self):
        strategy = _make_strategy(chunk_size=50, chunk_overlap=0)
        docs = [_make_doc("word " * 20)]
        result = strategy.chunk(docs, {"length_function": None})
        assert len(result) > 0
