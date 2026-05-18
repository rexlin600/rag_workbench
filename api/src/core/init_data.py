"""
初始化默认数据
包括默认的向量数据库注册记录（连接参数通过 .env 配置）
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.logging import setup_logger
from src.models.vector_database import VectorDatabase

logger = setup_logger(__name__)


async def init_default_vector_databases(session: AsyncSession) -> None:
    """注册默认向量数据库记录（Milvus + Chroma）。连接参数在 .env 中配置。"""
    # --- Milvus ---
    result = await session.execute(
        select(VectorDatabase).where(
            VectorDatabase.provider == "Zilliz",
            VectorDatabase.vector_db_name == "Milvus",
        )
    )
    if not result.scalar_one_or_none():
        session.add(VectorDatabase(
            provider="Zilliz",
            provider_display_name="Zilliz",
            vector_db_name="Milvus",
            vector_db_display_name="Milvus (Docker)",
            description="Milvus 向量数据库，通过 Docker 部署。连接参数通过 MILVUS_* 环境变量配置。",
            is_local=True,
            parameters=[],
            enable=True,
        ))
        await session.commit()

    # --- Chroma ---
    result = await session.execute(
        select(VectorDatabase).where(
            VectorDatabase.provider == "Chroma",
            VectorDatabase.vector_db_name == "Chroma",
        )
    )
    if not result.scalar_one_or_none():
        session.add(VectorDatabase(
            provider="Chroma",
            provider_display_name="Chroma",
            vector_db_name="Chroma",
            vector_db_display_name="Chroma",
            # chromadb 与项目依赖的 bcrypt<4 存在冲突，不包含在默认 extras 中。
            # 需手动安装后在系统设置中启用：pip install "chromadb>=0.5.0"
            description="Chroma 向量数据库，支持本地持久化和 HTTP 远程模式。需手动安装 chromadb 并在设置中启用。连接参数通过 CHROMA_* 环境变量配置。",
            is_local=True,
            parameters=[],
            enable=False,
        ))
        await session.commit()


async def init_all_default_data(session: AsyncSession) -> None:
    """初始化所有默认数据。"""
    try:
        await init_default_vector_databases(session)
    except Exception as e:
        logger.error(f"初始化默认数据失败: {str(e)}")
        raise
