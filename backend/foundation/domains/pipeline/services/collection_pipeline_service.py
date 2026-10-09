"""
集合资源管理服务层
提供查询、详情、更新、删除功能
"""
import logging
from typing import Optional

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.engine.vector.collection.factory import CollectionStrategyFactory
from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.pipeline.schemas.req.collection_req import CollectionCreate
from foundation.domains.pipeline.schemas.resp.collection_resp import (
    CollectionInfo,
    CollectionListResponse,
)
from foundation.domains.pipeline.services.collection_resource_service import (
    CollectionMetadataService,
)

logger = logging.getLogger(__name__)

# 父子切块在向量库中的关联字段定义；所有 RAG Collection 默认声明这些可空
# 字段，使普通切块和父子切块产物可以写入同一个严格 Schema。"string" 在
# Milvus（别名→VARCHAR）与 DashVector（str/string）的类型映射中均有效，
# Chroma metadata 本身 schema-free。
#
# chunk_level / parent_id 为必需的父子关联字段；child_start / child_end
# 为可选增强字段（子块正文在父块全文中的精确字符偏移），用于检索阶段父块
# 窗口截取直接定位命中位置，避免运行时用字符串查找猜测位置（不可靠，
# 匹配失败会静默退化为从父块头部截取）。"int64" 同时兼容 Milvus 原生类型
# 与 DashVector 别名（见 dashvector.py type_map）。
PARENT_CHILD_SCHEMA_FIELDS = [
    {"name": "chunk_level", "type": "string", "nullable": True},
    {"name": "parent_id", "type": "string", "nullable": True},
    {"name": "child_start", "type": "int64", "nullable": True},
    {"name": "child_end", "type": "int64", "nullable": True},
]


