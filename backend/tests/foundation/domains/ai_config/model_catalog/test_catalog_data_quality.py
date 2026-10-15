"""目录数据质量门槛：无出处不合入、结构缺项拦截、覆盖率棘轮。

依据口径见 ``foundation/engine/provider/data/README.md``「目录维护」：
厂商官方文档为核心依据（条目 ``source`` 逐条指向核对出处）、models.dev
等聚合目录仅作完整性对照。本测试直接读内置 JSON 目录、不经过任何服务层
——数据质量是文件本身的属性，与读取方无关。

口径与 ``CatalogSyncService.sync_catalog`` 的入库范围一致：有 ``id`` 且
未标 ``deprecated`` 的条目（纯通配家族条目与弃用条目不入库，不设门槛）。

覆盖率棘轮基线（2026-10 厂商文档重核 + CNY 原币入目录后测得）：
278 条 / cost 236（含 CNY 原币 39 条）/ context_window 253。
删除条目或丢失字段会跌破基线被拦截；重核补齐数据后应显式上调基线，
基线只升不降。
"""

from __future__ import annotations

import json
from pathlib import Path

from foundation.engine.provider.catalog_service import normalize_model_type

DATA_DIR = (
    Path(__file__).resolve().parents[5]
    / "foundation"
    / "engine"
    / "provider"
    / "data"
)

# 覆盖率棘轮基线：只升不降，上调须伴随数据补齐一并提交
BASELINE_ENTRIES = 278
BASELINE_COST_COVERED = 236
BASELINE_CONTEXT_WINDOW_COVERED = 253


def _catalog_entries() -> list[tuple[str, dict]]:
    """(provider, entry) 列表，范围与同步入库口径一致。"""
    doc = json.loads((DATA_DIR / "models.generated.json").read_text(encoding="utf-8"))
    return [
        (provider, entry)
        for provider, entries in doc.get("providers", {}).items()
        for entry in entries
        if entry.get("id") and not entry.get("deprecated")
    ]


def test_source_provenance_required():
    """每条目录条目必须携带官方文档出处（无出处不合入）。"""
    missing = [
        f"{provider}/{entry['id']}"
        for provider, entry in _catalog_entries()
        if not str(entry.get("source") or "").strip().startswith("https://")
    ]
    assert not missing, f"缺 source 出处的条目: {missing[:10]}"


def test_model_key_unique():
    """provider/model_id 全局唯一（重复会使同步合并时静默覆盖）。"""
    keys = [f"{provider}/{entry['id'].strip()}" for provider, entry in _catalog_entries()]
    dupes = {k for k in keys if keys.count(k) > 1}
    assert not dupes, f"model_key 重复: {sorted(dupes)}"


def test_type_normalizable():
    """type 必须能归一到受支持的目录类型（无法识别 = 同步落库时置 chat 兜底）。"""
    bad = [
        f"{provider}/{entry['id']}: {entry.get('type')!r}"
        for provider, entry in _catalog_entries()
        if not normalize_model_type(entry.get("type") or "chat")
    ]
    assert not bad, f"type 无法归一的条目: {bad[:10]}"


def test_embedding_must_declare_dimension():
    """嵌入模型必须声明 dimension 或 dimensions（级联预填向量维度的唯一来源）。"""
    missing = []
    for provider, entry in _catalog_entries():
        if normalize_model_type(entry.get("type") or "chat") != "embedding":
            continue
        has_single = isinstance(entry.get("dimension"), int) and entry["dimension"] > 0
        dims = entry.get("dimensions") or []
        has_list = bool(dims) and all(
            isinstance(d, int) and d > 0 for d in dims
        )
        if not (has_single or has_list):
            missing.append(f"{provider}/{entry['id']}")
    assert not missing, f"缺维度的嵌入条目: {missing[:10]}"


def test_cost_shape_and_unit_convention():
    """价格口径：/1M 原币直值；双侧齐全，双零=免费放行，疑似 per-token 拦截。

    currency 缺省 USD；显式标注只允许 CNY（厂商刊例原币，元/百万 tokens）。
    """
    bad = []
    for provider, entry in _catalog_entries():
        cost = entry.get("cost")
        if not cost:
            continue
        currency = str(cost.get("currency") or "USD").upper()
        if currency not in ("USD", "CNY"):
            bad.append(f"{provider}/{entry['id']}: 非法货币标注 {currency!r}")
            continue
        try:
            unit_in, unit_out = float(cost["input"]), float(cost["output"])
        except (KeyError, TypeError, ValueError):
            bad.append(f"{provider}/{entry['id']}: input/output 缺失或非数值")
            continue
        if unit_in == 0 and unit_out == 0:
            continue  # 免费模型
        if max(abs(unit_in), abs(unit_out)) < 0.001:
            bad.append(
                f"{provider}/{entry['id']}: {unit_in}/{unit_out} 疑似 per-token 口径"
            )
    assert not bad, f"价格口径异常: {bad[:10]}"


def test_coverage_ratchet():
    """覆盖率不得跌破基线（条目数 / 价格 / 上下文窗口）。"""
    entries = _catalog_entries()
    cost_covered = sum(
        1 for _, entry in entries if (entry.get("cost") or {}).get("input") is not None
    )
    window_covered = sum(1 for _, entry in entries if entry.get("context_window"))
    assert len(entries) >= BASELINE_ENTRIES, (
        f"条目数 {len(entries)} < 基线 {BASELINE_ENTRIES}（若为合法下线，"
        "请显式下调基线并在提交说明中记录依据）"
    )
    assert cost_covered >= BASELINE_COST_COVERED, (
        f"cost 覆盖 {cost_covered} < 基线 {BASELINE_COST_COVERED}"
    )
    assert window_covered >= BASELINE_CONTEXT_WINDOW_COVERED, (
        f"context_window 覆盖 {window_covered} < 基线 {BASELINE_CONTEXT_WINDOW_COVERED}"
    )
