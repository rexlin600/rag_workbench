"""图谱构建流水线（G1b）：切块 JSONL → 逐块 LLM 抽取 → 确定性 ID → 入图。

设计要点：
- 抽取单位 = 单个切块：切块策略已承担窗口大小与 token 预算，构建侧不再二次切窗，
  也不再定义 window_size / overlap / max_windows / max_tokens；
- 确定性 ID（H6）：实体 = sha1(normalize(name)|type)，关系 = sha1(source|type|target)；
  LLM 只产出名称/属性，不产出 id——重跑与断点续跑 upsert 天然幂等；
- dry-run 只抽前 10 块（可等距抽样）出报价；
- 溯源强制：每条实体/关系携带 doc_id + chunk_id + quote，adapter 二次校验；
- 置信度全量入图，查询侧（G2 expand）按阈值/白名单过滤；
- 字面别名归并：同名同类型实体经确定性 id 自然合并，aliases 并集、sources 累积。
"""
from __future__ import annotations

import asyncio
import hashlib
import inspect
import json
import logging
import re
import time
import unicodedata
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy import select

from rag_workbench.engine.graph.domain_adapter import GraphDomainAdapter
from rag_workbench.engine.graph.models import Entity, Relation, Source
from rag_workbench.utils.identity_util import content_hash_of_texts
from rag_workbench.utils.runtime_paths_util import GRAPH_DIR

logger = logging.getLogger(__name__)

SCENE = "graph_extract"
DRY_RUN_CHUNKS = 10

# 默认抽取提示词（type 19 模板缺省内容；构建任务可用自定义模板覆盖）
DEFAULT_EXTRACTION_SYSTEM_PROMPT = (
    "你是知识图谱抽取专家。只依据文本窗口抽取实体与关系，不使用外部知识。\n"
    "类型词表（JSON）给出推荐的实体/关系类型及说明与示例；关系词表仅作引导，"
    "文本表达的类型若不在词表中，可自拟简洁谓词，不因不在词表而丢弃。\n"
    "输出严格合法的 JSON 对象，格式："
    '{"entities": [{"name": "实体名", "type": "实体类型", "aliases": ["别名"], '
    '"description": "该实体在文中的身份或属性（可选）", '
    '"time": {"start": "ISO8601", "end": null, "raw": "原文时间", "granularity": "day", "is_relative": false}, '
    '"chunk_refs": ["C1"], "quote": "支持该实体的原文连续片段", "confidence": 0.95}], '
    '"relations": [{"source": "主体实体名", "target": "客体实体名", "type": "关系类型", '
    '"keywords": ["关系关键词"], "strength": 0.9, '
    '"time": {"start": "ISO8601", "end": null, "raw": "原文时间", "granularity": "day", "is_relative": false}, '
    '"chunk_refs": ["C1"], "quote": "原文连续片段", "confidence": 0.9}]}。\n'
    "约束：relations 的 source/target 必须来自 entities；每个实体尽量至少参与一条关系，"
    "确无关系也要保留该实体；quote 必须是原文连续片段；字符串内不留未转义引号；只输出 JSON。\n"
    "时间：有明确时间就填 time.start（ISO8601）与 time.raw；相对时间（近日/今年）填 is_relative=true 且只填 time.raw。\n"
    "示例：\n"
    "输入：[C1] 8月13日，外交部长王毅在北京会见柬埔寨副首相。\n"
    '输出：{"entities": [{"name": "王毅", "type": "人物", "aliases": ["外交部长"], '
    '"description": "中国外交部长", "chunk_refs": ["C1"], "quote": "外交部长王毅", "confidence": 0.95}, '
    '{"name": "柬埔寨副首相", "type": "人物", "chunk_refs": ["C1"], "quote": "柬埔寨副首相", "confidence": 0.85}, '
    '{"name": "北京", "type": "地点", "chunk_refs": ["C1"], "quote": "在北京", "confidence": 0.9}], '
    '"relations": [{"source": "王毅", "target": "柬埔寨副首相", "type": "会见", "keywords": ["会见"], '
    '"strength": 0.9, "chunk_refs": ["C1"], "quote": "王毅在北京会见柬埔寨副首相", "confidence": 0.9}, '
    '{"source": "王毅", "target": "北京", "type": "位于", "chunk_refs": ["C1"], "quote": "在北京", "confidence": 0.8}]}'
)
DEFAULT_EXTRACTION_USER_PROMPT = (
    "类型词表（JSON，含说明/示例与关系方向提示）：{{schema}}\n\n"
    "文本窗口（每块以 [C编号] 开头，chunk_refs 引用该编号）：\n{{passage}}"
)


def normalize_name(name: str) -> str:
    """实体名归一化：NFKC（全角→半角）+ 去空白 + 小写。"""
    n = unicodedata.normalize("NFKC", (name or "")).strip()
    return n.lower()


def entity_id(name: str, ent_type: str) -> str:
    base = f"{normalize_name(name)}|{normalize_name(ent_type)}"
    return "e" + hashlib.sha1(base.encode("utf-8")).hexdigest()[:16]


def relation_id(source_eid: str, rel_type: str, target_eid: str) -> str:
    base = f"{source_eid}|{normalize_name(rel_type)}|{target_eid}"
    return "r" + hashlib.sha1(base.encode("utf-8")).hexdigest()[:16]


def _count_reverse_duplicate_pairs(relations: Dict[str, Any]) -> int:
    """统计「双向同谓词」对（A-[t]->B 且 B-[t]->A）；本期只出数，不判定（P0-14）。"""
    pairs = set()
    for rel in relations.values():
        a, b = rel.from_entity_id, rel.to_entity_id
        if a == b:
            continue
        if relation_id(b, rel.type, a) in relations:
            pairs.add((tuple(sorted((a, b))), rel.type))
    return len(pairs)


