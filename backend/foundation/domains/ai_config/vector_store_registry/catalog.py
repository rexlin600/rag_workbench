"""向量数据库类型目录。

对齐 Tencent/WeKnora 的 ``GET /api/v1/vector-stores/types`` 契约：
每个类型带 ``connection_fields`` / ``index_fields`` 字段 schema
（name/type/required/sensitive/default/description，数值字段支持 min/max/enum），
前端据此动态渲染注册表单，后端用作防御性校验。

敏感字段口径：``sensitive=true`` 的字段（password / api_key / 与其成对的
username）不在表单中出现、不允许明文落 ``parameters``，统一经
``credential_id`` 托管到凭据库（AES-GCM 加密）；连接地址类字段（host /
port / endpoint / addr）为部署配置，保持明文。

与 WeKnora 的差异：
- ``postgresql`` 作为内置默认类型进入目录（use_default_connection=True），
  连接信息即本服务启动所连的 PostgreSQL（pgvector），不可删除；
- 不提供 Chroma / OpenSearch / Weaviate / Doris（已从产品支持范围剔除，
  见 ``REMOVED_TYPES``）；
- ``runtime_ready`` 标记检索引擎（collection/search/store 三件套）是否已适配：
  postgresql 与 milvus 已就绪，其余类型当前支持注册与连接测试，
  检索引擎按 WeKnora 对应实现逐步补齐。
"""

from __future__ import annotations

import threading
from typing import Any

# 内置默认向量库的保留标识（ai_vector_databases 的 provider / vector_db_name）
BUILTIN_POSTGRES_PROVIDER = "PostgreSQL"
BUILTIN_POSTGRES_DB_NAME = "PostgreSQL"
BUILTIN_KEY = (BUILTIN_POSTGRES_PROVIDER, BUILTIN_POSTGRES_DB_NAME)

# 已从支持范围剔除的类型：目录不展示、列表过滤、工厂不再注册
#（chroma 为首批剔除；2026-10 二批剔除 opensearch/weaviate/doris，
#  保留口径见 catalog_sync_service.EXCLUDED_PROVIDERS）
REMOVED_TYPES = {"chroma", "opensearch", "weaviate", "doris"}

# 常用嵌入维度档位（pymilvus / dashvector 等官方均接受任意正整数，
# 此处收敛为常用档位 + enum 校验；enum 取数值与 type=number 口径一致）
DIMENSION_ENUM = [384, 768, 1024, 1536, 2048, 3072]

# 字段名 → 表单行中文标签（前端 parseConnField 按 label 优先渲染；
# 跨类型同名字段共享同一翻译，技术专名保留英文混排）
_ZH_LABELS = {
    # 连接字段
    "host": "主机",
    "port": "端口",
    "http_port": "HTTP 端口",
    "addr": "服务地址",
    "endpoint": "接入点地址",
    "database": "数据库名",
    "db_name": "数据库名",
    "username": "用户名",
    "password": "密码",
    "api_key": "API 密钥",
    "secure": "TLS 加密",
    "use_tls": "TLS 加密",
    "insecure_skip_verify": "跳过证书校验",
    "scheme": "访问协议",
    "grpc_address": "gRPC 地址",
    # 索引字段
    "dimension": "向量维度",
    "metric_type": "距离度量",
    "metric": "距离度量",
    "distance": "距离度量",
    "similarity": "距离度量",
    "space_type": "距离空间",
    "index_type": "索引类型",
    "dtype": "向量数据类型",
    "quantize_type": "量化类型",
    "index_name": "索引名",
    "collection_name": "集合名",
    "collection_prefix": "集合名前缀",
    "shard_number": "分片数",
    "shards_num": "分片数",
    "desired_shard_count": "分片数",
    "number_of_shards": "分片数",
    "buckets_num": "分桶数",
    "replication_factor": "副本数",
    "replica_number": "副本数",
    "number_of_replicas": "副本数",
    "replication_num": "副本数",
    "hnsw_m": "HNSW 图度（M）",
    "hnsw_ef_construction": "HNSW 建图候选",
    "hnsw_ef_search": "HNSW 检索候选",
    "knn_engine": "k-NN 引擎",
}

_FIELD_DEFAULTS = {
    "type": "string",
    "required": False,
    "sensitive": False,
}


def _field(name: str, **kw: Any) -> dict[str, Any]:
    """字段 schema 与缺省值定义（label 默认取中文名录，可按调用覆盖）。"""
    field = {"name": name, "label": _ZH_LABELS.get(name, name), **_FIELD_DEFAULTS}
    field.update(kw)
    return field


