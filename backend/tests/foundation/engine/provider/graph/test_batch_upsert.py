"""批量入图路由测试：适配层应整单提交给存储的批量接口。"""

from foundation.engine.provider.graph.models import Entity, Relation, Source
from foundation.engine.provider.graph.domain_adapter import GraphDomainAdapter
from tests.foundation.engine.provider.graph.storage_fake import InMemoryGraphStorage

GID = "kb"


def _src(chunk: str) -> Source:
    return Source(doc_id="d1", chunk_id=chunk, quote="q")


class _RecordingStorage(InMemoryGraphStorage):
    """模拟真批量后端：批量接口直接整批写库（不退化调单条）。"""

    def __init__(self):
        super().__init__()
        self.node_batches: list = []
        self.edge_batches: list = []
        self.single_node_calls = 0
        self.single_edge_calls = 0

    def upsert_nodes(self, graph_id, nodes):
        self.node_batches.append(list(nodes or []))
        graph = self._graph(graph_id)
        for node_id, data in nodes or []:
            graph["nodes"][node_id] = dict(data)

    def upsert_edges(self, graph_id, edges):
        self.edge_batches.append(list(edges or []))
        graph = self._graph(graph_id)
        for edge_id, source_id, target_id, data in edges or []:
            graph["edges"][edge_id] = {
                "source_id": source_id,
                "target_id": target_id,
                **dict(data),
            }

    def upsert_node(self, graph_id, node_id, data):
        self.single_node_calls += 1
        super().upsert_node(graph_id, node_id, data)

    def upsert_edge(self, graph_id, edge_id, source_id, target_id, data):
        self.single_edge_calls += 1
        super().upsert_edge(graph_id, edge_id, source_id, target_id, data)


def test_adapter_routes_through_batch_methods():
    storage = _RecordingStorage()
    adapter = GraphDomainAdapter(storage)

    adapter.upsert_entities(GID, [
        Entity(id="a", name="甲", type="人物", aliases=[], props={"quote": "甲"},
               sources=[_src("c1")]),
        Entity(id="b", name="乙", type="人物", aliases=["乙某"], props={},
               sources=[_src("c2")]),
    ])
    adapter.upsert_relations(GID, [
        Relation(id="r1", type="师承", from_entity_id="a", to_entity_id="b",
                 props={"strength": 8}, sources=[_src("c1")], confidence=0.9),
    ])

    # 整单批量：各一次；不逐条
    assert len(storage.node_batches) == 1 and len(storage.node_batches[0]) == 2
    assert len(storage.edge_batches) == 1 and len(storage.edge_batches[0]) == 1
    assert storage.single_node_calls == 0 and storage.single_edge_calls == 0

    # 数据经批量路径正确落库（读回语义与逐条一致）
    a = storage.get_node(GID, "a")
    assert a["props"]["quote"] == "甲" and a["name"] == "甲"
    edges = storage.get_node_edges(GID, "a")
    assert len(edges) == 1
    assert edges[0].data["type"] == "师承"
    assert edges[0].data["props"]["strength"] == 8
    assert edges[0].data["sources"][0]["chunk_id"] == "c1"


def test_batch_upsert_is_idempotent_on_rerun():
    storage = _RecordingStorage()
    adapter = GraphDomainAdapter(storage)
    ents = [
        Entity(id="a", name="甲", type="人物", aliases=[], props={}, sources=[_src("c1")]),
        Entity(id="b", name="乙", type="人物", aliases=[], props={}, sources=[_src("c1")]),
    ]
    rels = [Relation(id="r1", type="师承", from_entity_id="a", to_entity_id="b",
                     props={}, sources=[_src("c1")], confidence=1.0)]
    # 重跑两次验证幂等：重复 upsert 不产生重复边
    for _ in range(2):
        adapter.upsert_entities(GID, ents)
        adapter.upsert_relations(GID, rels)
    assert storage.get_node(GID, "a")["name"] == "甲"
    assert len(storage.node_batches) == 2
    assert len(storage.get_node_edges(GID, "a")) == 1
