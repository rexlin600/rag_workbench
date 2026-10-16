import pytest


class TestChunkStrategyFactory:
    def setup_method(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        ChunkStrategyFactory._strategy_registry = None

    def test_is_registered_simple(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        assert ChunkStrategyFactory.is_registered("simple") is True

    def test_is_registered_layered(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        assert ChunkStrategyFactory.is_registered("layered") is True

    def test_is_registered_no_chunk(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        assert ChunkStrategyFactory.is_registered("no_chunk") is True

    def test_is_registered_semantic(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        assert ChunkStrategyFactory.is_registered("semantic") is True

    def test_is_registered_record(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        assert ChunkStrategyFactory.is_registered("record") is True

    def test_is_registered_unknown_false(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        assert ChunkStrategyFactory.is_registered("unknown_xyz") is False

    def test_create_simple_returns_instance(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        from foundation.engine.processing.chunker.strategies.simple_chunk import SimpleChunk
        strategy = ChunkStrategyFactory.create("simple", {"params": {}})
        assert isinstance(strategy, SimpleChunk)

    def test_create_no_chunk_returns_instance(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        from foundation.engine.processing.chunker.strategies.no_chunk import NoChunk
        strategy = ChunkStrategyFactory.create("no_chunk")
        assert isinstance(strategy, NoChunk)

    def test_create_record_returns_instance(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        from foundation.engine.processing.chunker.strategies.record_chunk import RecordChunk
        strategy = ChunkStrategyFactory.create("record")
        assert isinstance(strategy, RecordChunk)

    def test_create_unknown_raises(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        with pytest.raises(ValueError, match="未找到切块策略"):
            ChunkStrategyFactory.create("nonexistent_strategy")


class TestChunkStrategyFactoryCatalog:
    """阶段 2 · 目录表退役：代码目录元数据（原 kb_chunking_strategies 种子
    4 行迁移 + layered / no_chunk 补默认，共 6 码全覆盖）"""

    def setup_method(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        ChunkStrategyFactory._strategy_registry = None

    def test_catalog_covers_all_registered_codes(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        codes = {entry["code"] for entry in ChunkStrategyFactory.catalog()}
        assert codes == {
            "simple", "layered", "no_chunk", "semantic", "parent_child", "record",
        }

    def test_catalog_entry_shape(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        entry = next(e for e in ChunkStrategyFactory.catalog() if e["code"] == "simple")
        assert entry["display_name"] == "递归切块"
        assert entry["class_path"] == "langchain_text_splitters.RecursiveCharacterTextSplitter"
        param_names = [p["name"] for p in entry["parameters"]]
        assert {"chunk_size", "chunk_overlap", "merge_chunks"} <= set(param_names)

    def test_display_names(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        assert ChunkStrategyFactory.display_name("parent_child") == "父子切块"
        assert ChunkStrategyFactory.display_name("record") == "按记录切分"
        # 原表缺行、目录补默认的两码
        assert ChunkStrategyFactory.display_name("layered") == "层级切块"
        assert ChunkStrategyFactory.display_name("no_chunk") == "不切块"
        assert ChunkStrategyFactory.display_name("nope") is None

    def test_default_parameters_match_seed_rows(self):
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        assert ChunkStrategyFactory.default_parameters("simple") == {
            "chunk_size": 1000,
            "chunk_overlap": 200,
            "is_separator_regex": False,
            "merge_chunks": True,
        }
        assert ChunkStrategyFactory.default_parameters("parent_child") == {
            "parent_mode": "recursive",
            "parent_chunk_size": 2048,
            "parent_chunk_overlap": 0,
            "child_chunk_size": 512,
            "child_chunk_overlap": 64,
            "parent_separators": "",
            "is_separator_regex": True,
            "headers_to_split_on": [
                {"name": "Header 1", "symbol": "#"},
                {"name": "Header 2", "symbol": "##"},
                {"name": "Header 3", "symbol": "###"},
            ],
            "parent_vector_mode": "mean",
        }

    def test_default_parameters_cover_former_missing_rows(self):
        """layered / no_chunk：原目录表查表返回 None 直接崩，代码目录兜底"""
        from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
        layered = ChunkStrategyFactory.default_parameters("layered")
        assert layered["headers_to_split_on"][0] == {"name": "Header 1", "symbol": "#"}
        assert layered["strip_headers"] is True
        assert ChunkStrategyFactory.default_parameters("no_chunk") == {}
        assert ChunkStrategyFactory.default_parameters("record") == {}
        assert ChunkStrategyFactory.default_parameters("nope") == {}
