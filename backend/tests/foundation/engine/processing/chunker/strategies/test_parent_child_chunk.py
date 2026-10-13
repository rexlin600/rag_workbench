import pytest


def _make_doc(content, metadata=None):
    from foundation.domains.pipeline.schemas.dto.load_structure_dto import Document
    return Document(content=content, metadata=metadata or {})


def _make_strategy(**kwargs):
    from foundation.engine.processing.chunker.strategies.parent_child_chunk import ParentChildChunk
    config = {"params": kwargs}
    return ParentChildChunk("parent_child", config)


def _split_levels(result):
    parents = [d for d in result if d.metadata.get("chunk_level") == "parent"]
    children = [d for d in result if d.metadata.get("chunk_level") == "child"]
    return parents, children


class TestParentChildRecursive:
    def test_basic_structure(self):
        strategy = _make_strategy(parent_chunk_size=200, child_chunk_size=50, child_chunk_overlap=10)
        docs = [_make_doc("段落内容。" * 100)]
        result = strategy.chunk(docs, {})
        parents, children = _split_levels(result)
        assert len(parents) > 1
        assert len(children) > len(parents)
        # 全部块都有层级标识
        assert len(parents) + len(children) == len(result)

    def test_parent_before_children_order(self):
        strategy = _make_strategy(parent_chunk_size=200, child_chunk_size=50, child_chunk_overlap=0)
        docs = [_make_doc("内容句子。" * 100)]
        result = strategy.chunk(docs, {})
        current_parent = None
        for doc in result:
            if doc.metadata["chunk_level"] == "parent":
                current_parent = doc.metadata["local_id"]
            else:
                # 子块必须紧随其父块之后
                assert doc.metadata["parent_local_id"] == current_parent

    def test_child_within_parent(self):
        """子块内容必须是父块的子串（child ⊆ parent，citation 友好）"""
        strategy = _make_strategy(parent_chunk_size=300, child_chunk_size=80, child_chunk_overlap=16)
        docs = [_make_doc("法律条文内容句子，包含多个标点。" * 60)]
        result = strategy.chunk(docs, {})
        parent_map = {
            d.metadata["local_id"]: d.content
            for d in result if d.metadata["chunk_level"] == "parent"
        }
        for doc in result:
            if doc.metadata["chunk_level"] == "child":
                assert doc.content in parent_map[doc.metadata["parent_local_id"]]

    def test_child_offset_matches_parent_position(self):
        """child_start/child_end 必须精确指向子块正文在父块全文中的位置，
        供检索阶段父块窗口截取直接使用（不再依赖事后字符串查找）。"""
        strategy = _make_strategy(parent_chunk_size=300, child_chunk_size=80, child_chunk_overlap=16)
        docs = [_make_doc("法律条文内容句子，包含多个标点。" * 60)]
        result = strategy.chunk(docs, {})
        parent_map = {
            d.metadata["local_id"]: d.content
            for d in result if d.metadata["chunk_level"] == "parent"
        }
        for doc in result:
            if doc.metadata["chunk_level"] != "child":
                continue
            parent_content = parent_map[doc.metadata["parent_local_id"]]
            start = doc.metadata["child_start"]
            end = doc.metadata["child_end"]
            assert parent_content[start:end] == doc.content

    def test_empty_document_returns_empty(self):
        strategy = _make_strategy()
        assert strategy.chunk([_make_doc("")], {}) == []
        assert strategy.chunk([_make_doc("   \n  ")], {}) == []

    def test_small_doc_single_parent_single_child(self):
        strategy = _make_strategy(parent_chunk_size=2048, child_chunk_size=512)
        result = strategy.chunk([_make_doc("短文档内容。")], {})
        parents, children = _split_levels(result)
        assert len(parents) == 1
        assert len(children) == 1
        assert children[0].content == parents[0].content

    def test_local_ids_unique_across_documents(self):
        strategy = _make_strategy(parent_chunk_size=200, child_chunk_size=50, child_chunk_overlap=10)
        docs = [_make_doc("文档一内容。" * 80), _make_doc("文档二内容。" * 80)]
        result = strategy.chunk(docs, {})
        parents, _ = _split_levels(result)
        local_ids = [p.metadata["local_id"] for p in parents]
        assert len(local_ids) == len(set(local_ids))


