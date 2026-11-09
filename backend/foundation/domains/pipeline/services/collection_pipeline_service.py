"""
集合资源管理服务层
提供查询、详情、更新、删除功能

阶段 4（kb_collection_metadata 退役）：集合事实源转为「向量库实查 + 知识域
manifest」。create/delete 不再写登记表（远端建集合/删除 + 图谱联动清理保留）；
get/list 的嵌入模型信息经 CollectionFactsService 从 KB 归属（manifest + 直配
绑定）拼装，无归属集合保持向量库策略层原样。
"""
import logging

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.api import build_vector_config
from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.pipeline.schemas.req.collection_req import CollectionCreate
from foundation.domains.pipeline.schemas.resp.collection_resp import (
    CollectionInfo,
    CollectionListResponse,
)
from foundation.domains.pipeline.services.collection_facts_service import (
    CollectionFactsService,
)
from foundation.engine.provider.vector.collection.factory import CollectionStrategyFactory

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

        # parameters 键值 + credential_id（敏感参数由策略经凭据链解密）
        config = build_vector_config(vector_db)

        return CollectionStrategyFactory.get_strategy(vector_db.engine_type, config)

    async def create_collection(self, provider: str, vector_db_name: str, data: CollectionCreate) -> CollectionInfo:
        """创建集合（仅向量库侧；集合能力位事实源为 KB manifest/实查，不再登记）"""
        strategy = await self._get_strategy(provider, vector_db_name)
        index_type = data.parameters.get('index_type') if data.parameters else None

        # 固定声明父子关联字段且允许为空：普通切块无需填写，父子切块也无需
        # 依赖动态字段或建表时的额外开关。
        existing_names = {f.get("name") for f in (data.schema_fields or [])}
        for field_def in PARENT_CHILD_SCHEMA_FIELDS:
            if field_def["name"] not in existing_names:
                data.schema_fields.append(dict(field_def))

        return strategy.create_collection(data, index_type=index_type)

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

        await CollectionFactsService(self.session).attach_embedding_usage(
            result.items, provider, vector_db_name
        )

        return result

    async def get_collection(
        self, provider: str, vector_db_name: str, name: str
    ) -> CollectionInfo | None:
        """获取集合详情"""
        strategy = await self._get_strategy(provider, vector_db_name)
        collection = strategy.get_collection(name)

        if collection:
            await CollectionFactsService(self.session).attach_embedding_usage(
                [collection], provider, vector_db_name
            )

        return collection

    async def delete_collection(self, provider: str, vector_db_name: str, name: str) -> bool:
        """删除集合（远端删除 + 图谱联动清理；登记表已退役无本地登记可删）"""
        strategy = await self._get_strategy(provider, vector_db_name)

        deleted = strategy.delete_collection(name)

        if deleted:
            # 图谱资产联动清理：清图 + 产物登记失效 + 抽取缓存失效
            try:
                from foundation.domains.graph.services.build.cleanup import (
                    cleanup_graph_for_collection,
                )

                cleanup = await cleanup_graph_for_collection(self.session, name)
                logger.info(
                    "[加工管道] 图谱联动清理完成 collection=%s 清图=%s 登记=%s",
                    name, cleanup.get("graph_cleared"), cleanup.get("artifacts_deleted"),
                )
            except Exception as e:
                logger.warning(
                    "[加工管道] 图谱联动清理失败 collection=%s 错误=%s", name, e
                )

        return deleted
