"""抽取词表加载器（G1 收口：扁平词表）。

- `load_ontology_terms()`：解析 `ontology.yaml` 顶层 `entity_types` / `relation_types`，
  返回词条对象（label + description/examples/source_hint/target_hint）。
- `load_ontology_defaults()`：仅返回 label 列表（兼容既有 `graph-schema-defaults` 接口）。

定位：本文件只是「DB 词表为空/不可用时的代码兜底」；运行时事实源是 graph_schema_type。
"""
from __future__ import annotations

import copy
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

logger = logging.getLogger(__name__)

ONTOLOGY_PATH = Path(__file__).with_name("ontology.yaml")

# ontology.yaml 不可用时的内置兜底（与文件保持一致）
_FALLBACK: Dict[str, List[Dict[str, Any]]] = {
    "entity_types": [
        {"label": "人物", "description": "自然人、虚构角色、以姓名或角色被提及的人", "examples": []},
        {"label": "组织", "description": "公司、政府机构、部门、团体、势力", "examples": []},
        {"label": "地点", "description": "地理区域、场所、建筑、行政区", "examples": []},
        {"label": "事件", "description": "会议、活动、事故、交易、沟通、时段", "examples": []},
        {"label": "物品", "description": "文档、法规、软件、产品、资金、器物（主兜底类）", "examples": []},
        {"label": "概念", "description": "术语、方法、指标、抽象概念", "examples": []},
        {"label": "其他", "description": "以上都不属于时的兜底，禁止因无法归类而丢弃", "examples": []},
        {"label": "时期", "description": "有跨度、可复用的时间段，仅经关系挂载", "examples": []},
    ],
    "relation_types": [
        {"label": "任职", "description": "人物在组织中担任职务", "source_hint": ["人物"], "target_hint": ["组织"]},
        {"label": "参与", "description": "参与某事件", "source_hint": ["人物", "组织"], "target_hint": ["事件"]},
        {"label": "位于", "description": "实体所处地点", "source_hint": ["组织", "物品", "事件"], "target_hint": ["地点"]},
        {"label": "属于", "description": "从属与包含", "source_hint": ["物品", "组织", "事件"], "target_hint": ["物品", "组织"]},
        {"label": "拥有", "description": "持有或拥有某物", "source_hint": ["人物", "组织"], "target_hint": ["物品"]},
        {"label": "发布", "description": "发布文件、政策或产品", "source_hint": ["组织"], "target_hint": ["物品"]},
        {"label": "处于", "description": "所属时期", "source_hint": ["事件", "物品", "人物"], "target_hint": ["时期"]},
    ],
}

_TERM_KEYS = ("description", "examples", "source_hint", "target_hint", "pack")


def _norm_terms(raw: Any) -> List[Dict[str, Any]]:
    """把 YAML 词条（str 或 dict）规范成 [{label, ...}]，保序去重。"""
    out: List[Dict[str, Any]] = []
    seen = set()
    for item in raw or []:
        if isinstance(item, str):
            label = item.strip()
            term: Dict[str, Any] = {"label": label} if label else {}
        elif isinstance(item, dict):
            label = str(item.get("label") or item.get("type") or "").strip()
            term = {"label": label} if label else {}
            for k in _TERM_KEYS:
                if item.get(k) is not None:
                    term[k] = item[k]
        else:
            continue
        if not term.get("label"):
            continue
        key = term["label"].lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(term)
    return out


@lru_cache(maxsize=1)
def load_ontology_terms() -> Dict[str, List[Dict[str, Any]]]:
    """返回 {"entity_types": [...], "relation_types": [...]}（词条对象，进程内缓存）。"""
    try:
        import yaml

        with open(ONTOLOGY_PATH, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        ent = _norm_terms(data.get("entity_types"))
        rel = _norm_terms(data.get("relation_types"))
        if ent and rel:
            return {"entity_types": ent, "relation_types": rel}
        logger.warning("[词表] ontology.yaml 缺 entity_types/relation_types，使用内置兜底")
    except Exception as e:  # pragma: no cover - 兜底路径
        logger.warning("[词表] 读取 ontology.yaml 失败: %s", e)
    return copy.deepcopy(_FALLBACK)


@lru_cache(maxsize=1)
def load_ontology_defaults() -> Dict[str, List[str]]:
    """仅返回 label 列表（兼容既有接口签名）。"""
    terms = load_ontology_terms()
    return {
        "entity_types": [str(t.get("label") or "") for t in terms["entity_types"] if t.get("label")],
        "relation_types": [str(t.get("label") or "") for t in terms["relation_types"] if t.get("label")],
    }
