"""P3.5 描述合并单测（G3）：对齐 MS summarize_descriptions 语义。"""
import json
from types import SimpleNamespace

from rag_workbench.rag.services.graph.description_merge import (
    DescriptionMerger,
    collect_entity_descriptions,
)


def _artifact(tmp_path, rows):
    path = tmp_path / "graph.jsonl"
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"type": "metadata", "id": "a1"}) + "\n")
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return str(path)


def test_collect_aggregates_multi_source_descriptions(tmp_path):
    path = _artifact(tmp_path, [
        {"type": "entity", "id": "e1", "name": "甲", "description": "描述一"},
        {"type": "entity", "id": "e1", "name": "甲", "description": "描述二"},
        {"type": "entity", "id": "e1", "name": "甲", "description": "描述一"},  # 去重
        {"type": "entity", "id": "e2", "name": "乙"},  # 无描述跳过
        {"type": "relation", "id": "r1", "source": "e1", "target": "e2"},
    ])
    collected = collect_entity_descriptions([path])
    assert set(collected) == {"e1"}
    assert collected["e1"]["name"] == "甲"
    assert collected["e1"]["descriptions"] == ["描述一", "描述二"]


async def test_single_source_passthrough_and_concat():
    merger = DescriptionMerger()
    assert await merger.merge("e1", "甲", ["唯一描述"]) == "唯一描述"
    # 两条短描述：零 LLM 直接拼接（MS 不超限拼接路径）
    merged = await merger.merge("e1", "甲", ["描述一", "描述二"])
    assert merged == "描述一；描述二"


async def test_over_limit_triggers_llm_summarize_with_cache(monkeypatch):
    calls = []

    class _Cache:
        def __init__(self):
            self.store = {}

        async def get(self, scene, model_identity, prompt):
            return self.store.get(prompt)

        async def put(self, scene, model_identity, prompt, data, **kw):
            self.store[prompt] = data

    class _Runnable:
        def __init__(self, *a, **kw):
            pass

        async def ainvoke(self, messages):
            calls.append(messages)
            return SimpleNamespace(
                content=json.dumps({"description": "LLM 合并描述"}, ensure_ascii=False)
            )

    # LLMRunnable 在函数体内 import：桩必须打到源模块
    monkeypatch.setattr("rag_workbench.engine.llm.runnable.LLMRunnable", _Runnable)

    from rag_workbench.rag.services.graph.description_merge import DescriptionMerger

    long_descs = [f"第{i}个来源的较长描述" * 150 for i in range(4)]  # 拼接超 1600 token 阈值
    llm = SimpleNamespace(provider="p", model_name="m")
    merger = DescriptionMerger(llm_config=llm, cache=_Cache())
    first = await merger.merge("e1", "甲", long_descs)
    assert first == "LLM 合并描述"
    assert len(calls) == 1

    # 二次合并命中缓存：不再调 LLM
    second = await merger.merge("e1", "甲", long_descs)
    assert second == "LLM 合并描述"
    assert len(calls) == 1
