"""动态语义边类型净化测试（MS GraphRAG 风格：关系名 → Neo4j 边类型）。"""

import pytest

from foundation.engine.provider.graph.base import sanitize_relation_edge_type


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("任职", "任职"),               # CJK 原样保留（upper 恒等）
        ("works at", "WORKS_AT"),      # 空格 → 下划线 + 大写
        ("author-of", "AUTHOR_OF"),    # 连字符 → 下划线
        ("  Author  ", "AUTHOR"),
        ("合作/供应", "合作_供应"),      # 斜杠折叠
        ("a`b)c", "A_B_C"),            # Neo4j 非法字符清除（无注入面）
        ("___", "RELATED"),            # 仅分隔符 → 落 RELATED
        ("", "RELATED"),
        (None, "RELATED"),
    ],
)
def test_sanitize_relation_edge_type(raw, expected):
    assert sanitize_relation_edge_type(raw) == expected


def test_sanitize_length_cap():
    out = sanitize_relation_edge_type("类" * 300)
    assert len(out) <= 128


def test_sanitize_strips_leading_trailing_separators():
    assert sanitize_relation_edge_type("--part of--") == "PART_OF"
