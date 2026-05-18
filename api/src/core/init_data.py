"""
初始化默认数据
包括默认的向量数据库配置等
"""

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.logging import setup_logger
from src.models.vector_database import VectorDatabase

logger = setup_logger(__name__)

_MILVUS_DEFAULT_PARAMS = [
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
        "name": "db_name",
        "label": "数据库名称",
        "type": "string",
        "required": False,
        "default": "default",
        "value": "default",
        "description": "Milvus 数据库名称，留空使用默认数据库",
        "placeholder": "default"
    },
    {
        "name": "timeout",
        "label": "连接超时（秒）",
        "type": "number",
        "required": False,
        "default": 30,
        "value": 30,
        "description": "连接超时时间，单位秒，默认 30 秒",
        "placeholder": "30"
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
]

_CHROMA_DEFAULT_PARAMS = [
    {
        "name": "mode",
        "label": "运行模式",
        "type": "select",
        "required": True,
        "default": "local",
        "value": "local",
        "options": [
            {"label": "本地持久化模式（推荐）", "value": "local"},
            {"label": "HTTP 远程服务模式", "value": "http"}
        ],
        "description": "local: 数据存储在本地文件系统；http: 连接远程 Chroma 服务"
    },
    {
        "name": "data_path",
        "label": "数据存储路径",
        "type": "string",
        "required": False,
        "default": "",
        "value": "",
        "description": "本地模式下的数据持久化目录，留空使用系统默认目录",
        "placeholder": "留空使用默认目录"
    },
    {
        "name": "host",
        "label": "服务器地址",
        "type": "string",
        "required": False,
        "default": "localhost",
        "value": "localhost",
        "description": "HTTP 模式下的 Chroma 服务器地址",
        "placeholder": "localhost"
    },
    {
        "name": "port",
        "label": "服务端口",
        "type": "number",
        "required": False,
        "default": 8000,
        "value": 8000,
        "description": "HTTP 模式下的 Chroma 服务端口，默认 8000",
        "placeholder": "8000"
    }
]


async def _patch_missing_params(
    session: AsyncSession,
    record: VectorDatabase,
    all_params: list,
) -> None:
    """为已有记录补充缺失的参数项（不覆盖已有值）。"""
    existing_names = {p["name"] for p in (record.parameters or [])}
    additions = [p for p in all_params if p["name"] not in existing_names]
    if not additions:
        return
    updated = list(record.parameters or []) + additions
    await session.execute(
        update(VectorDatabase)
        .where(VectorDatabase.id == record.id)
        .values(parameters=updated)
    )
    await session.commit()
    logger.info(f"已为 {record.vector_db_name} 补充参数: {[p['name'] for p in additions]}")


async def init_default_vector_databases(session: AsyncSession) -> None:
    """初始化默认的向量数据库配置（Milvus + Chroma）。"""
    # --- Milvus ---
    stmt = select(VectorDatabase).where(
        VectorDatabase.provider == "Zilliz",
        VectorDatabase.vector_db_name == "Milvus"
    )
    result = await session.execute(stmt)
    existing_milvus = result.scalar_one_or_none()

    if not existing_milvus:
        session.add(VectorDatabase(
            provider="Zilliz",
            provider_display_name="Zilliz",
            vector_db_name="Milvus",
            vector_db_display_name="Milvus (Docker)",
            description="Milvus 向量数据库，通过 Docker 部署，支持高性能向量检索",
            is_local=True,
            parameters=_MILVUS_DEFAULT_PARAMS,
            enable=True
        ))
        await session.commit()
    else:
        await _patch_missing_params(session, existing_milvus, _MILVUS_DEFAULT_PARAMS)

    # --- Chroma ---
    stmt = select(VectorDatabase).where(
        VectorDatabase.provider == "Chroma",
        VectorDatabase.vector_db_name == "Chroma"
    )
    result = await session.execute(stmt)
    existing_chroma = result.scalar_one_or_none()

    if not existing_chroma:
        session.add(VectorDatabase(
            provider="Chroma",
            provider_display_name="Chroma",
            vector_db_name="Chroma",
            vector_db_display_name="Chroma (本地/HTTP)",
            description="Chroma 向量数据库，支持本地持久化模式和 HTTP 远程服务模式",
            is_local=True,
            parameters=_CHROMA_DEFAULT_PARAMS,
            enable=True
        ))
        await session.commit()
    else:
        await _patch_missing_params(session, existing_chroma, _CHROMA_DEFAULT_PARAMS)


async def init_all_default_data(session: AsyncSession) -> None:
    """初始化所有默认数据。"""
    try:
        await init_default_vector_databases(session)
    except Exception as e:
        logger.error(f"初始化默认数据失败: {str(e)}")
        raise