class CollectionService:
    """集合资源管理服务层 - 提供查询、详情、更新、删除功能"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def _get_strategy(self, provider: str, vector_db_name: str):
        """获取对应的集合管理策略实例"""
        stmt = select(VectorDatabase).where(
            and_(
                VectorDatabase.provider == provider,
                VectorDatabase.vector_db_name == vector_db_name
            )
        )
        result = await self.session.execute(stmt)
        vector_db = result.scalar_one_or_none()

        if not vector_db:
            raise ValueError(f"未找到向量数据库配置: {provider}/{vector_db_name}")

        if not vector_db.enable:
            raise ValueError(f"向量数据库 {provider}/{vector_db_name} 未启用")

        # 转换 parameters 列表为字典
        config = {}
        if isinstance(vector_db.parameters, list):
            for param in vector_db.parameters:
                name = param.get("name")
                value = param.get("value")
                if value is None or value == "":
                    value = param.get("default")
                if name:
                    config[name] = value
        else:
            config = vector_db.parameters

        return CollectionStrategyFactory.get_strategy(vector_db_name, config)

    async def create_collection(self, provider: str, vector_db_name: str, data: CollectionCreate) -> CollectionInfo:
        """创建集合

        建表与 enable_hybrid_search 落盘强一致：metadata 写入失败时回滚向量库侧的集合，
        避免出现 "向量库带 sparse 字段但 metadata 记 hybrid=False" 的不一致（入库流程
        会因此漏写稀疏向量，导致查询召回为零）。
        """
        strategy = await self._get_strategy(provider, vector_db_name)
        index_type = data.parameters.get('index_type') if data.parameters else None

        # 固定声明父子关联字段且允许为空：普通切块无需填写，父子切块也无需
        # 依赖动态字段或建表时的额外开关。
        existing_names = {f.get("name") for f in (data.schema_fields or [])}
        for field_def in PARENT_CHILD_SCHEMA_FIELDS:
            if field_def["name"] not in existing_names:
                data.schema_fields.append(dict(field_def))

        result = strategy.create_collection(data, index_type=index_type)

        if data.enable_hybrid_search or data.enable_parent_child:
            try:
                metadata_service = CollectionMetadataService(self.session)
                if data.enable_hybrid_search:
                    await metadata_service.set_hybrid_flag(
                        provider=provider,
                        vector_db_name=vector_db_name,
                        collection_name=data.name,
                        enable_hybrid_search=True,
                        dimension=data.dimension,
                    )
                if data.enable_parent_child:
                    await metadata_service.set_parent_child_flag(
                        provider=provider,
                        vector_db_name=vector_db_name,
                        collection_name=data.name,
                        enable_parent_child=True,
                        dimension=data.dimension,
                    )
            except Exception as e:
                logger.error(
                    "[集合创建] 集合标志（hybrid/parent_child）落盘失败，回滚已创建集合 provider=%s vdb=%s name=%s 错误=%s",
                    provider, vector_db_name, data.name, e,
                )
                try:
                    strategy.delete_collection(data.name)
                except Exception as rollback_err:
                    logger.error(
                        "[集合创建] 回滚 delete_collection 失败 provider=%s vdb=%s name=%s 错误=%s；请手动清理",
                        provider, vector_db_name, data.name, rollback_err,
                    )
                raise RuntimeError(
                    f"集合 '{data.name}' 元数据写入失败已回滚: {e}"
                ) from e
        return result

    async def list_collections(
        self,
        provider: str,
        vector_db_name: str,
        page: int = 1,
        page_size: int = 20,
        include_stats: bool = False,
        exclude_graph_derived: bool = False,
    ) -> CollectionListResponse:
        """分页查询集合。下拉框传 include_stats=False，避免远端逐集合 stats。

        exclude_graph_derived=True 时剔除图谱流程自动创建的 ``{graph_id}_graphrag``
        摘要集合（知识库选择场景用）；过滤发生在分页之后，total 按本页剔除数扣减
        （单页选择场景精确，多页管理场景不开启本参数）。
        """
        strategy = await self._get_strategy(provider, vector_db_name)
        result = strategy.list_collections(page, page_size, include_stats=include_stats)

        if exclude_graph_derived:
            from foundation.domains.graph.services.vector_index import (
                is_graph_derived_collection,
            )

            before = len(result.items)
            result.items = [
                c for c in result.items if not is_graph_derived_collection(c.name)
            ]
            removed = before - len(result.items)
            if removed:
                result.pagination.total = max(0, result.pagination.total - removed)

        metadata_service = CollectionMetadataService(self.session)
        await metadata_service.attach_metadata_to_collections(result.items, provider, vector_db_name)

        return result

    async def get_collection(
        self, provider: str, vector_db_name: str, name: str
    ) -> Optional[CollectionInfo]:
        """获取集合详情"""
        strategy = await self._get_strategy(provider, vector_db_name)
        collection = strategy.get_collection(name)

        if collection:
            metadata_service = CollectionMetadataService(self.session)
            collection = await metadata_service.attach_metadata_to_collection(
                collection, provider, vector_db_name
            )

        return collection

    async def delete_collection(self, provider: str, vector_db_name: str, name: str) -> bool:
        """删除集合"""
        strategy = await self._get_strategy(provider, vector_db_name)

        deleted = strategy.delete_collection(name)

        if deleted:
            metadata_service = CollectionMetadataService(self.session)
            try:
                await metadata_service.delete_collection_metadata(provider, vector_db_name, name)
            except Exception as e:
                logger.warning(
                    "删除 Collection metadata 失败, provider=%s, vdb=%s, name=%s, 错误=%s",
                    provider, vector_db_name, name, e,
                )

            # 图谱资产联动清理：清图 + 产物登记失效 + 抽取缓存失效
            try:
                from foundation.domains.graph.services.build.cleanup import (
                    cleanup_graph_for_collection,
                )

                cleanup = await cleanup_graph_for_collection(self.session, name)
                logger.info(
                    "图谱联动清理完成 collection=%s 清图=%s 登记=%s",
                    name, cleanup.get("graph_cleared"), cleanup.get("artifacts_deleted"),
                )
            except Exception as e:
                logger.warning(
                    "图谱联动清理失败 collection=%s 错误=%s", name, e
                )

        return deleted