def _count_entities_without_relation(acc: Dict[str, Any]) -> int:
    """本次运行内未参与任何关系的实体数（近似孤儿，仅抽样口径，P0-14）。"""
    used = set()
    for rel in (acc.get("relations") or {}).values():
        used.add(rel.from_entity_id)
        used.add(rel.to_entity_id)
    return sum(1 for eid in (acc.get("entities") or {}) if eid not in used)


_TIME_PROP_KEYS = ("start_time", "end_time", "time_raw", "time_granularity", "is_relative")


def normalize_time(raw: Any) -> Dict[str, Any]:
    """把 LLM 的 time 对象规范成图属性键；文本没有就不填（禁止凭空推断）。"""
    if not isinstance(raw, dict):
        return {}
    out: Dict[str, Any] = {}
    start = str(raw.get("start") or "").strip()
    end = str(raw.get("end") or "").strip()
    raw_text = str(raw.get("raw") or "").strip()
    gran = str(raw.get("granularity") or "").strip()
    if start:
        out["start_time"] = start
    if end:
        out["end_time"] = end
    if raw_text:
        out["time_raw"] = raw_text
    if gran:
        out["time_granularity"] = gran
    if raw.get("is_relative") is not None:
        out["is_relative"] = bool(raw.get("is_relative"))
    return out


def _time_props(props: Dict[str, Any]) -> Dict[str, Any]:
    """从实体/关系属性投影时间字段（产物 JSONL 用）。"""
    return {k: props.get(k) for k in _TIME_PROP_KEYS if props.get(k) is not None}


