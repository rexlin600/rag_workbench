"""MilvusClient-only adapter for the legacy strategy response shape.

The vector strategies predate PyMilvus 3 and consume ``Collection``-like
objects.  This adapter deliberately implements only the operations used by
those strategies, delegating every RPC to :class:`pymilvus.MilvusClient`.
It prevents deprecated ORM connections and collections from reaching runtime
while allowing the surrounding result-mapping code to remain stable.
"""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Dict, List


_CLIENTS: Dict[str, Any] = {}


def register_milvus_client(alias: str, client: Any) -> None:
    _CLIENTS[alias] = client


def _field(field: Dict[str, Any]) -> SimpleNamespace:
    params = field.get("params") or {}
    return SimpleNamespace(
        name=field.get("name"),
        dtype=field.get("type"),
        params=params,
        dim=params.get("dim"),
        is_primary=bool(field.get("is_primary", False)),
        auto_id=bool(field.get("auto_id", False)),
        nullable=bool(field.get("nullable", False)),
        is_function_output=bool(field.get("is_function_output", False)),
    )


class MilvusClientCollection:
    """A small Collection-shaped facade backed exclusively by MilvusClient."""

    def __init__(self, name: str, schema: Any = None, using: str = "default", **kwargs: Any):
        try:
            self.client = _CLIENTS[using]
        except KeyError as exc:
            raise RuntimeError(f"MilvusClient alias not registered: {using}") from exc
        self.name = name
        if schema is not None:
            self.client.create_collection(collection_name=name, schema=schema, **kwargs)

    @property
    def schema(self) -> SimpleNamespace:
        description = self.client.describe_collection(collection_name=self.name)
        return SimpleNamespace(
            fields=[_field(field) for field in description.get("fields", [])],
            enable_dynamic_field=bool(description.get("enable_dynamic_field", False)),
            functions=description.get("functions", []),
        )

    @property
    def indexes(self) -> List[SimpleNamespace]:
        indexes = []
        for index_name in self.client.list_indexes(collection_name=self.name):
            info = self.client.describe_index(collection_name=self.name, index_name=index_name)
            indexes.append(SimpleNamespace(
                field_name=info.get("field_name"),
                index_type=info.get("index_type"),
                metric_type=info.get("metric_type"),
                params=info,
            ))
        return indexes

    @property
    def num_entities(self) -> int:
        return int(self.client.get_collection_stats(collection_name=self.name).get("row_count", 0))

    def load(self, **kwargs: Any) -> None:
        self.client.load_collection(collection_name=self.name, **kwargs)

    def release(self, **kwargs: Any) -> None:
        self.client.release_collection(collection_name=self.name, **kwargs)

    def flush(self, **kwargs: Any) -> None:
        self.client.flush(collection_name=self.name, **kwargs)

    def insert(self, data: List[Dict[str, Any]], **kwargs: Any) -> SimpleNamespace:
        result = self.client.insert(collection_name=self.name, data=data, **kwargs)
        return SimpleNamespace(insert_count=result.get("insert_count", len(data)), primary_keys=result.get("ids", []))

    def query(self, expr: str = "", **kwargs: Any) -> List[Dict[str, Any]]:
        return self.client.query(collection_name=self.name, filter=expr, **kwargs)

    def delete(self, expr: str = "", **kwargs: Any) -> SimpleNamespace:
        result = self.client.delete(collection_name=self.name, filter=expr, **kwargs)
        return SimpleNamespace(delete_count=result.get("delete_count", 0))

    def create_index(self, field_name: str, index_params: Dict[str, Any], **kwargs: Any) -> None:
        params = self.client.prepare_index_params()
        params.add_index(field_name=field_name, **index_params)
        self.client.create_index(collection_name=self.name, index_params=params, **kwargs)

    def search(self, data: List[Any], anns_field: str, param: Dict[str, Any], limit: int, expr: str = "", **kwargs: Any) -> List[List[SimpleNamespace]]:
        response = self.client.search(
            collection_name=self.name,
            data=data,
            anns_field=anns_field,
            search_params=param,
            limit=limit,
            filter=expr,
            **kwargs,
        )
        def _hit(item: Dict[str, Any]) -> SimpleNamespace:
            # MilvusClient returns the stored fields as a dict under ``entity``.
            # The existing result mappers access these fields with getattr(), as
            # they did for ORM Hit.entity, so retain that contract here.
            raw_entity = item.get("entity", item)
            entity_data = dict(raw_entity) if isinstance(raw_entity, dict) else {}
            if item.get("id") is not None:
                entity_data.setdefault("id", item["id"])

            return SimpleNamespace(
                id=item.get("id"),
                distance=item.get("distance"),
                score=item.get("distance"),
                entity=SimpleNamespace(**entity_data),
            )

        return [[_hit(item) for item in hits] for hits in response]
