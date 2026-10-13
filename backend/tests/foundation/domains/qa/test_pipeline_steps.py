"""执行链路注册表契约测试：计划 / 发射方 / 拓扑三处与注册表强制同步。

新增检索路（如 GraphRAG local / global）时若只改了发射方而漏登记注册表、
或只在拓扑图加节点而计划/事件没跟上，这里会立刻变红。
"""
import ast
from pathlib import Path
from types import SimpleNamespace

from foundation.domains.qa.flow_layout import (
    GROUP_DEFS,
    NODE_META,
    RECALL_CHAIN,
)
from foundation.domains.qa.pipeline_steps import (
    EXECUTION_STEP_IDS,
    STEP_BY_ID,
    STEPS,
    PipelineTraceRecorder,
    build_pipeline_plan,
)
from foundation.domains.qa.schemas.retrieval_mode import MODE_PATH_SETS

_SOURCES = [
    Path(__file__).parents[4] / "foundation" / "domains" / "qa" / "services" / "chat" / "qa_service.py",
    Path(__file__).parents[4] / "foundation" / "domains" / "qa" / "services" / "retrieval" / "search_service.py",
]


def _recorder_step_literals(source: str) -> set[str]:
    """AST 提取 recorder.start("…") / recorder.end("…") 的字面步骤 id。"""
    ids: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if node.func.attr not in {"start", "end"}:
            continue
        receiver = ast.unparse(node.func.value)
        if "recorder" not in receiver:
            continue
        if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            ids.add(node.args[0].value)
    return ids


def test_emitted_step_ids_are_registered():
    """发射方调用的步骤 id 必须都在注册表执行步骤中（防拼写漂移 / 未登记）。"""
    emitted: set[str] = set()
    for path in _SOURCES:
        assert path.exists(), f"发射方源码缺失：{path}"
        emitted |= _recorder_step_literals(path.read_text(encoding="utf-8"))
    assert emitted, "未扫描到任何 recorder.start/end 调用，扫描器可能失效"
    unknown = emitted - set(EXECUTION_STEP_IDS)
    assert not unknown, f"发射了未注册的步骤：{unknown}（请在 pipeline_steps.STEPS 登记）"


def _resolved(**retrieval_flags):
    retrieval = SimpleNamespace(**retrieval_flags)
    return SimpleNamespace(retrieval_config=retrieval, rerank_model=object())


def test_plan_builder_only_lists_execution_steps_in_registry_order():
    resolved = _resolved(
        enable_graph_retrieve=True,
        enable_hybrid_search=True,
        enable_rerank=True,
        query_decompose=SimpleNamespace(enabled=True),
    )
    plan_ids = [step["id"] for step in build_pipeline_plan(resolved)]
    # 计划顺序 = 注册表顺序；rerank 已配置模型故在列
    assert plan_ids == [spec.id for spec in STEPS if not spec.topology_only]
    # topology_only 步骤（如父块注入 / Web 搜索）不得进入计划：
    # 执行链尚未接线，播报即虚假广告
    for banned in ("inject_parent", "web_search_retrieve", "preload_memory", "early_return"):
        assert banned not in plan_ids


def test_plan_builder_drops_disabled_optional_steps():
    resolved = _resolved(
        enable_graph_retrieve=False,
        enable_hybrid_search=False,
        enable_rerank=False,
    )
    plan_ids = [step["id"] for step in build_pipeline_plan(resolved)]
    assert "graph_retrieve" not in plan_ids
    assert "bm25_retrieve" not in plan_ids
    assert "merge_results" not in plan_ids
    assert "rerank" not in plan_ids
    # 主链保底步骤始终在计划内
    for required in ("resolve_config", "classify_intent", "rewrite_query",
                     "vector_retrieve", "top_k_filter", "context_injection", "answer_generation"):
        assert required in plan_ids


def test_plan_builder_drops_rerank_without_model():
    resolved = SimpleNamespace(
        retrieval_config=SimpleNamespace(enable_rerank=True),
        rerank_model=None,
    )
    assert "rerank" not in [step["id"] for step in build_pipeline_plan(resolved)]


