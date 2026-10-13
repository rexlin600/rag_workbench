"""跨域查询端口（事件只通知不传数据，回查走 Port）。"""

from __future__ import annotations

from typing import Protocol

from foundation.contracts.types import CollectionInfo


class ModelCatalogPort(Protocol):
    """模型目录快照查询（qa 域解析模型能力/价格用，禁直读 model_management 内部）。"""

    async def get_model(self, model_key: str) -> dict | None: ...

    async def list_providers(self) -> list[dict]: ...


class ArtifactQueryPort(Protocol):
    """管线产物查询（graph/eval 域判定产物就绪用）。"""

    async def latest_artifact(self, doc_id: str, stage: str) -> dict | None: ...

    async def collection_artifacts(self, collection: str) -> list[dict]: ...


class QAQueryPort(Protocol):
    """问答查询端口（eval-runner 同链路复现用：HTTP 回打 core 的进程内对应物）。"""

    async def answer(
        self,
        question: str,
        *,
        library_ref_keys: list[str] | None = None,
        preset_id: int | None = None,
        runtime_overrides: dict | None = None,
        force_rag: bool | None = None,
        retrieval_snapshot: dict | None = None,
    ) -> dict: ...


class GraphStatusPort(Protocol):
    """图谱就绪状态（pipeline/qa 域判断可用性，禁直查 graph 域内部）。"""

    async def status(self, collection: str) -> dict: ...

    async def ready_collections(self) -> list[CollectionInfo]: ...
