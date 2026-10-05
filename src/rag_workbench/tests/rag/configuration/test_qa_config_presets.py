"""检索预设（preset）注册表单测：幻觉敏感 preset 默认 mix 的产品化契约。"""
from rag_workbench.rag.services.configuration.qa_config_presets import (
    BUILTIN_RETRIEVAL_PRESETS,
    list_retrieval_presets,
)
from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import (
    RetrievalConfig,
)


def _preset_by_key(key: str):
    return next(p for p in BUILTIN_RETRIEVAL_PRESETS if p["key"] == key)


def test_hallucination_sensitive_preset_defaults_to_mix():
    """幻觉敏感 preset：检索模式 mix + 图检索开启 + mix 图块席位守门值。"""
    preset = _preset_by_key("hallucination_sensitive")
    patch = preset["retrieval_config"]
    assert patch["retrieval_mode"] == "mix"
    assert patch["enable_graph_retrieve"] is True
    assert patch["graph_mix_inject_quota"] == 8
    # n=38 定论依据必须写进场景说明（产品化可解释性）
    assert "+0.097" in preset["description"]


def test_balanced_default_preset_is_hybrid():
    """通用默认 preset：hybrid（v2 基线口径）。"""
    preset = _preset_by_key("balanced_default")
    assert preset["retrieval_config"]["retrieval_mode"] == "hybrid"
    assert preset["retrieval_config"]["enable_graph_retrieve"] is False


def test_every_preset_patch_merges_into_legal_config():
    """每个 preset 补丁可整体并入 RetrievalConfig 且通过校验（extra=forbid）。"""
    for preset in BUILTIN_RETRIEVAL_PRESETS:
        merged = RetrievalConfig(**preset["retrieval_config"])
        assert merged.retrieval_mode == preset["retrieval_config"]["retrieval_mode"]


def test_list_presets_registry_self_check():
    """注册表自检：非法字段键直接抛错（防止 preset 与 DTO 漂移）。"""
    presets = list_retrieval_presets()
    assert len(presets) == len(BUILTIN_RETRIEVAL_PRESETS)
    assert all({"key", "label", "description", "retrieval_config"} <= set(p) for p in presets)