class TestParentChildSeparator:
    LAW_TEXT = (
        "中华人民共和国某某法\n"
        "第一条 为了规范某某行为，制定本法。\n"
        "第二条 本法适用于中华人民共和国境内的某某活动。" + "适用范围的补充说明。" * 10 + "\n"
        "第三条 国家坚持某某原则。\n"
    )

    def test_law_article_boundaries(self):
        strategy = _make_strategy(
            parent_mode="separator",
            parent_separators=["第[一二三四五六七八九十百千零0-9]+条"],
            is_separator_regex=True,
            parent_chunk_size=2048,
            child_chunk_size=64,
            child_chunk_overlap=8,
        )
        result = strategy.chunk([_make_doc(self.LAW_TEXT)], {})
        parents, _ = _split_levels(result)
        # 导语 + 三条法条
        assert len(parents) == 4
        assert parents[1].content.startswith("第一条")
        assert parents[2].content.startswith("第二条")
        assert parents[3].content.startswith("第三条")

    def test_separator_string_param_wrapped_as_list(self):
        """前端 input 控件传单个字符串时自动包装为列表"""
        strategy = _make_strategy(
            parent_mode="separator",
            parent_separators="第[一二三四五六七八九十百千零0-9]+条",
            is_separator_regex=True,
            parent_chunk_size=2048,
            child_chunk_size=64,
            child_chunk_overlap=8,
        )
        result = strategy.chunk([_make_doc(self.LAW_TEXT)], {})
        parents, _ = _split_levels(result)
        assert len(parents) == 4

    def test_oversize_structural_parent_falls_back(self):
        """超长法条（> 1.5 × parent_chunk_size）回退递归二分"""
        long_text = "第一条 " + "超长条文内容句子。" * 100
        strategy = _make_strategy(
            parent_mode="separator",
            parent_separators=["第[一二三四五六七八九十百千零0-9]+条"],
            is_separator_regex=True,
            parent_chunk_size=200,
            child_chunk_size=50,
            child_chunk_overlap=10,
        )
        result = strategy.chunk([_make_doc(long_text)], {})
        parents, _ = _split_levels(result)
        assert len(parents) > 1
        assert all(len(p.content) <= 300 for p in parents)

    def test_invalid_regex_raises(self):
        strategy = _make_strategy(
            parent_mode="separator",
            parent_separators=["第[条"],
            is_separator_regex=True,
            child_chunk_size=64,
            child_chunk_overlap=8,
        )
        with pytest.raises(ValueError, match="正则"):
            strategy.chunk([_make_doc("第一条 内容")], {})


class TestParentChildMarkdownHeader:
    MD_TEXT = (
        "# 操作手册\n前言内容。\n"
        "## 安装步骤\n第一步下载安装包。第二步运行安装程序。\n"
        "## 卸载步骤\n打开控制面板执行卸载。\n"
    )

    def test_header_boundaries_with_prefix(self):
        strategy = _make_strategy(
            parent_mode="markdown_header",
            headers_to_split_on=[
                {"symbol": "#", "name": "Header 1"},
                {"symbol": "##", "name": "Header 2"},
            ],
            parent_chunk_size=2048,
            child_chunk_size=64,
            child_chunk_overlap=8,
        )
        result = strategy.chunk([_make_doc(self.MD_TEXT)], {})
        parents, _ = _split_levels(result)
        assert len(parents) == 3
        # 标题路径前置到父块内容
        assert parents[1].content.startswith("# 操作手册\n## 安装步骤")

    def test_invalid_headers_raise(self):
        strategy = _make_strategy(
            parent_mode="markdown_header",
            headers_to_split_on=[{"symbol": "##"}],  # 缺 name
            child_chunk_size=64,
            child_chunk_overlap=8,
        )
        with pytest.raises(ValueError, match="name"):
            strategy.chunk([_make_doc(self.MD_TEXT)], {})


class TestParamValidation:
    def test_child_must_be_smaller_than_parent(self):
        strategy = _make_strategy(parent_chunk_size=512, child_chunk_size=512)
        with pytest.raises(ValueError, match="child_chunk_size"):
            strategy.chunk([_make_doc("内容")], {})

    def test_invalid_parent_mode(self):
        strategy = _make_strategy(parent_mode="unknown")
        with pytest.raises(ValueError, match="parent_mode"):
            strategy.chunk([_make_doc("内容")], {})

    def test_string_numbers_converted(self):
        strategy = _make_strategy(parent_chunk_size="300", child_chunk_size="60", child_chunk_overlap="10")
        result = strategy.chunk([_make_doc("内容句子。" * 100)], {})
        assert len(result) > 0

    def test_overlap_must_be_less_than_size(self):
        strategy = _make_strategy(parent_chunk_size=300, child_chunk_size=60, child_chunk_overlap=60)
        with pytest.raises(ValueError, match="child_chunk_overlap"):
            strategy.chunk([_make_doc("内容")], {})


class TestTailMerge:
    def test_tiny_tail_merged_into_previous_child(self):
        from foundation.engine.processing.chunker.strategies.parent_child_chunk import ParentChildChunk
        merged = ParentChildChunk._merge_with_overlap("ABCDEF", "EF尾巴")
        assert merged == "ABCDEF尾巴"

    def test_merge_without_overlap(self):
        from foundation.engine.processing.chunker.strategies.parent_child_chunk import ParentChildChunk
        assert ParentChildChunk._merge_with_overlap("ABC", "XYZ") == "ABCXYZ"