def test_topology_metadata_derives_from_registry():
    """拓扑 NODE_META 由注册表派生：标签/配色漂移在导入时即消除。"""
    assert set(NODE_META) == set(STEP_BY_ID)
    for sid, spec in STEP_BY_ID.items():
        assert NODE_META[sid] == {"label": spec.label, "type": spec.kind}, sid
    # 布局引用的节点 id 必须在注册表内（改名漏改会 KeyError/漏渲染）
    grid_ids = {
        nid
        for _gid, *_rest in GROUP_DEFS
        for row in _rest[-1]
        for nid in row
        if nid
    }
    assert grid_ids <= set(STEP_BY_ID)
    assert set(RECALL_CHAIN) <= set(STEP_BY_ID)
    assert "answer_generation" in STEP_BY_ID and "complete" not in STEP_BY_ID


def _graph_state(retrieval: dict, fast_llm: dict) -> dict[str, bool]:
    """flow 下线前的纯函数内联版（R2 决策 #12：编排图 API 已删除）。

    仅保留注册表覆盖断言所需的活跃节点键；adaptive_routing 是边标签用的
    伪状态，不是节点。
    """
    enabled = bool
    mode_paths = MODE_PATH_SETS.get((retrieval.get("retrieval_mode") or "").strip())
    active = {
        "resolve_config": True,
        "classify_intent": True,
        "early_return": enabled((retrieval.get("adaptive_routing") or {}).get("enabled")),
        "preload_memory": enabled((fast_llm.get("memory") or {}).get("enabled")),
        "rewrite_query": enabled((retrieval.get("rewrite_scene") or {}).get("enabled")),
        "vector_retrieve": True,
        "bm25_retrieve": enabled(retrieval.get("enable_hybrid_search")),
        "graph_retrieve": enabled(retrieval.get("enable_graph_retrieve")),
        "graph_global": False,
        "merge_results": True,
        "rerank": enabled(retrieval.get("enable_rerank")) and bool(retrieval.get("rerank_model_id")),
        "top_k_filter": True,
        "inject_parent": enabled(retrieval.get("enable_parent_context")),
        "web_search_retrieve": enabled((retrieval.get("web_search_fallback") or {}).get("enabled")),
        "answer_generation": True,
        "session_summary": False,
        "memory_extract": False,
        "adaptive_routing": enabled((retrieval.get("adaptive_routing") or {}).get("enabled")),
    }
    if mode_paths is not None:
        active["bm25_retrieve"] = "sparse" in mode_paths
        active["graph_retrieve"] = "graph_local" in mode_paths
        active["graph_global"] = "graph_global" in mode_paths
    return active


def test_graph_state_keys_covered_by_registry():
    active = _graph_state({}, {})
    # adaptive_routing 是边标签用的伪状态，不是节点
    assert set(active) - {"adaptive_routing"} <= set(STEP_BY_ID)


async def test_recorder_records_status_timing_and_data():
    forwarded: list[tuple[str, str, str | None]] = []

    async def cb(phase: str, status: str, detail: str | None = None) -> None:
        forwarded.append((phase, status, detail))

    recorder = PipelineTraceRecorder(progress_callback=cb)
    await recorder.start("graph_retrieve", "正在执行图检索")
    await recorder.end(
        "graph_retrieve",
        status="error",
        detail="图检索失败，已跳过（fail-open）",
        data={"status": "error", "hops": 2},
    )
    # end 先于 start 的降级路径只发 end：记录器自动补建，不崩溃
    await recorder.end("vector_retrieve", "向量检索完成")

    steps = recorder.steps()
    by_node = {s["node"]: s for s in steps}
    assert by_node["graph_retrieve"]["status"] == "error"
    assert by_node["graph_retrieve"]["data"]["hops"] == 2
    assert by_node["graph_retrieve"]["elapsed_ms"] >= 0
    assert by_node["vector_retrieve"]["status"] == "ok"
    assert [s["node"] for s in steps] == ["graph_retrieve", "vector_retrieve"]
    # 标签来自注册表
    assert by_node["graph_retrieve"]["label"] == "图检索"
    # SSE 状态词汇：ok → end；error 原样透出
    assert ("graph_retrieve", "start", "正在执行图检索") in forwarded
    assert ("graph_retrieve", "error", "图检索失败，已跳过（fail-open）") in forwarded


async def test_recorder_emit_plan_forwards_json_payload():
    forwarded: list[tuple[str, str, str | None]] = []

    async def cb(phase: str, status: str, detail: str | None = None) -> None:
        forwarded.append((phase, status, detail))

    recorder = PipelineTraceRecorder(progress_callback=cb)
    await recorder.emit_plan([{"id": "rewrite_query", "label": "规划检索", "optional": False}])
    phase, status, detail = forwarded[-1]
    assert (phase, status) == ("pipeline_plan", "plan")
    assert '"rewrite_query"' in (detail or "")
