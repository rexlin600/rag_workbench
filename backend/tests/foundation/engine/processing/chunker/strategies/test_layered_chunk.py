import pytest


def _make_doc(content, metadata=None):
    from foundation.domains.pipeline.schemas.dto.load_structure_dto import Document
    return Document(content=content, metadata=metadata or {})


def _make_strategy(**kwargs):
    from foundation.engine.processing.chunker.strategies.layered_chunk import LayeredChunk
    config = {"params": kwargs}
    return LayeredChunk("layered", config)


SIMPLE_MARKDOWN = """# Chapter 1

Content under chapter 1.

## Section 1.1

Content under section 1.1.

## Section 1.2

Content under section 1.2.

# Chapter 2

Content under chapter 2.
"""


class TestLayeredChunkImpl:
    def test_chunk_basic_splits_by_h1(self):
        strategy = _make_strategy()
        docs = [_make_doc(SIMPLE_MARKDOWN)]
        params = {
            "headers_to_split_on": [
                {"symbol": "#", "name": "Header 1"},
                {"symbol": "##", "name": "Header 2"},
            ]
        }
        result = strategy.chunk(docs, params)
        assert len(result) > 1

    def test_chunk_preserves_metadata(self):
        strategy = _make_strategy()
        docs = [_make_doc(SIMPLE_MARKDOWN, metadata={"source": "doc.md"})]
        params = {
            "headers_to_split_on": [
                {"symbol": "#", "name": "Header 1"},
            ]
        }
        result = strategy.chunk(docs, params)
        for chunk in result:
            assert chunk.metadata.get("source") == "doc.md"

    def test_chunk_adds_chunk_index(self):
        strategy = _make_strategy()
        docs = [_make_doc(SIMPLE_MARKDOWN)]
        params = {
            "headers_to_split_on": [
                {"symbol": "#", "name": "Header 1"},
                {"symbol": "##", "name": "Header 2"},
            ]
        }
        result = strategy.chunk(docs, params)
        for chunk in result:
            assert "chunk_index" in chunk.metadata

    def test_chunk_uses_default_headers_when_empty(self):
        strategy = _make_strategy()
        docs = [_make_doc(SIMPLE_MARKDOWN)]
        result = strategy.chunk(docs, {"headers_to_split_on": []})
        assert isinstance(result, list)

    def test_chunk_invalid_headers_not_list_raises(self):
        strategy = _make_strategy()
        docs = [_make_doc("# Title\nContent")]
        with pytest.raises(ValueError, match="headers_to_split_on 必须是数组"):
            strategy.chunk(docs, {"headers_to_split_on": "not_a_list"})

    def test_chunk_header_item_not_dict_raises(self):
        strategy = _make_strategy()
        docs = [_make_doc("# Title\nContent")]
        with pytest.raises(ValueError, match="必须是对象"):
            strategy.chunk(docs, {"headers_to_split_on": ["not_a_dict"]})

    def test_chunk_header_missing_symbol_raises(self):
        strategy = _make_strategy()
        docs = [_make_doc("# Title\nContent")]
        with pytest.raises(ValueError, match="symbol"):
            strategy.chunk(docs, {"headers_to_split_on": [{"name": "H1"}]})

    def test_chunk_header_missing_name_raises(self):
        strategy = _make_strategy()
        docs = [_make_doc("# Title\nContent")]
        with pytest.raises(ValueError, match="name"):
            strategy.chunk(docs, {"headers_to_split_on": [{"symbol": "#"}]})

    def test_chunk_multiple_documents(self):
        strategy = _make_strategy()
        docs = [
            _make_doc("# Doc1\nContent1"),
            _make_doc("# Doc2\nContent2"),
        ]
        params = {"headers_to_split_on": [{"symbol": "#", "name": "Header 1"}]}
        result = strategy.chunk(docs, params)
        assert len(result) >= 2

    def test_chunk_include_headers_adds_header_text(self):
        strategy = _make_strategy()
        content = "# Chapter\n\nSome content here.\n"
        docs = [_make_doc(content)]
        params = {
            "headers_to_split_on": [{"symbol": "#", "name": "Header 1"}],
            "include_headers": True,
            "strip_headers": True,
        }
        result = strategy.chunk(docs, params)
        assert len(result) >= 1
        full_text = " ".join(c.content for c in result)
        assert "Chapter" in full_text

    def test_chunk_includes_headers_by_default(self):
        """Markdown 切块默认把标题写回正文，避免只留下被剥掉标题的段落。"""
        strategy = _make_strategy()
        content = "# 第一章 山边小村\n\n二愣子睁大双眼，直望着茅草和烂泥糊成的黑屋子。\n"
        docs = [_make_doc(content)]
        params = {
            "headers_to_split_on": [{"symbol": "#", "name": "Header 1"}],
        }
        result = strategy.chunk(docs, params)
        assert result
        assert result[0].content.startswith("# 第一章 山边小村\n")
        assert "二愣子睁大双眼" in result[0].content

    def test_chunk_include_headers_false_omits_header_text(self):
        strategy = _make_strategy()
        content = "# 第一章 山边小村\n\n正文段落。\n"
        docs = [_make_doc(content)]
        params = {
            "headers_to_split_on": [{"symbol": "#", "name": "Header 1"}],
            "include_headers": False,
            "strip_headers": True,
        }
        result = strategy.chunk(docs, params)
        assert result
        assert not result[0].content.startswith("# 第一章 山边小村")

    def test_chunk_strip_headers_false_keeps_headers(self):
        strategy = _make_strategy()
        content = "# Title\n\nBody text.\n"
        docs = [_make_doc(content)]
        params = {
            "headers_to_split_on": [{"symbol": "#", "name": "Header 1"}],
            "strip_headers": False,
        }
        result = strategy.chunk(docs, params)
        assert isinstance(result, list)

    def test_chunk_strip_headers_string_true(self):
        strategy = _make_strategy()
        docs = [_make_doc(SIMPLE_MARKDOWN)]
        params = {
            "headers_to_split_on": [{"symbol": "#", "name": "Header 1"}],
            "strip_headers": "true",
        }
        result = strategy.chunk(docs, params)
        assert isinstance(result, list)

    def test_chunk_return_each_line_string_true(self):
        strategy = _make_strategy()
        docs = [_make_doc("# Title\nLine1\nLine2")]
        params = {
            "headers_to_split_on": [{"symbol": "#", "name": "Header 1"}],
            "return_each_line": "true",
        }
        result = strategy.chunk(docs, params)
        assert isinstance(result, list)

    def test_chunk_empty_document_returns_result(self):
        strategy = _make_strategy()
        docs = [_make_doc("")]
        params = {"headers_to_split_on": [{"symbol": "#", "name": "Header 1"}]}
        result = strategy.chunk(docs, params)
        assert isinstance(result, list)

    def test_chunk_no_headers_in_content_returns_single_chunk(self):
        strategy = _make_strategy()
        docs = [_make_doc("Just plain text without any headers.")]
        params = {"headers_to_split_on": [{"symbol": "#", "name": "Header 1"}]}
        result = strategy.chunk(docs, params)
        assert len(result) >= 1

    def test_chunk_adds_source_document_index(self):
        strategy = _make_strategy()
        docs = [_make_doc("# H1\nContent"), _make_doc("# H2\nMore")]
        params = {"headers_to_split_on": [{"symbol": "#", "name": "Header 1"}]}
        result = strategy.chunk(docs, params)
        indices = {c.metadata.get("source_document_index") for c in result}
        assert 0 in indices
        assert 1 in indices