def _builtin_types() -> list[dict[str, Any]]:
    return [
        {
            "type": "postgresql",
            "display_name": "PostgreSQL",
            "builtin": True,
            "use_default_connection": True,
            "runtime_ready": True,
            "engine": "pgvector",
            "description": "默认向量数据库：本服务启动连接的 PostgreSQL（pgvector 扩展）。"
                           "连接信息默认继承服务配置，无需填写；亦可用于注册独立实例。",
            "connection_fields": [
                _field("host", required=False, description="主机（留空则使用本服务 DATABASE_URL）"),
                _field("port", type="number", required=False, default=5432, description="端口"),
                _field("database", required=False, description="数据库名"),
                _field("username", required=False, sensitive=True, description="用户名（与密码成对，托管凭据库）"),
                _field("password", required=False, sensitive=True, description="密码（托管凭据库）"),
            ],
            "index_fields": [
                _field("dimension", type="number", required=True, default=768,
                       enum=DIMENSION_ENUM, description="向量维度（建集合时的默认值，pgvector 建表必填）"),
                _field("metric_type", required=False, default="COSINE",
                       enum=["COSINE", "L2", "IP"], description="默认距离度量（建集合时可覆盖）"),
            ],
        },
    ]


def _registry_types() -> list[dict[str, Any]]:
    """基础类型清单（剔除 REMOVED_TYPES 所列类型）。"""
    return [
        {
            "type": "elasticsearch",
            "display_name": "Elasticsearch",
            "builtin": False,
            "runtime_ready": False,
            "description": "Elasticsearch 8.x dense_vector / knn 检索",
            "connection_fields": [
                _field("addr", required=True, default="http://localhost:9200", description="URL"),
                _field("username", required=False, sensitive=True, description="Username（与密码成对，托管凭据库）"),
                _field("password", required=False, sensitive=True, description="Password（托管凭据库）"),
                _field("insecure_skip_verify", type="boolean", required=False, default=False,
                       description="跳过 TLS 证书校验（仅自签名开发集群）"),
            ],
            "index_fields": [
                _field("index_name", required=False, default="foundation", description="Index Name"),
                _field("dimension", type="number", required=True, default=768,
                       enum=DIMENSION_ENUM, description="dense_vector 维度（建索引后不可改）"),
                _field("similarity", required=False, default="cosine",
                       enum=["cosine", "l2_norm", "dot_product", "max_inner_product"],
                       description="距离度量（需 index=true 的 knn 检索）"),
                _field("number_of_shards", type="number", required=False, default=4, min=1, max=64, description="Shards"),
                _field("number_of_replicas", type="number", required=False, default=1, min=0, max=10, description="Replicas"),
                _field("hnsw_m", type="number", required=False, default=16, min=2, max=100, immutable=True,
                       description="HNSW 图度（M），建索引后不可变"),
                _field("hnsw_ef_construction", type="number", required=False, default=100, min=2, max=4096, immutable=True,
                       description="HNSW 建索引候选列表"),
            ],
        },
        {
            "type": "qdrant",
            "display_name": "Qdrant",
            "builtin": False,
            "runtime_ready": False,
            "description": "Qdrant 向量数据库（gRPC/HTTP）",
            "connection_fields": [
                _field("host", required=True, default="localhost", description="Host"),
                _field("port", type="number", required=False, default=6334,
                       description="端口（REST 6333；6334 为 gRPC，连接测试按 REST 6333 探测）"),
                _field("api_key", required=False, sensitive=True, description="API Key"),
                _field("use_tls", type="boolean", required=False, default=False, description="Use TLS"),
            ],
            "index_fields": [
                _field("collection_prefix", required=False, default="foundation_embeddings", description="Collection Prefix"),
                _field("dimension", type="number", required=True, default=768,
                       enum=DIMENSION_ENUM, description="向量维度（VectorParams.size，建集合必填）"),
                _field("distance", required=False, default="Cosine",
                       enum=["Cosine", "Dot", "Euclid", "Manhattan"], description="距离度量"),
                _field("shard_number", type="number", required=False, default=1, min=1, description="Shard Number"),
                _field("replication_factor", type="number", required=False, default=1, min=1, description="Replication Factor"),
            ],
        },
        {
            "type": "milvus",
            "display_name": "Milvus",
            "builtin": False,
            "runtime_ready": True,
            # 引擎级混合检索能力（BM25 稀疏 + 向量 RRF 融合）；实例写入时据此
            # 派生 hybrid_support，避免实例行被错误登记为 none 后 KB 能力位失效
            "hybrid_support": "native",
            "description": "Milvus / Zilliz Cloud（已适配检索引擎）",
            "connection_fields": [
                _field("host", required=True, default="localhost", description="Host"),
                _field("port", type="number", required=False, default=19530, description="Port"),
                _field("db_name", required=False, default="default", description="Database Name"),
                _field("username", required=False, sensitive=True, description="Username（与密码成对，托管凭据库）"),
                _field("password", required=False, sensitive=True, description="Password"),
                _field("secure", type="boolean", required=False, default=False, description="Use TLS"),
            ],
            "index_fields": [
                _field("dimension", type="number", required=True, default=768,
                       enum=DIMENSION_ENUM, description="向量维度（建集合时的默认值）"),
                _field("metric_type", required=True, default="COSINE",
                       enum=["COSINE", "L2", "IP"], description="距离度量类型"),
                _field("index_type", required=False, default="AUTOINDEX",
                       enum=["AUTOINDEX", "HNSW", "IVF_FLAT", "FLAT"],
                       description="索引类型（建集合默认值；AUTOINDEX 由 Milvus 自动选型）"),
            ],
        },
        {
            "type": "dashvector",
            "display_name": "DashVector",
            "builtin": False,
            "runtime_ready": True,
            "hybrid_support": "native",
            "description": "阿里云 DashVector 全托管向量数据库（已适配检索引擎）。"
                           "动态 Schema：建集合时声明 fields_schema 过滤字段，写入未声明字段自动扩展",
            "connection_fields": [
                _field("endpoint", required=True,
                       default="https://dashvector.cn-hangzhou.aliyuncs.com",
                       description="DashVector 接入点地址"),
                _field("api_key", required=True, sensitive=True, description="Api-Key"),
            ],
            "index_fields": [
                _field("dimension", type="number", required=True, default=768,
                       enum=DIMENSION_ENUM, description="向量维度（建集合时的默认值）"),
                _field("metric", required=False, default="cosine",
                       enum=["cosine", "dotproduct", "euclidean"],
                       description="距离度量方式（开启混合检索的集合将强制 dotproduct）"),
                _field("dtype", required=False, default="float", enum=["float", "int"],
                       description="向量数据类型（建集合默认值；float 双精度 / int 省内存）"),
                _field("quantize_type", required=False, enum=["FLOAT16", "INT8"],
                       description="量化类型（建集合默认值，透传 extra_params；不填=不量化）"),
            ],
        },
        {
            "type": "tencent_vectordb",
            "display_name": "Tencent VectorDB",
            "builtin": False,
            "runtime_ready": False,
            "description": "腾讯云向量数据库 Tencent Cloud VectorDB",
            "connection_fields": [
                _field("addr", required=True, default="http://localhost:8080", description="Address"),
                _field("username", required=True, sensitive=True, description="Username（与 API Key 成对，托管凭据库）"),
                _field("api_key", required=True, sensitive=True, description="API Key"),
                _field("database", required=False, default="foundation", description="Database"),
            ],
            "index_fields": [
                _field("collection_name", required=False, default="foundation_embeddings", description="Collection Name"),
                _field("dimension", type="number", required=True, default=768,
                       enum=DIMENSION_ENUM, description="向量维度（VectorIndex 必填）"),
                _field("metric_type", required=False, default="COSINE",
                       enum=["COSINE", "IP", "L2"], description="距离度量（VectorIndex）"),
                _field("shards_num", type="number", required=False, default=1, min=1, max=100, description="Shards"),
                _field("replica_number", type="number", required=False, default=1, min=0, description="Replicas"),
            ],
        },
    ]


