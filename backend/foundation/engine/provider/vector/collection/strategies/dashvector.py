import logging
from typing import Any

from foundation.domains.pipeline.schemas.req.collection_req import CollectionCreate
from foundation.domains.pipeline.schemas.resp.collection_resp import (
    CollectionInfo,
    CollectionListResponse,
)
from foundation.domains.pipeline.schemas.resp.pagination_resp import PaginationInfo
from foundation.engine.provider.vector.collection.base import BaseCollectionStrategy

logger = logging.getLogger(__name__)

class DashVectorCollectionStrategy(BaseCollectionStrategy):
    """DashVector 集合管理策略"""

    def __init__(self, provider_config: dict[str, Any]):
        super().__init__(provider_config)
        self._client = None
        self._connection_error = None
        self.dashvector = None
        # 不在初始化时检查库，而是在实际使用时检查

    @property
    def client(self):
        """懒加载客户端"""
        if self._client is None:
            self._client = self._init_client()
        return self._client

    def check_connection(self) -> tuple[bool, str]:
        """
        检查 DashVector 连接状态

        Returns:
            Tuple[bool, str]: (是否连接成功, 错误信息或成功信息)
        """
        if self._connection_error:
            return False, self._connection_error

        # 首先检查库是否安装
        if self.dashvector is None:
            try:
                import dashvector
                self.dashvector = dashvector
            except ImportError:
                error_msg = "未安装 dashvector 库，请安装: pip install dashvector"
                self._connection_error = error_msg
                return False, error_msg

        try:
            # 尝试初始化客户端
            client = self.client
            # 尝试列出集合来验证连接
            resp = client.list()
            if resp:
                return True, "成功连接到 DashVector"
            else:
                error_msg = f"DashVector 连接失败: {getattr(resp, 'message', 'Unknown error')}"
                self._connection_error = error_msg
                return False, error_msg
        except Exception as e:
            error_msg = f"连接 DashVector 失败: {e!s}"
            self._connection_error = error_msg
            return False, error_msg

    def _init_client(self):
        """初始化 DashVector 客户端"""
        # 检查库是否安装
        if self.dashvector is None:
            try:
                import dashvector
                self.dashvector = dashvector
            except ImportError:
                raise RuntimeError("未安装 dashvector 库，请安装: pip install dashvector") from None

        import os
        # 1. Api-Key 凭据库唯一合法源：credential_id 显式绑定（无厂商兜底、
        #    无配置行明文 Key）；环境变量/配置行密钥不是密钥来源。
        from foundation.engine.provider.credentials import resolve_runtime_credential

        cred = resolve_runtime_credential(
            {
                "credential_id": self.config.get("credential_id"),
                "provider": "dashvector",
            }
        ) or {}
        api_key = cred.get("api_key")

        # 2. Endpoint（部署配置，非密钥）：凭据库 endpoint > 配置行
        endpoint = (
            cred.get("endpoint")
            or self.config.get("DASHVECTOR_ENDPOINT")
            or self.config.get("endpoint")
        )

        if not api_key or not endpoint:
            logger.error("[向量适配] DashVector 初始化失败：缺失 Api-Key 或 Endpoint api_key=%s endpoint=%s",
                         'OK' if api_key else 'MISSING', 'OK' if endpoint else 'MISSING')

            raise ValueError(
                "DashVector 需要 Api-Key 与 Endpoint：请在向量库配置中绑定凭据"
                "（到凭据库创建厂商为 dashvector 的凭据，可同时填写接入点地址）"
            )

        timeout = float(self.config.get("timeout", 30.0))
        return self.dashvector.Client(api_key=api_key, endpoint=endpoint, timeout=timeout)

    def list_collections(
        self, page: int = 1, page_size: int = 20, include_stats: bool = False
    ) -> CollectionListResponse:
        """分页查询集合列表。默认只 describe，不逐个 stats，避免远端 N+1。"""
        try:
            resp = self.client.list()
        except Exception as e:
            err = str(e)
            if "deadline exceeded" in err.lower() or "timeout" in err.lower():
                raise RuntimeError(f"DashVector 连接超时，请检查网络或增大 timeout 配置（当前默认 30s）: {err}") from None
            raise RuntimeError(f"查询 DashVector 集合列表失败: {err}") from None
        if not resp:
            raise RuntimeError(f"查询 DashVector 集合列表失败: {resp.message}")

        all_names = resp.output
        total = len(all_names)

        start = (page - 1) * page_size
        end = start + page_size
        paged_names = all_names[start:end]

        items = []
        for name in paged_names:
            try:
                info = self.get_collection(name, include_stats=include_stats)
                if info:
                    items.append(info)
            except Exception as e:
                logger.warning("[向量适配] 获取集合 '%s' 详情失败，跳过 错误=%s", name, e)

        total_pages = (total + page_size - 1) // page_size if total > 0 else 0

        return CollectionListResponse(
            items=items,
            pagination=PaginationInfo(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=total_pages
            )
        )

    def create_collection(self, data: CollectionCreate, index_type: str = None) -> CollectionInfo:
        """
        新增集合（支持预定义 Schema、多向量、稀疏向量、量化、超时）

        参考：https://help.aliyun.com/document_detail/2510242.html
        DashVector 支持的 Python 数据类型：str, float, int, bool, long
        """
        # P1: 字段数硬性限制 ≤ 64（DashVector）
        MAX_FIELDS = 64
        if data.schema_fields and len(data.schema_fields) > MAX_FIELDS:
            raise ValueError(
                f"DashVector 单个集合最多支持 {MAX_FIELDS} 个预定义字段，"
                f"当前传入 {len(data.schema_fields)} 个"
            )

        # DashVector 通过 fields_schema 字典预定义字段类型
        # 格式：{'name': str, 'weight': float, 'age': int, 'total': long}
        fields_schema = {}

        if data.schema_fields and len(data.schema_fields) > 0:
            # 类型映射：前端类型 -> Python 类型
            # 参考：https://help.aliyun.com/document_detail/2510228.html
            # 列表类型不支持 Schema Free，必须预定义

            # 基础类型映射
            type_map = {
                # 字符串类型
                "str": str,
                "string": str,
                # 整数类型（32位，范围 -2,147,483,648 ~ 2,147,483,647）
                "int": int,
                # 长整数类型（64位，范围 -2^63 ~ 2^63-1）
                "long": int,
                "int64": int,  # 与 Milvus DataType 命名对齐的别名
                # 浮点类型
                "float": float,
                # 布尔类型
                "bool": bool,
            }

            # 列表类型映射（需要使用 typing.List）
            list_type_map = {
                "list[str]": list[str],
                "list[int]": list[int],
                "list[long]": list[int],   # Python 的 int 就是 long
                "list[float]": list[float],
                "list[bool]": list[bool],
            }

            for f in data.schema_fields:
                f_name = f.get("name")
                f_type_str = f.get("type", "").lower()

                if not f_name:
                    logger.warning("[向量适配] 跳过没有名称的字段定义")
                    continue

                # 先尝试列表类型匹配
                python_type = list_type_map.get(f_type_str)

                # 如果不是列表类型，尝试基础类型匹配
                if not python_type:
                    python_type = type_map.get(f_type_str)

                if not python_type:
                    logger.warning("[向量适配] 未知的字段类型 '%s'，跳过字段 '%s'", f_type_str, f_name)
                    continue

                fields_schema[f_name] = python_type

        ALLOWED_METRICS = {"cosine", "dotproduct", "euclidean"}

        # 本系统统一度量码（COSINE/IP/L2）→ DashVector SDK 度量名映射：
        # IP 即 dotproduct（DashVector 下唯一支持稀疏检索的度量），L2 即 euclidean。
        # 缺失映射时 IP/L2 会被静默回落 cosine，导致度量与检索语义不一致。
        METRIC_ALIASES = {
            "cosine": "cosine",
            "ip": "dotproduct",
            "innerproduct": "dotproduct",
            "dotproduct": "dotproduct",
            "l2": "euclidean",
            "euclidean": "euclidean",
        }

        def _norm_metric(raw: str | None, default: str = "cosine") -> str:
            v = METRIC_ALIASES.get((raw or default).strip().lower(), "")
            if v not in ALLOWED_METRICS:
                logger.warning("[DashVector 建表] 未知度量 %s，回落为 %s", raw, default)
                v = default
            return v

        def _norm_dtype(raw: str | None):
            if not raw:
                return None
            v = str(raw).upper()
            if v == "INT":
                return int
            if v == "FLOAT":
                return float
            return None

        # 顶层 dtype/quantize_type/timeout 优先于 parameters[*] 透传值；
        # 向量库注册参数（strategy.config 的 index 键）作第三级默认——
        # 注册表单「新建集合时的默认值」由此真正进入消费链
        top_dtype = (
            data.dtype
            or data.parameters.get("dtype")
            or self.config.get("dtype")
            or data.vector_type
        )
        top_quant = (
            data.quantize_type
            or data.parameters.get("quantize_type")
            or self.config.get("quantize_type")
        )
        top_timeout = (
            data.timeout
            if data.timeout is not None
            else data.parameters.get("timeout")
            if data.parameters.get("timeout") is not None
            else self.config.get("timeout")
        )

        # 构建基础创建参数（始终走 DashVector 单向量姿势）
        create_params: dict[str, Any] = {"name": data.name}
        if fields_schema:
            create_params["fields_schema"] = fields_schema
        if top_timeout is not None:
            create_params["timeout"] = top_timeout

        # extra_params 承载 quantize_type（SDK 1.0 推荐方式）
        extra_params: dict[str, Any] = {}
        if top_quant:
            extra_params["quantize_type"] = top_quant

        # ── 单稠密集合（含 enable_hybrid_search 的 legacy 隐式单稀疏） ──────
        # 阿里云文档明确：「多向量不支持仅有1条稠密向量+1条稀疏向量collection的建立，
        # 如有此需求，请创建单向量Collection，度量方式选内积。」
        # 因此 hybrid 走单向量 + metric=dotproduct，服务端隐式接受 Doc.sparse_vector
        # 与 query.sparse_vector 触发稠密+稀疏融合排序。
        dv_metric = _norm_metric(data.metric_type)
        if data.enable_hybrid_search and dv_metric != "dotproduct":
            logger.info(
                "[DashVector 建表] enable_hybrid_search=true，将度量从 %s 强制改为 dotproduct",
                dv_metric,
            )
            dv_metric = "dotproduct"
        create_params["dimension"] = data.dimension
        create_params["metric"] = dv_metric

        dt = _norm_dtype(top_dtype)
        if dt is not None:
            create_params["dtype"] = dt

        if data.enable_hybrid_search:
            logger.info(
                "[DashVector 建表] hybrid：metric=dotproduct，单向量集合隐式支持 sparse_vector；"
                "入库时 Doc(sparse_vector={...})，检索时 query(sparse_vector={...}) 即可"
            )

        if extra_params:
            create_params["extra_params"] = extra_params

        # 创建集合
        resp = self.client.create(**create_params)

        if not resp:
            raise RuntimeError(f"创建 DashVector 集合失败: {resp.message}")

        # 获取集合信息并添加嵌入模型信息
        collection_info = self.get_collection(data.name)
        # 添加嵌入模型信息（这些信息不存储在 DashVector 中，但在创建时记录）
        collection_info.embedding_provider = data.embedding_provider
        collection_info.embedding_model = data.embedding_model
        return collection_info

    def delete_collection(self, name: str) -> bool:
        """删除集合"""
        resp = self.client.delete(name)
        return bool(resp)

    def get_collection(self, name: str, include_stats: bool = True) -> CollectionInfo | None:
        """获取集合详情。列表场景可传 include_stats=False，跳过 get+stats。"""
        try:
            resp_desc = self.client.describe(name)

            if not resp_desc:
                 logger.warning("[向量适配] DashVector describe failed for '%s'", name)
                 return None

            if hasattr(resp_desc, 'code') and resp_desc.code != 0:
                 logger.warning("[向量适配] DashVector describe error code=%s message=%s", resp_desc.code, getattr(resp_desc, 'message', ''))
                 return None

            meta = resp_desc.output
            if not meta:
                logger.warning("[向量适配] DashVector describe output is empty for '%s'", name)
                return None

            count = None
            if include_stats:
                count = 0
                try:
                    collection = self.client.get(name)
                    if collection:
                        resp_stats = collection.stats()
                        if resp_stats and resp_stats.output:
                            count = getattr(resp_stats.output, 'total_doc_count', 0)
                except Exception as e:
                    logger.warning("[向量适配] Failed to get stats for collection '%s' 错误=%s", name, e)

            fields_schema = {}
            raw_schema = getattr(meta, 'fields_schema', {})
            if raw_schema:
                for k, v in raw_schema.items():
                    fields_schema[k] = str(v)

            def safe_attr(obj, attr, default):
                try:
                    return getattr(obj, attr, default)
                except Exception:
                    return default

            return CollectionInfo(
                name=safe_attr(meta, 'name', name),
                dimension=safe_attr(meta, 'dimension', 0),
                vector_type="FLOAT",
                metric_type=safe_attr(meta, 'metric', 'cosine'),
                index_type="Managed",
                status=str(safe_attr(meta, 'status', 'SERVING')),
                count=int(count) if count is not None else None,
                fields_schema=fields_schema,
            )

        except Exception as e:
            exception_name = type(e).__name__.lower()
            error_msg = str(e).lower()
            if any(keyword in exception_name or keyword in error_msg for keyword in [
                "collectionnotexists", "notexist", "notfound", "not exist", "not found", "does not exist"
            ]):
                logger.warning("[向量适配] Collection %s not found (exception) 错误=%s", name, e)
                return None

            logger.error("[向量适配] Error getting collection info for '%s' 错误=%s", name, e)
            raise e
