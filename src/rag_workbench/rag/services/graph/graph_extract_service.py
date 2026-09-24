"""图谱构建流水线（G1b）：切块 JSONL → 章节窗口 LLM 抽取 → 确定性 ID → 入图。

设计要点：
- 确定性 ID（H6）：实体 = sha1(normalize(name)|type)，关系 = sha1(source|type|target)；
  LLM 只产出名称/属性，不产出 id——重跑与断点续跑 upsert 天然幂等；
- 预算护栏（H7）：max_windows / max_tokens 超限熔断暂停；dry-run 只抽前 10 窗口出报价；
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
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence

from sqlalchemy import select

from rag_workbench.engine.graph.domain_adapter import GraphDomainAdapter
from rag_workbench.engine.graph.models import Entity, Relation, Source
from rag_workbench.utils.runtime_paths_util import GRAPH_DIR

logger = logging.getLogger(__name__)

SCENE = "graph_extract"
DRY_RUN_WINDOWS = 10

# 默认抽取提示词（type 19 模板缺省内容；构建任务可用自定义模板覆盖）
DEFAULT_EXTRACTION_SYSTEM_PROMPT = (
    "你是知识图谱抽取专家。从给定的文本窗口中抽取实体与关系，只依据文本内容，"
    "不得使用外部知识。输出严格合法的 JSON 对象，格式："
    '{"entities": [{"name": "实体名", "type": "实体类型", "aliases": ["别名"], '
    '"chunk_refs": ["C1"], "quote": "支持该实体的原文片段", "confidence": 0.95}], '
    '"relations": [{"source": "主体实体名", "target": "客体实体名", "type": "关系类型", '
    '"chunk_refs": ["C1"], "quote": "原文片段", "confidence": 0.9}]}。'
    "注意：只使用 schema 给定的类型；quote 必须是原文的连续片段；"
    "字符串内不留未转义引号；不要输出 json 以外的任何内容（全小写 json）。"
)
DEFAULT_EXTRACTION_USER_PROMPT = (
    "实体与关系类型白名单（JSON）：{{schema}}\n\n"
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


def build_windows(
    rows: List[Dict[str, Any]],
    window_size: int = 6,
    overlap: int = 1,
) -> List[List[Dict[str, Any]]]:
    """滑动窗口：连续切块按序切片，相邻窗口重叠 overlap 块（防实体跨窗切断）。"""
    size = max(1, int(window_size))
    step = max(1, size - max(0, int(overlap)))
    windows: List[List[Dict[str, Any]]] = []
    for start in range(0, len(rows), step):
        windows.append(rows[start : start + size])
        if start + size >= len(rows):
            break
    return windows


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
    dry_run: bool = False
    duration_seconds: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return dict(self.__dict__)


class GraphExtractService:
    """图谱构建执行器：窗口抽取 + 确定性 ID + 经 GraphDomainAdapter 入图。"""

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
        window_size: int = 6,
        overlap: int = 1,
        max_windows: Optional[int] = None,
        max_tokens: Optional[int] = None,
        dry_run: bool = False,
        max_output_tokens: int = 16000,
        concurrency: int = 4,
        rate_limit_retries: int = 5,
        llm_parameters: Optional[Dict[str, Any]] = None,
        progress: Optional[Any] = None,
    ):
        self.llm_config = llm_config
        self.max_output_tokens = max_output_tokens
        self.concurrency = max(1, int(concurrency))
        self.rate_limit_retries = max(1, int(rate_limit_retries))
        self.llm_parameters = dict(llm_parameters or {})
        # 进度回调 progress(done: int, total: int, message: str)，每窗口完成触发
        self.progress = progress
        # 空模板回落默认抽取提示词（json_object 模式要求 messages 含 "json" 字样）
        self.template_system = template_system or DEFAULT_EXTRACTION_SYSTEM_PROMPT
        self.template_user = template_user or DEFAULT_EXTRACTION_USER_PROMPT
        self.entity_types = [t for t in (entity_types or []) if str(t).strip()]
        self.relation_types = [t for t in (relation_types or []) if str(t).strip()]
        self.adapter = adapter
        self.cache = cache
        self.window_size = window_size
        self.overlap = overlap
        self.max_windows = max_windows
        self.max_tokens = max_tokens
        self.dry_run = dry_run
        self.model_identity = f"{getattr(llm_config, 'provider', '')}/{getattr(llm_config, 'model_name', '')}"

    # ── 提示词组装 ───────────────────────────────────────────

    def schema_text(self) -> str:
        return json.dumps(
            {
                "entity_types": self.entity_types or ["不限"],
                "relation_types": self.relation_types or ["不限"],
            },
            ensure_ascii=False,
        )

    def render_prompts(self, window: Sequence[Dict[str, Any]]) -> tuple[str, str]:
        """返回 (system, user)。窗口内块编号 [C1..]，供 LLM 在 chunk_refs 中引用。"""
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
        """窗口内编号 [C1..] → 真实切块 id。"""
        return {i: str(row.get("id") or "") for i, row in enumerate(window, 1)}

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

    # ── 单窗口抽取 ───────────────────────────────────────────

    async def extract_window(
        self, window: Sequence[Dict[str, Any]], doc_id: str = ""
    ) -> Dict[str, Any]:
        """调 LLM 抽取单窗口，返回规范化后的 {"entities", "relations"}（含确定性 id 与溯源）。

        白名单外的类型丢弃并计数（H8 口径）；chunk_refs 映射回真实切块 id。
        """
        from rag_workbench.engine.llm.runnable import LLMRunnable

        system, user = self.render_prompts(window)
        ref_map = self.chunk_ref_map(window)
        prompt_text = system + "\n" + user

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
            response, _ = await self._ainvoke_with_retry(runnable, [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ])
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
                # dry-run 也写缓存：全量确认后窗口重跑零重复计费
                await self.cache.put(
                    SCENE,
                    self.model_identity,
                    prompt_text,
                    data,
                    source_refs=[{"chunk_id": cid} for cid in ref_map.values()],
                )
        else:
            data = cached
            self._last_tokens = 0

        entities_out: List[Dict[str, Any]] = []
        relations_out: List[Dict[str, Any]] = []
        name_to_id: Dict[str, str] = {}
        for ent in data.get("entities") or []:
            if not isinstance(ent, dict):
                continue
            name = str(ent.get("name") or "").strip()
            etype = str(ent.get("type") or "").strip()
            if not name or (self.entity_types and etype not in self.entity_types):
                continue
            eid = entity_id(name, etype)
            name_to_id[normalize_name(name)] = eid
            sources = [
                Source(doc_id=doc_id, chunk_id=ref_map.get(int(str(ref).lstrip("C")), str(ref)))
                for ref in (ent.get("chunk_refs") or [])
                if str(ref).lstrip("C").isdigit() and int(str(ref).lstrip("C")) in ref_map
            ]
            entities_out.append({
                "id": eid,
                "name": name,
                "type": etype or "未分类",
                "aliases": [str(a) for a in (ent.get("aliases") or [])],
                "quote": str(ent.get("quote") or ""),
                "confidence": float(ent.get("confidence") or 1.0),
                "sources": sources,
            })
        for rel in data.get("relations") or []:
            if not isinstance(rel, dict):
                continue
            rtype = str(rel.get("type") or "").strip()
            if self.relation_types and rtype not in self.relation_types:
                continue
            src_id = name_to_id.get(normalize_name(str(rel.get("source") or "")))
            tgt_id = name_to_id.get(normalize_name(str(rel.get("target") or "")))
            if not src_id or not tgt_id or src_id == tgt_id:
                continue
            sources = [
                Source(doc_id=doc_id, chunk_id=ref_map.get(int(str(ref).lstrip("C")), str(ref)))
                for ref in (rel.get("chunk_refs") or [])
                if str(ref).lstrip("C").isdigit() and int(str(ref).lstrip("C")) in ref_map
            ]
            relations_out.append({
                "id": relation_id(src_id, rtype, tgt_id),
                "type": rtype or "关联",
                "source_eid": src_id,
                "target_eid": tgt_id,
                "quote": str(rel.get("quote") or ""),
                "confidence": float(rel.get("confidence") or 1.0),
                "sources": sources,
            })
        return {
            "entities": entities_out,
            "relations": relations_out,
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
        for ent in extracted.get("entities") or []:
            sources = [
                s if s.doc_id else Source(doc_id=doc_fallback, chunk_id=s.chunk_id, quote=s.quote)
                for s in ent["sources"]
            ]
            sources = [s for s in sources if s.doc_id and s.chunk_id]
            existing = entities.get(ent["id"])
            if existing is None:
                entities[ent["id"]] = Entity(
                    id=ent["id"], name=ent["name"], type=ent["type"],
                    aliases=[a for a in ent["aliases"] if a],
                    props={"confidence": ent["confidence"]},
                    sources=sources,
                )
            else:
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
            existing = relations.get(rel["id"])
            if existing is None:
                relations[rel["id"]] = Relation(
                    id=rel["id"], type=rel["type"],
                    from_entity_id=rel["source_eid"], to_entity_id=rel["target_eid"],
                    props={"quote": rel["quote"]} if rel["quote"] else {},
                    sources=sources, confidence=rel["confidence"],
                )
            else:
                for s in sources:
                    if not any(s.doc_id == x.doc_id and s.chunk_id == x.chunk_id for x in existing.sources):
                        existing.sources.append(s)
            stats.relations_upserted = len(relations)

    async def run(self, file_path: str, collection_name: str) -> Dict[str, Any]:
        """执行构建：读切块 → 窗口抽取（预算/dry-run）→ 入图 → 产物 JSONL + 统计。"""
        from rag_workbench.rag.services.graph.llm_response_cache import LlmResponseCache

        started = time.time()
        stats = ExtractStats(dry_run=self.dry_run)
        doc_id, rows = load_chunk_rows(file_path)
        windows = build_windows(rows, self.window_size, self.overlap)
        stats.windows_total = len(windows)

        acc: Dict[str, Any] = {}
        self._last_tokens = 0
        self._cache_hit = False
        cache_hits = 0
        executed = 0

        # 预算裁剪（并发语义）：待抽取窗口 = 定义窗口 ∩ 预算窗口，超限记 paused
        limit = len(windows)
        if self.max_windows is not None:
            limit = min(limit, self.max_windows)
        if self.dry_run:
            limit = min(limit, DRY_RUN_WINDOWS)
        to_run = windows[:limit]
        stats.paused_by_budget = limit < len(windows)

        # 并发抽取（参照嵌入/写入模式）：Semaphore 限并发 + 限流退避重试；
        # token 预算用原子计数器，超限窗口记 skipped 不再发起调用
        semaphore = asyncio.Semaphore(self.concurrency)
        token_lock = asyncio.Lock()
        tokens_used = 0
        tokens_skipped = 0
        done_count = 0
        total = len(to_run)
        acc_lock = asyncio.Lock()

        async def _one(index: int, window: List[Dict[str, Any]]) -> None:
            nonlocal tokens_used, tokens_skipped, done_count, cache_hits
            async with semaphore:
                if self.max_tokens is not None:
                    async with token_lock:
                        if tokens_used >= self.max_tokens:
                            tokens_skipped += 1
                            return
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
                    logger.warning("[图谱抽取] 窗口失败 index=%d 错误=%s", index, e)
                finally:
                    if self.progress is not None:
                        try:
                            progressed = self.progress(
                                done_count, total, f"窗口 {index + 1} 完成"
                            )
                            if inspect.isawaitable(progressed):
                                await progressed
                        except Exception:
                            pass
                    done_count += 1

        await asyncio.gather(*[_one(i, w) for i, w in enumerate(to_run)])
        stats.skipped_by_budget = tokens_skipped
        executed = len(to_run)

        stats.cache_hits = cache_hits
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
        }

        entities = list(acc.get("entities", {}).values())
        relations = list(acc.get("relations", {}).values())

        if not self.dry_run and self.adapter is not None:
            def _upsert() -> None:
                self.adapter.upsert_entities(collection_name, entities)
                self.adapter.upsert_relations(collection_name, relations)

            await asyncio.to_thread(_upsert)

        # 产物 JSONL（dry-run 也写样例文件，供人工查看；不登记登记表）
        output_path = self._write_artifact(collection_name, entities, relations, stats)
        result["artifact_path"] = str(output_path)
        result["schema_version"] = self.schema_version()
        result["duration_seconds"] = round(time.time() - started, 1)
        return result

    def schema_version(self) -> str:
        base = json.dumps(
            {"e": self.entity_types, "r": self.relation_types, "w": self.window_size},
            ensure_ascii=False, sort_keys=True,
        )
        return hashlib.sha1(base.encode("utf-8")).hexdigest()[:12]

    def _write_artifact(
        self, collection_name: str,
        entities: List[Entity], relations: List[Relation],
        stats: ExtractStats,
    ) -> Path:
        GRAPH_DIR.mkdir(parents=True, exist_ok=True)
        artifact_id = uuid.uuid4().hex
        output_path = GRAPH_DIR / f"{collection_name}_graph_{artifact_id[:12]}.jsonl"
        meta = {
            "type": "metadata",
            "id": artifact_id,
            "doc_id": collection_name,
            "doc_name": f"{collection_name}_graph",
            "source_type": "graph",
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
        }
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(json.dumps(meta, ensure_ascii=False) + "\n")
            for ent in entities:
                f.write(json.dumps({
                    "type": "entity",
                    "id": ent.id, "name": ent.name, "entity_type": ent.type,
                    "aliases": ent.aliases,
                    "quote": (ent.props or {}).get("quote"),
                    "sources": [{"doc_id": s.doc_id, "chunk_id": s.chunk_id} for s in ent.sources],
                }, ensure_ascii=False) + "\n")
            for rel in relations:
                f.write(json.dumps({
                    "type": "relation",
                    "id": rel.id, "relation_type": rel.type,
                    "source": rel.from_entity_id, "target": rel.to_entity_id,
                    "confidence": rel.confidence,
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
        output_path = self._write_artifact(collection_name, entities, relations, ExtractStats(dry_run=self.dry_run))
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