class VectorStoreCatalogService:
    """向量数据库类型目录（进程内单例，数据为常量）。"""

    def __init__(self) -> None:
        self._types: list[dict[str, Any]] = _builtin_types() + _registry_types()
        self._by_type: dict[str, dict[str, Any]] = {t["type"]: t for t in self._types}

    def list_types(self, include_builtin: bool = True) -> list[dict[str, Any]]:
        """类型清单（目录顺序：内置默认在前）。"""
        if include_builtin:
            return [dict(t) for t in self._types]
        return [dict(t) for t in self._types if not t.get("builtin")]

    def get_type(self, type_name: str | None) -> dict[str, Any] | None:
        if not type_name:
            return None
        return self._by_type.get(type_name.strip().lower())

    def is_builtin_identity(self, provider: str, vector_db_name: str) -> bool:
        """是否内置默认库的保留标识（不可删除）。"""
        return (
            (provider or "").strip().lower() == BUILTIN_POSTGRES_PROVIDER.lower()
            and (vector_db_name or "").strip().lower() == BUILTIN_POSTGRES_DB_NAME.lower()
        )

    def is_removed_type(self, type_name: str | None) -> bool:
        return (type_name or "").strip().lower() in REMOVED_TYPES

    def sensitive_field_names(self, type_name: str | None) -> set[str]:
        """该类型标记 ``sensitive`` 的字段名集合（连接 + 索引字段）。

        敏感字段（password / api_key / 与其成对的 username）不允许明文落
        ``ai_vector_databases.parameters``，只准经 ``credential_id`` 托管到
        凭据库；保存校验与存量迁移共用本集合做切分依据。
        """
        entry = self.get_type(type_name)
        if not entry:
            return set()
        names: set[str] = set()
        for group in ("connection_fields", "index_fields"):
            for field in entry.get(group) or []:
                if isinstance(field, dict) and field.get("sensitive") and field.get("name"):
                    names.add(str(field["name"]))
        return names


_SERVICE: VectorStoreCatalogService | None = None
_LOCK = threading.Lock()


def get_vector_store_catalog_service() -> VectorStoreCatalogService:
    global _SERVICE
    with _LOCK:
        if _SERVICE is None:
            _SERVICE = VectorStoreCatalogService()
        return _SERVICE
