"""窗口合并（休眠能力）测试：分组数学 / 多块提示词 / 溯源映射 / schema_version 休眠性。"""

import pytest

from rag_workbench.rag.services.graph.graph_extract_service import GraphExtractService


def _svc(**kw) -> GraphExtractService:
    """最小构造：词表空、无 adapter/cache（不触外部依赖）。"""
    return GraphExtractService(
        llm_config=None,
        template_system="",
        template_user="",
        entity_types=["人物", "组织"],
        relation_types=["任职"],
        **kw,
    )


def _rows(n: int) -> list:
    return [{"id": f"c{i}", "content": f"第{i}段"} for i in range(1, n + 1)]


# ── 分组数学 ────────────────────────────────────────────────

def test_default_one_chunk_per_window():
    svc = _svc()
    ws = svc.build_windows(_rows(5))
    assert len(ws) == 5 and all(len(w) == 1 for w in ws)
    assert ws[0][0]["id"] == "c1"


def test_merge_size6_overlap1():
    svc = _svc(window_size=6, window_overlap=1)
    ws = svc.build_windows(_rows(13))
    # stride=5、窗宽 6：[行1-6] [行6-11] [行11-13]（尾窗允许短）
    assert [len(w) for w in ws] == [6, 6, 3]
    assert ws[0][0]["id"] == "c1" and ws[1][0]["id"] == "c6"  # 重叠 1：上窗尾=下窗头
    assert ws[0][-1]["id"] == ws[1][0]["id"]


def test_merge_no_overlap():
    svc = _svc(window_size=4, window_overlap=0)
    ws = svc.build_windows(_rows(10))
    assert [len(w) for w in ws] == [4, 4, 2]


def test_param_clamping():
    svc = _svc(window_size=99, window_overlap=99)
    assert svc.window_size == 32 and svc.window_overlap == 31
    svc2 = _svc(window_size=0, window_overlap=-3)
    assert svc2.window_size == 1 and svc2.window_overlap == 0


# ── 多块窗口的提示词与溯源 ──────────────────────────────────

def test_render_prompts_marks_each_chunk():
    svc = _svc(window_size=3)
    sys_p, user_p = svc.render_prompts(_rows(3))
    assert "[C1]" in user_p and "[C2]" in user_p and "[C3]" in user_p
    assert "第1段" in user_p and "第3段" in user_p
    ref = svc.chunk_ref_map(_rows(3))
    assert ref == {1: "c1", 2: "c2", 3: "c3"}


# ── schema_version 休眠性（核心安全属性）──────────────────

def test_schema_version_dormant_by_default():
    """默认窗口下哈希与未加窗口键的历史口径字节一致——存量 BuildState 不误判变更。"""
    import hashlib
    import json as _json

    svc = _svc()
    # 历史口径：四键联合哈希（窗口能力上线前的公式）
    legacy = hashlib.sha1(_json.dumps(
        {
            "schema": _json.loads(svc.schema_text()),
            "sys": svc.template_system,
            "user": svc.template_user,
            "model": svc.model_identity,
        },
        ensure_ascii=False, sort_keys=True,
    ).encode("utf-8")).hexdigest()[:12]
    assert svc.schema_version() == legacy


def test_schema_version_changes_with_window_config():
    v1 = _svc().schema_version()
    v6 = _svc(window_size=6, window_overlap=1).schema_version()
    v6o0 = _svc(window_size=6, window_overlap=0).schema_version()
    assert v1 != v6 and v6 != v6o0