def load_chunk_rows(file_path: str) -> tuple[str, List[Dict[str, Any]]]:
    """读取切块产物 JSONL，返回 (源 doc_id, 文档行列表)。

    首行 metadata 携带源 doc_id；document 行为切块内容。
    """
    doc_id = ""
    rows: List[Dict[str, Any]] = []
    with open(file_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            if row.get("type") == "metadata":
                doc_id = str(row.get("doc_id") or "")
                continue
            if row.get("type") == "document":
                rows.append(row)
    if not rows:
        raise ValueError(f"切块产物中没有文档行: {file_path}")
    return doc_id, rows


def repair_json_text(text: str) -> str:
    """修复 LLM JSON 最高频瑕疵：剥围栏 + 去尾逗号。"""
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.lower().startswith("json"):
            raw = raw[4:]
        raw = raw.strip()
    raw = re.sub(r",\s*([}\]])", r"\1", raw)
    return raw


def parse_llm_json(text: str, retries: int = 0) -> Dict[str, Any]:
    """宽松解析：修复后 json.loads(strict=False)，失败抛 ValueError。"""
    raw = repair_json_text(text)
    try:
        data = json.loads(raw, strict=False)
    except json.JSONDecodeError as e:
        raise ValueError(f"抽取输出不是有效 JSON: {e}") from e
    if not isinstance(data, dict):
        raise ValueError("抽取输出不是 JSON 对象")
    return data


@dataclass
class ExtractStats:
    windows_total: int = 0
    windows_done: int = 0
    windows_failed: int = 0
    entities_upserted: int = 0
    relations_upserted: int = 0
    schema_violations: int = 0
    llm_tokens: int = 0
    cache_hits: int = 0
    paused_by_budget: bool = False
    skipped_by_budget: int = 0
    # ── 抽取后处理埋点（G1 收口 P0-14）：本期只出数，不作通过标准 ──
    entity_name_missing: int = 0
    relation_dropped_empty_endpoint: int = 0
    relation_dropped_self_loop: int = 0
    relation_backfilled_endpoints: int = 0
    entity_types_out_of_schema: int = 0
    reverse_duplicate_pairs: int = 0
    entities_without_relation: int = 0
    dry_run: bool = False
    duration_seconds: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return dict(self.__dict__)

    def inspection(self) -> Dict[str, int]:
        """埋点计数（丢弃率/反向重复率等比率口径留后续指标设计）。"""
        return {
            "entity_name_missing": self.entity_name_missing,
            "relation_dropped_empty_endpoint": self.relation_dropped_empty_endpoint,
            "relation_dropped_self_loop": self.relation_dropped_self_loop,
            "relation_backfilled_endpoints": self.relation_backfilled_endpoints,
            "entity_types_out_of_schema": self.entity_types_out_of_schema,
            "reverse_duplicate_pairs": self.reverse_duplicate_pairs,
            "entities_without_relation": self.entities_without_relation,
        }


class GraphExtractService:
    """图谱构建执行器：逐块抽取 + 确定性 ID + 经 GraphDomainAdapter 入图。"""

    def __init__(
        self,
        *,
        llm_config: Any,
        template_system: str,
        template_user: str,
        entity_types: Sequence[str],
        relation_types: Sequence[str],
        adapter: Optional[GraphDomainAdapter] = None,
        cache=None,
        dry_run: bool = False,
        dry_sample: str = "head",
        max_output_tokens: int = 16000,
        concurrency: int = 4,
        rate_limit_retries: int = 5,
        llm_parameters: Optional[Dict[str, Any]] = None,
        progress: Optional[Any] = None,
        window_size: int = 1,
        window_overlap: int = 0,
    ):
        self.llm_config = llm_config
        self.max_output_tokens = max_output_tokens
        self.concurrency = max(1, int(concurrency))
        self.rate_limit_retries = max(1, int(rate_limit_retries))
        self.llm_parameters = dict(llm_parameters or {})
        # 窗口合并（休眠能力，默认一块一窗）：size>1 时 N 个连续块合为一窗，
        # stride = size - overlap。适合小说等切碎语料——调用量降 ~N 倍且
        # 跨块共指/关系召回更好；提示词含整窗文本，缓存键自然隔离。
        self.window_size = max(1, min(32, int(window_size or 1)))
        self.window_overlap = max(0, min(self.window_size - 1, int(window_overlap or 0)))
        # dry-run 抽样方式：head=前 10 窗 / evenly=等距 10 窗（头/中/尾，验证新关系产出更可靠）
        self.dry_sample = dry_sample if dry_sample in ("head", "evenly") else "head"
        # 进度回调 progress(done: int, total: int, message: str)，每块完成触发
        self.progress = progress
        # 空模板回落默认抽取提示词（json_object 模式要求 messages 含 "json" 字样）
        self.template_system = template_system or DEFAULT_EXTRACTION_SYSTEM_PROMPT
        self.template_user = template_user or DEFAULT_EXTRACTION_USER_PROMPT
        # 词表：支持 str（label）或 dict（含描述/示例/方向）；str 自动按 label 从 ontology 补描述
        self.entity_terms = self._normalize_terms(entity_types, "entity")
        self.relation_terms = self._normalize_terms(relation_types, "relation")
        self.entity_types = [str(t.get("label") or "") for t in self.entity_terms]
        self.relation_types = [str(t.get("label") or "") for t in self.relation_terms]
        # 类型归一化索引：normalize(type) → 规范 type；越界统一归入兜底「其他」
        self._type_map = {normalize_name(t): t for t in self.entity_types}
        self._fallback_type = "其他" if self.entity_types else None
        self.adapter = adapter
        self.cache = cache
        self.dry_run = dry_run
        self.model_identity = f"{getattr(llm_config, 'provider', '')}/{getattr(llm_config, 'model_name', '')}"

    @staticmethod
    def _normalize_terms(items: Sequence[Any], kind: str) -> List[Dict[str, Any]]:
        """规范词表：str 词条按 label 从 ontology.yaml 兜底补 description/examples。"""
        from rag_workbench.rag.services.graph.ontology_loader import load_ontology_terms

        catalog_key = "entity_types" if kind == "entity" else "relation_types"
        catalog = load_ontology_terms().get(catalog_key) or []
        by_label = {normalize_name(str(t.get("label") or "")): t for t in catalog}
        out_terms: List[Dict[str, Any]] = []
        seen = set()
        for item in items or []:
            if isinstance(item, dict):
                label = str(item.get("label") or item.get("type") or "").strip()
                term = dict(by_label.get(normalize_name(label)) or {})
                term.update({k: v for k, v in item.items() if v is not None})
                term["label"] = label or str(term.get("label") or "")
            else:
                label = str(item).strip()
                term = dict(by_label.get(normalize_name(label)) or {"label": label})
                term.setdefault("label", label)
            if not term.get("label"):
                continue
            key = normalize_name(str(term["label"]))
            if key in seen:
                continue
            seen.add(key)
            out_terms.append(term)
        return out_terms

    # ── 提示词组装 ───────────────────────────────────────────

    def schema_text(self) -> str:
        """渲染术语表（含描述/示例/方向提示）注入 prompt；关系仅引导、不做闸门。"""
        def _proj(terms: Sequence[Dict[str, Any]]) -> List[Any]:
            proj: List[Any] = []
            for t in terms:
                item: Dict[str, Any] = {"label": t.get("label")}
                if t.get("description"):
                    item["description"] = t["description"]
                if t.get("examples"):
                    item["examples"] = t["examples"]
                if t.get("source_hint"):
                    item["source_hint"] = t["source_hint"]
                if t.get("target_hint"):
                    item["target_hint"] = t["target_hint"]
                proj.append(item)
            return proj or ["不限"]

        return json.dumps(
            {
                "entity_types": _proj(self.entity_terms),
                "relation_types": _proj(self.relation_terms),
            },
            ensure_ascii=False,
        )

    def resolve_entity_type(self, raw: str) -> tuple[str, bool, str]:
        """把 LLM 输出的实体 type 归一到白名单，越界不丢弃。

        返回 (resolved_type, out_of_schema, raw_type)：
        - 命中白名单（NFKC/去空白/小写等价）→ 用规范名；
        - 未命中 → 归入兜底类型「其他」（无白名单时保留原文），out_of_schema=True；
        - 空 type → 兜底。

        归一化必须发生在 entity_id 计算之前：entity_id 含 type，否则同一实体
        会因类型写法不同分裂为多个节点。
        """
        raw = (raw or "").strip()
        if not self.entity_types:
            return (raw or "其他"), False, raw
        canon = self._type_map.get(normalize_name(raw))
        if canon:
            return canon, False, raw
        return (self._fallback_type or raw or "其他"), True, raw

    @staticmethod
    def _sources_from_refs(
        refs: Sequence[Any], ref_map: Dict[int, str], doc_id: str, quote: str
    ) -> List[Source]:
        """把 LLM 的 chunk_refs（C1..）映射为真实切块溯源。"""
        return [
            Source(
                doc_id=doc_id,
                chunk_id=ref_map.get(int(str(ref).lstrip("C")), str(ref)),
                quote=quote or None,
            )
            for ref in refs
            if str(ref).lstrip("C").isdigit() and int(str(ref).lstrip("C")) in ref_map
        ]

    @staticmethod
    def _default_sources(
        ref_map: Dict[int, str], doc_id: str, quote: str
    ) -> List[Source]:
        """LLM 未给合法 chunk_refs 时的兜底溯源：抽取窗口内的全部切块。"""
        return [
            Source(doc_id=doc_id, chunk_id=cid, quote=quote or None)
            for cid in ref_map.values()
        ]

    def _backfill_endpoint(
        self,
        entities_out: List[Dict[str, Any]],
        name_to_id: Dict[str, str],
        name: str,
        quote: str,
        sources: List[Source],
    ) -> str:
        """关系端点缺失时补建为兜底类型（不丢关系；挂关系溯源以防孤儿）。"""
        fallback = self._fallback_type or "其他"
        eid = entity_id(name, fallback)
        name_to_id[normalize_name(name)] = eid
        entities_out.append({
            "id": eid,
            "name": name,
            "type": fallback,
            "aliases": [],
            "quote": quote,
            "confidence": 1.0,
            "sources": list(sources),
            "type_out_of_schema": True,
            "type_raw": "",
            "backfilled": True,
        })
        return eid

    def render_prompts(self, window: Sequence[Dict[str, Any]]) -> tuple[str, str]:
        """返回 (system, user)。块编号 [C1..]，供 LLM 在 chunk_refs 中引用。"""
        from rag_workbench.utils.template_params import render_template

        schema = self.schema_text()
        system = render_template(19, self.template_system, schema=schema)
        lines = [
            f"[C{i}] {row.get('content') or ''}" for i, row in enumerate(window, 1)
        ]
        passage = "\n\n".join(lines)
        user = render_template(19, self.template_user, schema=schema, passage=passage)
        return system, user

    @staticmethod
    def chunk_ref_map(window: Sequence[Dict[str, Any]]) -> Dict[int, str]:
        """块内编号 [C1..] → 真实切块 id。"""
        return {i: str(row.get("id") or "") for i, row in enumerate(window, 1)}

    def build_windows(self, rows: List[Dict[str, Any]]) -> List[List[Dict[str, Any]]]:
        """切块 → 抽取窗口。默认一块一窗；window_size>1 时连续 N 块合为一窗
        （stride = size - overlap，尾窗允许较短）。重叠窗的重复贡献由
        accumulate 的确定性 ID 合并与 aliases/sources 并集天然去重。
        """
        if self.window_size <= 1:
            return [[row] for row in rows]
        stride = max(1, self.window_size - self.window_overlap)
        return [rows[i : i + self.window_size] for i in range(0, len(rows), stride)]

    # ── LLM 调用（限流退避重试）────────────────────────────────

    @staticmethod
    def _is_rate_limit_error(exc: Exception) -> bool:
        text = str(exc).lower()
        return any(
            token in text
            for token in ("429", "rate limit", "rate_limit", "限流", "throttl", "too many request", "并发")
        )

    async def _ainvoke_with_retry(self, runnable, messages: List[Dict[str, str]]) -> tuple[Any, int]:
        """调用 LLM：限流/超载按指数退避等待重试（2s 起步），其他异常立即抛出。

        返回 (response, retry_wait_seconds_total)。
        """
        backoffs = [2, 4, 8, 16, 30]
        total_wait = 0
        attempt = 0
        while True:
            try:
                return await runnable.ainvoke(messages), total_wait
            except Exception as exc:
                attempt += 1
                if attempt > self.rate_limit_retries or not self._is_rate_limit_error(exc):
                    raise
                wait = backoffs[min(attempt, len(backoffs)) - 1]
                logger.warning(
                    "[图谱抽取] 触发限流，%.0fs 后重试（第 %d/%d 次）: %s",
                    wait, attempt, self.rate_limit_retries, str(exc)[:160],
                )
                await asyncio.sleep(wait)
                total_wait += wait

    # ── 单块抽取 ───────────────────────────────────────────

    async def extract_window(
        self, window: Sequence[Dict[str, Any]], doc_id: str = ""
    ) -> Dict[str, Any]:
        """调 LLM 抽取单块，返回规范化后的 {"entities", "relations"}（含确定性 id 与溯源）。

        实体类型：命中白名单用规范名，越界归一为兜底「其他」并打标保留（不丢弃）；
        关系谓词：不设闸门，越界谓词保留原始 type；端点缺失时回填兜底实体。
        chunk_refs 映射回真实切块 id。
        """
        from rag_workbench.engine.llm.runnable import LLMRunnable

        system, user = self.render_prompts(window)
        ref_map = self.chunk_ref_map(window)
        prompt_text = system + "\n" + user
        # 切块内容哈希（不含 prompt）：供缓存变更预估/报表（P0-7）
        content_hash = hashlib.sha256(
            "\x00".join(str(r.get("content") or "") for r in window).encode("utf-8")
        ).hexdigest()[:32]

        cached = None
        if self.cache is not None:
            cached = await self.cache.get(SCENE, self.model_identity, prompt_text)
            if cached is not None:
                self._cache_hit = True
        if cached is None:
            self._cache_hit = False
            # 场景参数（问答编排 → 工具配置 → 抽取 LLM）与内置抽取约束合并：
            # response_format=json_object 从结构上保证合法 JSON（新闻标题内的
            # 引号不再打断解析），max_tokens 兜底大输出；repair_json_text 作双保险
            from rag_workbench.engine.llm.factory import split_runtime_overrides

            defaults, provider_extra, extra_headers = split_runtime_overrides(
                self.llm_parameters
            )
            defaults = {**defaults, "response_format": {"type": "json_object"}}
            # 显式配置的 max_tokens 优先；未配置时用内置大输出兜底，避免 JSON 截断
            defaults.setdefault("max_tokens", self.max_output_tokens)
            runtime_overrides: Dict[str, Any] = {"default_parameters": defaults}
            if provider_extra:
                runtime_overrides["provider_extra"] = provider_extra
            if extra_headers:
                runtime_overrides["extra_headers"] = extra_headers
            runnable = LLMRunnable(
                self.llm_config,
                fresh_model=True,
                runtime_params=runtime_overrides,
            )
            messages = [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ]
            try:
                response, _ = await self._ainvoke_with_retry(runnable, messages)
            except Exception as exc:
                # 输出截断（max_tokens 不足）自动升档重试一次：显式配置的小
                # max_tokens 曾致 36% 窗口解析失败、图覆盖缺口（2026-09-30
                # knowledge_news 复盘）。升档不进缓存键，不影响幂等
                if "length limit" not in str(exc):
                    raise
                params = dict(runtime_overrides.get("default_parameters") or {})
                old = int(params.get("max_tokens") or 0)
                params["max_tokens"] = max(old * 2, 4096)
                bumped = {**runtime_overrides, "default_parameters": params}
                logger.warning(
                    "[图谱抽取] 输出截断（max_tokens=%d）升至 %d 重试", old, params["max_tokens"],
                )
                runnable = LLMRunnable(
                    self.llm_config,
                    fresh_model=True,
                    runtime_params=bumped,
                )
                response, _ = await self._ainvoke_with_retry(runnable, messages)
            self._last_tokens = int(getattr(response, "total_tokens", 0) or 0)
            try:
                data = parse_llm_json(response.content)
            except ValueError:
                # 解析失败重试一次（LLM 随机性，二次通常合法）
                retry, _ = await self._ainvoke_with_retry(runnable, [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user + "\n\n注意：只输出严格合法的 JSON，字符串内不留未转义引号，不要尾逗号。"},
                ])
                self._last_tokens += int(getattr(retry, "total_tokens", 0) or 0)
                data = parse_llm_json(retry.content, retries=1)
            if self.cache is not None:
                # dry-run 也写缓存：全量确认后块重跑零重复计费；
                # source_refs 必须带 doc_id——按文档精确失效缓存依赖它（G1b N2）
                await self.cache.put(
                    SCENE,
                    self.model_identity,
                    prompt_text,
                    data,
                    source_refs=[
                        {"doc_id": doc_id, "chunk_id": cid}
                        for cid in ref_map.values()
                    ],
                    content_hash=content_hash,
                )
        else:
            data = cached
            self._last_tokens = 0

        entities_out: List[Dict[str, Any]] = []
        relations_out: List[Dict[str, Any]] = []
        name_to_id: Dict[str, str] = {}
        # 后处理埋点（P0-14）：随块返回，由 accumulate 汇总
        counts: Dict[str, int] = {
            "entity_name_missing": 0,
            "relation_dropped_empty_endpoint": 0,
            "relation_dropped_self_loop": 0,
            "relation_backfilled_endpoints": 0,
            "entity_types_out_of_schema": 0,
        }
        for ent in data.get("entities") or []:
            if not isinstance(ent, dict):
                continue
            name = str(ent.get("name") or "").strip()
            if not name:
                counts["entity_name_missing"] += 1
                continue
            # 越界类型不丢弃：归一到白名单，未命中归入兜底「其他」并打标保留
            etype, out_of_schema, etype_raw = self.resolve_entity_type(
                str(ent.get("type") or "")
            )
            if out_of_schema:
                counts["entity_types_out_of_schema"] += 1
            eid = entity_id(name, etype)
            name_to_id[normalize_name(name)] = eid
            ent_quote = str(ent.get("quote") or "")
            ent_sources = self._sources_from_refs(
                ent.get("chunk_refs") or [], ref_map, doc_id, ent_quote
            )
            if not ent_sources:
                # LLM 漏给/给错 chunk_refs → 兜底挂窗口内切块，保证溯源非空
                ent_sources = self._default_sources(ref_map, doc_id, ent_quote)
            item: Dict[str, Any] = {
                "id": eid,
                "name": name,
                "type": etype,
                "aliases": [str(a) for a in (ent.get("aliases") or [])],
                "description": str(ent.get("description") or ""),
                "time": normalize_time(ent.get("time")),
                "quote": ent_quote,
                "confidence": float(ent.get("confidence") or 1.0),
                "sources": ent_sources,
                "type_out_of_schema": out_of_schema,
            }
            if out_of_schema:
                item["type_raw"] = etype_raw
            entities_out.append(item)
        for rel in data.get("relations") or []:
            if not isinstance(rel, dict):
                continue
            # 关系谓词不设闸门：relation_types 仅作提示词引导，越界谓词保留原始 type
            # （对齐 Microsoft GraphRAG / LightRAG「关系不枚举」原则）
            rtype = str(rel.get("type") or "").strip()
            rel_quote = str(rel.get("quote") or "")
            rel_sources = self._sources_from_refs(
                rel.get("chunk_refs") or [], ref_map, doc_id, rel_quote
            )
            if not rel_sources:
                rel_sources = self._default_sources(ref_map, doc_id, rel_quote)
            src_name = str(rel.get("source") or "").strip()
            tgt_name = str(rel.get("target") or "").strip()
            # 端点缺失（名为空）→ 丢弃并计数（P0-14，丢弃率口径留后续）
            if not src_name or not tgt_name:
                counts["relation_dropped_empty_endpoint"] += 1
                continue
            src_id = name_to_id.get(normalize_name(src_name))
            tgt_id = name_to_id.get(normalize_name(tgt_name))
            # 端点回填：关系引用的实体名未出现在本轮实体表 → 补建兜底类型而非丢关系
            if not src_id:
                src_id = self._backfill_endpoint(
                    entities_out, name_to_id, src_name, rel_quote, rel_sources
                )
                counts["relation_backfilled_endpoints"] += 1
            if not tgt_id:
                tgt_id = self._backfill_endpoint(
                    entities_out, name_to_id, tgt_name, rel_quote, rel_sources
                )
                counts["relation_backfilled_endpoints"] += 1
            if src_id == tgt_id:
                counts["relation_dropped_self_loop"] += 1
                continue
            relations_out.append({
                "id": relation_id(src_id, rtype, tgt_id),
                "type": rtype or "关联",
                "source_eid": src_id,
                "target_eid": tgt_id,
                "quote": rel_quote,
                "keywords": [str(k) for k in (rel.get("keywords") or []) if str(k).strip()],
                "strength": float(rel.get("strength") or 0.0),
                "time": normalize_time(rel.get("time")),
                "confidence": float(rel.get("confidence") or 1.0),
                "sources": rel_sources,
            })
        return {
            "entities": entities_out,
            "relations": relations_out,
            "counts": counts,
            "cache_hit": bool(getattr(self, "_cache_hit", False)),
        }

    # ── 累积与入图 ───────────────────────────────────────────

    @staticmethod
    def accumulate(
        acc: Dict[str, Any],
        extracted: Dict[str, Any],
        stats: ExtractStats,
        doc_fallback: str,
    ) -> None:
        entities: Dict[str, Entity] = acc.setdefault("entities", {})
        relations: Dict[str, Relation] = acc.setdefault("relations", {})
        win = extracted.get("counts") or {}
        # 兼容测试传入的 stats-like 对象（无新字段时按 0 起算）
        for _k in (
            "entity_name_missing",
            "relation_dropped_empty_endpoint",
            "relation_dropped_self_loop",
            "relation_backfilled_endpoints",
            "entity_types_out_of_schema",
        ):
            if win.get(_k):
                setattr(stats, _k, int(getattr(stats, _k, 0) or 0) + int(win.get(_k) or 0))
        for ent in extracted.get("entities") or []:
            sources = [
                s if s.doc_id else Source(doc_id=doc_fallback, chunk_id=s.chunk_id, quote=s.quote)
                for s in ent["sources"]
            ]
            sources = [s for s in sources if s.doc_id and s.chunk_id]
            if not sources:
                continue  # 无溯源不入图（adapter 契约要求，避免中断整篇）
            existing = entities.get(ent["id"])
            if existing is None:
                # quote 同时进 props（产物 JSONL 与后续消费方读取）与 sources（图库 Chunk.quote 链路）
                ent_props: Dict[str, Any] = {"confidence": ent["confidence"]}
                if ent.get("quote"):
                    ent_props["quote"] = ent["quote"]
                if ent.get("description"):
                    ent_props["description"] = ent["description"]
                ent_props.update(ent.get("time") or {})
                # 越界类型打标保留（B3）：type 已归一到兜底「其他」，原文留档
                if ent.get("type_out_of_schema"):
                    ent_props["type_out_of_schema"] = True
                    if ent.get("type_raw"):
                        ent_props["type_raw"] = ent["type_raw"]
                if ent.get("backfilled"):
                    ent_props["backfilled"] = True
                entities[ent["id"]] = Entity(
                    id=ent["id"], name=ent["name"], type=ent["type"],
                    aliases=[a for a in ent["aliases"] if a],
                    props=ent_props,
                    sources=sources,
                )
            else:
                if ent.get("type_out_of_schema") and not existing.props.get("type_out_of_schema"):
                    existing.props["type_out_of_schema"] = True
                    if ent.get("type_raw"):
                        existing.props.setdefault("type_raw", ent["type_raw"])
                if ent.get("backfilled") and not existing.props.get("backfilled"):
                    existing.props["backfilled"] = True
                for a in ent["aliases"]:
                    if a and a not in existing.aliases and a != existing.name:
                        existing.aliases.append(a)
                for s in sources:
                    if not any(s.doc_id == x.doc_id and s.chunk_id == x.chunk_id for x in existing.sources):
                        existing.sources.append(s)
            stats.entities_upserted = len(entities)
        for rel in extracted.get("relations") or []:
            sources = [
                s if s.doc_id else Source(doc_id=doc_fallback, chunk_id=s.chunk_id, quote=s.quote)
                for s in rel["sources"]
            ]
            sources = [s for s in sources if s.doc_id and s.chunk_id]
            if not sources:
                continue  # 无溯源不入图（adapter 契约要求）
            existing = relations.get(rel["id"])
            if existing is None:
                relations[rel["id"]] = Relation(
                    id=rel["id"], type=rel["type"],
                    from_entity_id=rel["source_eid"], to_entity_id=rel["target_eid"],
                    props={
                        k: v for k, v in {
                            "quote": rel.get("quote"),
                            "keywords": rel.get("keywords"),
                            "strength": rel.get("strength"),
                            **(rel.get("time") or {}),
                        }.items() if v
                    },
                    sources=sources, confidence=rel["confidence"],
                )
            else:
                for s in sources:
                    if not any(s.doc_id == x.doc_id and s.chunk_id == x.chunk_id for x in existing.sources):
                        existing.sources.append(s)
            stats.relations_upserted = len(relations)

    async def run(self, file_path: str, collection_name: str) -> Dict[str, Any]:
        """执行构建：读切块 → 分窗抽取（dry-run 抽样）→ 入图 → 产物 JSONL + 统计。

        抽取单位 = 窗口。默认一块一窗（window_size=1）；window_size>1 时
        N 个连续块合并为一窗（重叠 overlap），适合切碎语料降调用量。
        """

        started = time.time()
        stats = ExtractStats(dry_run=self.dry_run)
        doc_id, rows = load_chunk_rows(file_path)
        source_content_hash = content_hash_of_texts(str(r.get("content") or "") for r in rows)
        windows = self.build_windows(rows)
        stats.windows_total = len(windows)

        acc: Dict[str, Any] = {}
        self._last_tokens = 0
        self._cache_hit = False
        cache_hits = 0
        executed = 0

        # dry-run 抽样：默认前 DRY_RUN_CHUNKS 块；evenly 头/中/尾等距
        limit = len(windows)
        if self.dry_run:
            limit = min(limit, DRY_RUN_CHUNKS)
        to_run = windows[:limit]
        if self.dry_run and self.dry_sample == "evenly" and len(windows) > limit:
            step = len(windows) / max(limit, 1)
            to_run = [windows[min(int(i * step), len(windows) - 1)] for i in range(limit)]
            limit = len(to_run)
        stats.paused_by_budget = self.dry_run and limit < len(windows)

        # 并发抽取（参照嵌入/写入模式）：Semaphore 限并发 + 限流退避重试
        semaphore = asyncio.Semaphore(self.concurrency)
        done_count = 0
        total = len(to_run)
        acc_lock = asyncio.Lock()

        async def _one(index: int, window: List[Dict[str, Any]]) -> None:
            nonlocal done_count, cache_hits
            async with semaphore:
                try:
                    extracted = await self.extract_window(window, doc_id=doc_id)
                    async with acc_lock:
                        self.accumulate(acc, extracted, stats, doc_fallback=doc_id or collection_name)
                        stats.windows_done += 1
                        stats.llm_tokens += getattr(self, "_last_tokens", 0)
                    if extracted.get("cache_hit"):
                        cache_hits += 1
                except Exception as e:
                    stats.windows_failed += 1
                    logger.warning("[图谱抽取] 块失败 index=%d 错误=%s", index, e)
                finally:
                    if self.progress is not None:
                        try:
                            progressed = self.progress(
                                done_count, total, f"块 {index + 1} 完成"
                            )
                            if inspect.isawaitable(progressed):
                                await progressed
                        except Exception:
                            pass
                    done_count += 1

        await asyncio.gather(*[_one(i, w) for i, w in enumerate(to_run)])
        executed = len(to_run)

        stats.cache_hits = cache_hits
        # 全量累积后的全局埋点（P0-14）：反向重复对 / 未参与关系的实体
        stats.reverse_duplicate_pairs = _count_reverse_duplicate_pairs(acc.get("relations") or {})
        stats.entities_without_relation = _count_entities_without_relation(acc)
        result: Dict[str, Any] = {
            "collection_name": collection_name,
            "windows_total": stats.windows_total,
            "windows_done": stats.windows_done,
            "windows_failed": stats.windows_failed,
            "entities": len(acc.get("entities", {})),
            "relations": len(acc.get("relations", {})),
            "llm_tokens": stats.llm_tokens,
            "cache_hits": stats.cache_hits,
            "skipped_by_budget": stats.skipped_by_budget,
            "paused_by_budget": stats.paused_by_budget,
            "dry_run": self.dry_run,
            "executed_windows": executed,
            "counts": stats.inspection(),
        }

        entities = list(acc.get("entities", {}).values())
        relations = list(acc.get("relations", {}).values())

        if not self.dry_run and self.adapter is not None:
            def _upsert() -> None:
                self.adapter.upsert_entities(collection_name, entities)
                self.adapter.upsert_relations(collection_name, relations)

            await asyncio.to_thread(_upsert)

        # 产物 JSONL（dry-run 也写样例文件，供人工查看；不登记登记表）
        output_path = self._write_artifact(
            collection_name, entities, relations, stats,
            source_doc_id=doc_id, content_hash=source_content_hash,
        )
        result["artifact_path"] = str(output_path)
        result["doc_id"] = doc_id
        result["content_hash"] = source_content_hash
        result["schema_version"] = self.schema_version()
        result["duration_seconds"] = round(time.time() - started, 1)
        return result

    def schema_version(self) -> str:
        """词表结构 + 提示词模板 + 抽取模型（+非默认窗口口径）的联合哈希。

        window 键仅在 window_size>1 时加入：默认一块一窗的哈希与历史口径
        字节一致，存量 BuildState 不会因本能力上线而误判变更触发重建。
        """
        payload: Dict[str, Any] = {
            "schema": json.loads(self.schema_text()),
            "sys": self.template_system,
            "user": self.template_user,
            "model": self.model_identity,
        }
        if self.window_size > 1:
            payload["window"] = [self.window_size, self.window_overlap]
        base = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        return hashlib.sha1(base.encode("utf-8")).hexdigest()[:12]

    def _write_artifact(
        self, collection_name: str,
        entities: List[Entity], relations: List[Relation],
        stats: ExtractStats,
        *,
        source_doc_id: Optional[str] = None,
        content_hash: Optional[str] = None,
    ) -> Path:
        GRAPH_DIR.mkdir(parents=True, exist_ok=True)
        artifact_id = uuid.uuid4().hex
        output_path = GRAPH_DIR / f"{collection_name}_graph_{artifact_id[:12]}.jsonl"
        meta = {
            "type": "metadata",
            "id": artifact_id,
            "collection_name": collection_name,
            "doc_id": source_doc_id or collection_name,
            "doc_name": f"{collection_name}_graph",
            "source_type": "graph",
            "source_doc_id": source_doc_id,
            "content_hash": content_hash,
            "graph": {
                "graph_code": "neo4j",
                "graph_name": "图谱构建",
                "graph_params": {
                    "entity_types": self.entity_types,
                    "relation_types": self.relation_types,
                    "dry_run": self.dry_run,
                },
                "graph_total": len(entities) + len(relations),
                "graph_duration": stats.duration_seconds or stats.duration_seconds,
            },
            "schema_version": self.schema_version(),
            "counts": stats.inspection(),
        }
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(json.dumps(meta, ensure_ascii=False) + "\n")
            for ent in entities:
                f.write(json.dumps({
                    "type": "entity",
                    "id": ent.id, "name": ent.name, "entity_type": ent.type,
                    "aliases": ent.aliases,
                    "description": (ent.props or {}).get("description"),
                    "time": _time_props(ent.props or {}),
                    "quote": (ent.props or {}).get("quote"),
                    "sources": [{"doc_id": s.doc_id, "chunk_id": s.chunk_id} for s in ent.sources],
                }, ensure_ascii=False) + "\n")
            for rel in relations:
                f.write(json.dumps({
                    "type": "relation",
                    "id": rel.id, "relation_type": rel.type,
                    "source": rel.from_entity_id, "target": rel.to_entity_id,
                    "confidence": rel.confidence,
                    "keywords": (rel.props or {}).get("keywords"),
                    "strength": (rel.props or {}).get("strength"),
                    "time": _time_props(rel.props or {}),
                    "quote": (rel.props or {}).get("quote"),
                    "sources": [{"doc_id": s.doc_id, "chunk_id": s.chunk_id} for s in rel.sources],
                }, ensure_ascii=False) + "\n")
        return output_path

    async def run_replay(
        self, file_path: str, collection_name: str, mapping: Dict[str, Any]
    ) -> Dict[str, Any]:
        """JSON 回放构建：声明式映射 record 字段入图（不经 LLM，确定性）。"""
        started = time.time()
        doc_id, rows = load_chunk_rows(file_path)
        for row in rows:
            row.setdefault("doc_id", doc_id)
        out = replay_records(rows, mapping, doc_fallback=doc_id or collection_name)
        entities = list(out["entities"].values())
        relations = list(out["relations"].values())
        if not self.dry_run and self.adapter is not None:
            await asyncio.to_thread(
                lambda: (
                    self.adapter.upsert_entities(collection_name, entities),
                    self.adapter.upsert_relations(collection_name, relations),
                )
            )
        output_path = self._write_artifact(
            collection_name, entities, relations, ExtractStats(dry_run=self.dry_run),
            source_doc_id=doc_id,
            content_hash=content_hash_of_texts(str(r.get("content") or "") for r in rows),
        )
        return {
            "collection_name": collection_name,
            "mode": "replay",
            "entities": len(entities),
            "relations": len(relations),
            "dry_run": self.dry_run,
            "artifact_path": str(output_path),
            "schema_version": self.schema_version(),
            "duration_seconds": round(time.time() - started, 1),
        }


