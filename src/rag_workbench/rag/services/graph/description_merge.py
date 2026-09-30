"""实体多源描述合并（G3 / GraphRAG P3.5，对齐 MS finalize 语义）。

MS GraphRAG ``summarize_descriptions``：同一实体在各文本单元的描述先去重
排序；合并后 token 不超 ``max_input_length``（MS 默认 1600）时直接拼接，
超限才 LLM 压缩为单一描述。本模块同款语义（分隔符用中文分号），LLM 结果
经 rag_llm_cache（scene=graph_description）幂等缓存——提示词含全部原始
描述，重跑零成本。
"""
from __future__ import annotations

import hashlib
import json
import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple

from rag_workbench.rag.services.graph.graph_extract_service import parse_llm_json

logger = logging.getLogger(__name__)

SCENE = "graph_description"
DEFAULT_MAX_INPUT_TOKENS = 1600  # MS summarize_descriptions.max_input_length 同值


def _estimate_tokens(text: str) -> int:
    # 与 qa_service._estimate_tokens_from_chars 同口径（中文 ~3 字符/token）
    return max(len(text or "") // 3, 1) if text else 0

_DESC_MERGE_SYSTEM = (
    "你是知识图谱索引器。同一实体在多个来源中被分别描述，请把它们合并为"
    "一段信息完整、不重复、不发散的中文实体描述；只保留与实体直接相关的"
    "事实，不要推测。输出 JSON：{\"description\": \"合并后的描述\"}。"
)
_DESC_MERGE_USER = "实体名：{name}\n多来源描述：\n{descriptions}\n\n输出合并后的单一描述。"


def collect_entity_descriptions(
    artifact_paths: Sequence[str],
) -> Dict[str, Dict[str, Any]]:
    """扫描图谱抽取产物 JSONL，按实体 id 聚合多来源描述。

    返回 ``{entity_id: {"name": str, "descriptions": [str]}}``（已去重排序）。
    """
    merged: Dict[str, Tuple[str, List[str], set]] = {}
    for path in artifact_paths or []:
        try:
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        row = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if row.get("type") != "entity":
                        continue
                    eid = str(row.get("id") or "")
                    desc = str(row.get("description") or "").strip()
                    if not eid or not desc:
                        continue
                    name, descs, seen = merged.get(eid) or (
                        str(row.get("name") or eid), [], set()
                    )
                    if desc not in seen:
                        seen.add(desc)
                        descs.append(desc)
                    merged[eid] = (name, descs, seen)
        except OSError as e:
            logger.warning("[描述合并] 产物读取失败 path=%s 错误=%s", path, e)
    return {
        eid: {"name": name, "descriptions": sorted(descs, key=lambda d: (len(d), d))}
        for eid, (name, descs, _seen) in merged.items()
    }


class DescriptionMerger:
    """合并器：不超限拼接（零 LLM 成本），超限 LLM 压缩（缓存幂等）。"""

    def __init__(
        self,
        llm_config: Any = None,
        llm_parameters: Optional[Dict[str, Any]] = None,
        cache: Any = None,
        max_input_tokens: int = DEFAULT_MAX_INPUT_TOKENS,
    ):
        self.llm_config = llm_config
        self.llm_parameters = dict(llm_parameters or {})
        self.cache = cache
        self.max_input_tokens = int(max_input_tokens or DEFAULT_MAX_INPUT_TOKENS)
        self.model_identity = (
            f"{getattr(llm_config, 'provider', '')}/{getattr(llm_config, 'model_name', '')}"
            if llm_config is not None
            else ""
        )

    async def merge(self, entity_id: str, name: str, descriptions: Sequence[str]) -> str:
        """合并单一实体的多源描述；单源直接透传。"""
        unique = sorted({str(d).strip() for d in descriptions if str(d).strip()})
        if not unique:
            return ""
        if len(unique) == 1:
            return unique[0]
        joined = "；".join(unique)
        if _estimate_tokens(joined) <= self.max_input_tokens:
            return joined
        return await self._summarize(entity_id, name, unique)

    async def _summarize(self, entity_id: str, name: str, descriptions: Sequence[str]) -> str:
        from rag_workbench.engine.llm.factory import split_runtime_overrides
        from rag_workbench.engine.llm.runnable import LLMRunnable

        system = _DESC_MERGE_SYSTEM
        user = _DESC_MERGE_USER.format(
            name=name, descriptions="\n".join(f"- {d}" for d in descriptions)
        )
        prompt_text = system + "\n" + user
        if self.cache is not None:
            cached = await self.cache.get(SCENE, self.model_identity, prompt_text)
            if cached is not None:
                return str(cached.get("description") or "")
        defaults, provider_extra, extra_headers = split_runtime_overrides(self.llm_parameters)
        defaults = {**defaults, "response_format": {"type": "json_object"}}
        runtime_overrides: Dict[str, Any] = {"default_parameters": defaults}
        if provider_extra:
            runtime_overrides["provider_extra"] = provider_extra
        if extra_headers:
            runtime_overrides["extra_headers"] = extra_headers
        runnable = LLMRunnable(
            self.llm_config, fresh_model=True, runtime_params=runtime_overrides
        )
        response = await runnable.ainvoke([
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ])
        data = parse_llm_json(response.content)
        summary = str(data.get("description") or "").strip()
        if self.cache is not None and summary:
            await self.cache.put(
                SCENE,
                self.model_identity,
                prompt_text,
                {"description": summary},
                source_refs=[{"doc_id": f"entity:{entity_id}", "chunk_id": ""}],
                content_hash=hashlib.sha256(
                    "\x00".join(descriptions).encode("utf-8")
                ).hexdigest()[:32],
            )
        return summary
