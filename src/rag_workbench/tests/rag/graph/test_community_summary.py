"""社区摘要服务单测（G3）：上下文组装 / 提示词渲染 / LLM+缓存幂等。"""
import json
from types import SimpleNamespace

from rag_workbench.engine.graph.models import Community, Entity, Relation, Source
import rag_workbench.rag.services.graph.community_summary_service as svc

SRC = Source(doc_id="d1", chunk_id="c1", quote="依据")


def _entities_relations():
    entities = [
        Entity(id="a", name="甲", type="人物", props={"description": "描述甲"}, sources=[SRC]),
        Entity(id="b", name="乙", type="组织", sources=[SRC]),
    ]
    relations = [
        Relation(id="r1", type="任职", from_entity_id="a", to_entity_id="b", sources=[SRC]),
    ]
    return entities, relations


def test_build_community_context_ranks_and_truncates():
    entities, relations = _entities_relations()
    community = Community(id="c0", level=0, entity_ids=["a", "b"])
    ent_block, rel_block = svc.build_community_context(community, entities, relations)
    assert "甲（人物）：描述甲" in ent_block
    assert "乙（组织）" in ent_block
    assert "a -[任职]-> b" in rel_block


def test_render_prompts_fills_type21_variables():
    entities, relations = _entities_relations()
    service = svc.CommunitySummaryService(llm_config=SimpleNamespace(provider="p", model_name="m"))
    community = Community(id="c0", level=0, entity_ids=["a", "b"])
    system, user = service.render_prompts(community, entities, relations)
    assert "c0" in user and "{{community_entities}}" not in user
    assert "甲（人物）" in user


async def test_summarize_llm_and_cache_idempotent(monkeypatch):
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
            return SimpleNamespace(content=json.dumps(
                {"title": "中美经贸摩擦", "summary": "该社区围绕中美经贸议题展开。"},
                ensure_ascii=False,
            ))

    monkeypatch.setattr("rag_workbench.engine.llm.runnable.LLMRunnable", _Runnable)
    entities, relations = _entities_relations()
    service = svc.CommunitySummaryService(
        llm_config=SimpleNamespace(provider="p", model_name="m"), cache=_Cache()
    )
    community = Community(id="c0", level=0, entity_ids=["a", "b"])
    result = await service.summarize(community, entities, relations)
    again = await service.summarize(community, entities, relations)
    assert result["title"] == "中美经贸摩擦" and result["summary"]
    assert again == result
    assert len(calls) == 1, "同社区重摘要应命中缓存（scene=graph_summary）"


async def test_summarize_empty_output_returns_empty(monkeypatch):
    class _Runnable:
        def __init__(self, *a, **kw):
            pass

        async def ainvoke(self, messages):
            return SimpleNamespace(content='{"title": "x"}')  # 缺 summary

    monkeypatch.setattr("rag_workbench.engine.llm.runnable.LLMRunnable", _Runnable)
    entities, relations = _entities_relations()
    service = svc.CommunitySummaryService(
        llm_config=SimpleNamespace(provider="p", model_name="m")
    )
    result = await service.summarize(
        Community(id="c0", level=0, entity_ids=["a"]), entities, relations
    )
    assert result == {"title": "", "summary": ""}
