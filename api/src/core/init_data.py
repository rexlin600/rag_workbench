"""
初始化默认数据
包括默认的向量数据库配置等
"""

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from src.models.vector_database import VectorDatabase
from src.core.logger import setup_logger

logger = setup_logger(__name__)


async def init_default_vector_databases(session: AsyncSession) -> None:
    """
    初始化默认的向量数据库配置
    仅创建 Milvus Standalone (Docker 部署)
    """
    # 检查并创建 Milvus Standalone 配置
    stmt = select(VectorDatabase).where(
        VectorDatabase.provider == "milvus",
        VectorDatabase.vector_db_name == "milvus_standalone"
    )
    result = await session.execute(stmt)
    existing_standalone = result.scalar_one_or_none()

    if not existing_standalone:
        # 创建 Milvus Standalone 默认配置（Docker 部署）
        milvus_standalone = VectorDatabase(
            provider="milvus",
            provider_display_name="Milvus",
            vector_db_name="milvus_standalone",
            vector_db_display_name="Milvus Standalone (Docker)",
            description="Milvus Standalone 向量数据库，通过 Docker 部署，支持高性能向量检索",
            is_local=True,
            parameters=[
                {
                    "name": "host",
                    "label": "服务器地址",
                    "type": "string",
                    "required": True,
                    "default": "localhost",
                    "value": "localhost",
                    "description": "Milvus 服务器地址，Docker 部署默认为 localhost",
                    "placeholder": "localhost"
                },
                {
                    "name": "port",
                    "label": "服务端口",
                    "type": "number",
                    "required": True,
                    "default": 19530,
                    "value": 19530,
                    "description": "Milvus gRPC 端口，默认 19530",
                    "placeholder": "19530"
                },
                {
                    "name": "user",
                    "label": "用户名",
                    "type": "string",
                    "required": False,
                    "default": "",
                    "value": "",
                    "description": "Milvus 用户名（可选）",
                    "placeholder": "留空表示不使用认证"
                },
                {
                    "name": "password",
                    "label": "密码",
                    "type": "password",
                    "required": False,
                    "default": "",
                    "value": "",
                    "description": "Milvus 密码（可选）",
                    "placeholder": "留空表示不使用认证"
                },
                {
                    "name": "index_type",
                    "label": "索引类型",
                    "type": "select",
                    "required": False,
                    "default": "HNSW",
                    "value": "HNSW",
                    "options": [
                        {"label": "HNSW (推荐/高性能)", "value": "HNSW"},
                        {"label": "FLAT (精准/小数据量)", "value": "FLAT"},
                        {"label": "IVF_FLAT (大数据量)", "value": "IVF_FLAT"},
                        {"label": "IVF_SQ8 (压缩/节省内存)", "value": "IVF_SQ8"},
                        {"label": "IVF_PQ (高压缩)", "value": "IVF_PQ"}
                    ],
                    "description": "向量索引类型。HNSW 适合大多数场景，FLAT 适合小数据量精准搜索"
                }
            ],
            enable=True
        )
        session.add(milvus_standalone)
        await session.commit()
        logger.info("成功创建 Milvus Standalone 默认配置")
    else:
        logger.info("Milvus Standalone 配置已存在，跳过初始化")


async def init_all_default_data(session: AsyncSession) -> None:
    """
    初始化所有默认数据
    """
    logger.info("开始初始化默认数据...")

    try:
        await init_default_vector_databases(session)
        logger.info("默认数据初始化完成")
    except Exception as e:
        logger.error(f"初始化默认数据失败: {str(e)}")
        raise