class TestLayeredChunkPreprocessMarkdown:
    def test_preprocess_replaces_code_blocks(self):
        from foundation.engine.processing.chunker.strategies.layered_chunk import LayeredChunk

        content = "Text\n```python\n# not a header\ncode\n```\nMore text"
        processed, placeholder_map = LayeredChunk._preprocess_markdown(content)
        assert "# not a header" not in processed
        assert len(placeholder_map) > 0

    def test_preprocess_replaces_math_blocks(self):
        from foundation.engine.processing.chunker.strategies.layered_chunk import LayeredChunk

        content = "Text $$x = y$$ more text"
        processed, placeholder_map = LayeredChunk._preprocess_markdown(content)
        assert "$$x = y$$" not in processed
        assert len(placeholder_map) > 0

    def test_preprocess_replaces_inline_code(self):
        from foundation.engine.processing.chunker.strategies.layered_chunk import LayeredChunk

        content = "Use `some_func()` here"
        processed, placeholder_map = LayeredChunk._preprocess_markdown(content)
        assert "`some_func()`" not in processed

    def test_preprocess_empty_content_returns_unchanged(self):
        from foundation.engine.processing.chunker.strategies.layered_chunk import LayeredChunk

        processed, placeholder_map = LayeredChunk._preprocess_markdown("")
        assert processed == ""
        assert placeholder_map == {}

    def test_preprocess_no_special_blocks_unchanged(self):
        from foundation.engine.processing.chunker.strategies.layered_chunk import LayeredChunk

        content = "# Header\n\nPlain text without code or math."
        processed, placeholder_map = LayeredChunk._preprocess_markdown(content)
        assert "# Header" in processed
        assert placeholder_map == {}


class TestLayeredChunkRestoreContent:
    def test_restore_replaces_placeholder_with_original(self):
        from foundation.engine.processing.chunker.strategies.layered_chunk import LayeredChunk

        placeholder_map = {"__CODE_BLOCK_PLACEHOLDER_0__": "```python\ncode\n```"}
        content = "Before __CODE_BLOCK_PLACEHOLDER_0__ After"
        restored = LayeredChunk._restore_content(content, placeholder_map)
        assert "```python\ncode\n```" in restored

    def test_restore_empty_map_returns_unchanged(self):
        from foundation.engine.processing.chunker.strategies.layered_chunk import LayeredChunk

        content = "Some content"
        restored = LayeredChunk._restore_content(content, {})
        assert restored == content