# ── JSON 回放（G1c）：结构化 records 声明式映射入图，不经 LLM ──────────────


def replay_records(
    records: Sequence[Dict[str, Any]],
    mapping: Dict[str, Any],
    doc_fallback: str = "",
) -> Dict[str, Any]:
    """声明式映射：record 字段 → 实体/关系。

    mapping 形如::

        {
          "entities": [{"field": "event", "type": "事件"}],
          "relations": [{"source_field": "org", "target_field": "event", "type": "主办"}],
        }

    溯源 = record 的 doc_id/chunk_id（缺省用 doc_fallback + 行序）。
    返回 {"entities": {id: Entity}, "relations": {id: Relation}}（确定性 id 幂等）。
    """
    entities: Dict[str, Entity] = {}
    relations: Dict[str, Relation] = {}
    entity_fields = mapping.get("entities") or []
    relation_pairs = mapping.get("relations") or []

    def _field(rec: Dict[str, Any], field: str, row_index: int) -> tuple[str, Source]:
        value = str(rec.get(field) or "").strip()
        cid = str(rec.get("id") or f"{doc_fallback}_{row_index}")
        doc = str(rec.get("doc_id") or doc_fallback)
        return value, Source(doc_id=doc, chunk_id=cid)

    for index, rec in enumerate(records, 1):
        if not isinstance(rec, dict):
            continue
        for spec in entity_fields:
            value, source = _field(rec, spec.get("field", ""), index)
            if not value:
                continue
            etype = str(spec.get("type") or "未分类")
            eid = entity_id(value, etype)
            existing = entities.get(eid)
            if existing is None:
                entities[eid] = Entity(
                    id=eid, name=value, type=etype, sources=[source],
                    props={"confidence": 1.0},
                )
            elif not any(s.chunk_id == source.chunk_id for s in existing.sources):
                existing.sources.append(source)
        for spec in relation_pairs:
            src_val, src_source = _field(rec, spec.get("source_field", ""), index)
            tgt_val, tgt_source = _field(rec, spec.get("target_field", ""), index)
            if not src_val or not tgt_val:
                continue
            rtype = str(spec.get("type") or "关联")
            src_eid = entity_id(src_val, str(spec.get("source_type") or "未分类"))
            tgt_eid = entity_id(tgt_val, str(spec.get("target_type") or "未分类"))
            rid = relation_id(src_eid, rtype, tgt_eid)
            if rid in relations:
                for source in (src_source, tgt_source):
                    if not any(s.chunk_id == source.chunk_id and s.doc_id == source.doc_id
                               for s in relations[rid].sources):
                        relations[rid].sources.append(source)
            else:
                relations[rid] = Relation(
                    id=rid, type=rtype, from_entity_id=src_eid, to_entity_id=tgt_eid,
                    sources=[src_source, tgt_source], confidence=1.0,
                )
            # 关系端点实体未单独配置时也补建端点实体
            for eid, name, etype in ((src_eid, src_val, spec.get("source_type") or "未分类"),
                                     (tgt_eid, tgt_val, spec.get("target_type") or "未分类")):
                if eid not in entities:
                    entities[eid] = Entity(
                        id=eid, name=name, type=etype,
                        sources=[src_source if eid == src_eid else tgt_source],
                        props={"confidence": 1.0},
                    )
    return {"entities": entities, "relations": relations}


