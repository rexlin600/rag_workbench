"""graph_store 配置归一化：旧值 memory 不再是合法后端，读入即归一化为 neo4j。"""
from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import RetrievalConfig


def test_graph_store_default_is_neo4j():
    assert RetrievalConfig().graph_store == "neo4j"


def test_graph_store_legacy_memory_normalized():
    rc = RetrievalConfig(graph_store="memory")
    assert rc.graph_store == "neo4j"


def test_graph_store_explicit_neo4j_kept():
    assert RetrievalConfig(graph_store="neo4j").graph_store == "neo4j"
