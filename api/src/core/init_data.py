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
    包括 Milvus Lite 本地数据库
    """
    # 检查是否已存在 Milvus Lite 配置
    stmt = select(VectorDatabase).where(
        VectorDatabase.provider == "milvus",
        VectorDatabase.vector_db_name == "milvus_lite"
    )
    result = await session.execute(stmt)
    existing = result.scalar_one_or_none()

    if existing:
        logger.info("Milvus Lite 配置已存在，跳过初始化")
        return

    # 创建 Milvus Lite 默认配置
    milvus_lite = VectorDatabase(
        provider="milvus",
        provider_display_name="Milvus",
        vector_db_name="milvus_lite",
        vector_db_display_name="Milvus Lite (本地)",
        description="Milvus Lite 轻量级向量数据库，使用本地文件存储，无需 Docker 部署",
        is_local=True,
        parameters=[
            {
                "name": "endpoint",
                "label": "数据库文件路径",
                "type": "string",
                "required": True,
                "default": "./db/milvus_lite.db",
                "value": "./db/milvus_lite.db",
                "description": "Milvus Lite 数据库文件路径，相对于 api 目录",
                "placeholder": "./db/milvus_lite.db"
            },
            {
                "name": "index_type",
                "label": "索引类型",
                "type": "select",
                "required": False,
                "default": "FLAT",
                "value": "FLAT",
                "options": [
                    {"label": "FLAT (默认/精准)", "value": "FLAT"},
                    {"label": "IVF_FLAT (仅大数据量生效)", "value": "IVF_FLAT"}
                ],
                "description": "Milvus Lite 仅支持 FLAT 和 IVF_FLAT。数据量 < 10万时即使选 IVF_FLAT 也会回退为 FLAT。"
            }
        ],
        enable=True
    )

    session.add(milvus_lite)
    await session.commit()
    logger.info("成功创建 Milvus Lite 默认配置")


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