class TestFactoryRegistration:
    def test_parent_child_registered(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        assert ChunkStrategyFactory.is_registered("parent_child")
        instance = ChunkStrategyFactory.create("parent_child", {"params": {}})
        assert instance.strategy_code == "parent_child"


class TestHeadingFromSegment:
    def test_novel_chapter_keeps_full_title_line(self):
        from foundation.engine.processing.chunker.strategies.parent_child_chunk import (
            _heading_from_segment,
        )

        heading, body = _heading_from_segment("第一章", " 山边小村\n二愣子睁大双眼")
        assert heading == "第一章 山边小村\n"
        assert body == "二愣子睁大双眼"

    def test_law_article_keeps_raw_prefix(self):
        from foundation.engine.processing.chunker.strategies.parent_child_chunk import (
            _heading_from_segment,
        )

        heading, body = _heading_from_segment("第一条", " 为了规范某某行为，制定本法。\n后文")
        assert heading == "第一条"
        assert body.startswith(" 为了规范")

    def test_markdown_path_preserved(self):
        from foundation.engine.processing.chunker.strategies.parent_child_chunk import (
            _heading_from_segment,
        )

        heading, body = _heading_from_segment("# 操作手册\n## 安装步骤\n", "第一步下载")
        assert heading == "# 操作手册\n## 安装步骤\n"
        assert body == "第一步下载"


class TestSmartMergeAndContextInjection:
    def test_head_merge_prevents_isolated_header(self):
        # 模拟：标题 + 长正文。标题很短，本会被 RCTS 分离。
        strategy = _make_strategy(
            parent_mode="separator",
            parent_separators=["第[一二三]章"],
            child_chunk_size=100,
            child_chunk_overlap=10,
        )
        text = "第一章\n\n" + "正文内容很长很长很长很长很长很长很长很长很长很长很长很长"
        result = strategy.chunk([_make_doc(text)], {})
        _, children = _split_levels(result)

        # 应该发生了合并，第一块同时包含标题和部分正文
        assert "第一章" in children[0].content
        assert "正文内容" in children[0].content

    def test_markdown_context_injection(self):
        strategy = _make_strategy(
            parent_mode="markdown_header",
            headers_to_split_on=[{"symbol": "#", "name": "H1"}],
            child_chunk_size=100,
        )
        text = "# 标题\n" + "段落一内容。" * 20
        result = strategy.chunk([_make_doc(text)], {})
        _, children = _split_levels(result)

        # 每个子块都应该带上前缀
        assert len(children) > 1
        for c in children:
            assert c.content.startswith("# 标题\n")

    def test_separator_context_injection(self):
        strategy = _make_strategy(
            parent_mode="separator",
            parent_separators=["第[一二三]章"],
            child_chunk_size=100,
        )
        text = "第一章\n" + "正文内容很长。" * 50
        result = strategy.chunk([_make_doc(text)], {})
        _, children = _split_levels(result)

        assert len(children) > 1
        for c in children:
            assert c.content.startswith("第一章")

    def test_novel_chapter_title_on_all_children(self):
        """父块标题「第一章 山边小村」必须出现在每个子块开头，其后才是正文。"""
        strategy = _make_strategy(
            parent_mode="separator",
            parent_separators=["第[一二三四五六七八九十百千零0-9]+章"],
            is_separator_regex=True,
            parent_chunk_size=8000,
            child_chunk_size=100,
            child_chunk_overlap=10,
        )
        text = "第一章 山边小村\n" + "二愣子睁大双眼，直望着茅草和烂泥糊成的黑屋子。" * 40
        result = strategy.chunk([_make_doc(text)], {})
        parents, children = _split_levels(result)

        assert parents
        assert parents[0].content.startswith("第一章 山边小村\n")
        assert len(children) > 1
        for child in children:
            assert child.content.startswith("第一章 山边小村\n")
            body = child.content[len("第一章 山边小村\n") :]
            assert body
            assert not body.startswith("第一章")

    def test_oversize_chapter_keeps_title_on_fragments(self):
        """超长章节回退二分后，每个父块/子块仍以完整章名开头。"""
        strategy = _make_strategy(
            parent_mode="separator",
            parent_separators=["第[一二三四五六七八九十百千零0-9]+章"],
            is_separator_regex=True,
            parent_chunk_size=200,
            child_chunk_size=80,
            child_chunk_overlap=10,
        )
        text = "第一章 山边小村\n" + "二愣子睁大双眼望着黑屋子。" * 80
        result = strategy.chunk([_make_doc(text)], {})
        parents, children = _split_levels(result)

        assert len(parents) > 1
        for parent in parents:
            assert parent.content.startswith("第一章 山边小村\n")
        assert children
        for child in children:
            assert child.content.startswith("第一章 山边小村\n")