async def resolve_graph_extract_config(
    session,
    *,
    llm_config_id: Optional[int] = None,
    template_id: Optional[int] = None,
) -> Dict[str, Any]:
    """解析图谱抽取场景配置：任务参数 > fast_llm_config.graph_extract > 兜底。

    与评测 resolve_judge_config 同款管理方式——模型与提示词以「问答编排 →
    工具配置」为唯一事实源，代码不内置写死。返回::

        {"llm_record": LLMConfig|None, "template": PromptTemplate|None,
         "llm_parameters": dict}
    """
    from rag_workbench.models.llm_config import LLMConfig
    from rag_workbench.rag.models.prompt_template import PromptTemplate
    from rag_workbench.rag.models.qa_config_defaults import QAConfigDefaults
    from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import (
        GraphExtractLLMConfig,
    )

    config = (
        await session.execute(
            select(QAConfigDefaults)
            .where(
                QAConfigDefaults.deleted_flag == False,  # noqa: E712
                QAConfigDefaults.is_active == True,  # noqa: E712
            )
            .order_by(QAConfigDefaults.updated_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    section = ((config.fast_llm_config or {}).get("graph_extract") or {}) if config else {}
    try:
        scene = GraphExtractLLMConfig.model_validate(section)
    except Exception:
        scene = GraphExtractLLMConfig()

    eff_llm_id = llm_config_id or scene.llm_config_id
    eff_template_id = template_id or scene.prompt_template_id

    llm_record = None
    if eff_llm_id:
        llm_record = (
            await session.execute(
                select(LLMConfig).where(
                    LLMConfig.id == eff_llm_id,
                    LLMConfig.deleted_flag == False,  # noqa: E712
                )
            )
        ).scalar_one_or_none()
    template = None
    if eff_template_id:
        template = (
            await session.execute(
                select(PromptTemplate).where(
                    PromptTemplate.id == eff_template_id,
                    PromptTemplate.deleted_flag == False,  # noqa: E712
                )
            )
        ).scalar_one_or_none()

    return {
        "llm_record": llm_record,
        "template": template,
        "llm_parameters": dict(scene.llm_parameters or {}),
    }
