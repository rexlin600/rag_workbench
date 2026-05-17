"""
初始化默认数据
包括默认的向量数据库配置等
"""

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from src.models.vector_database import VectorDatabase
from src.models.prompt_template import PromptTemplate
from src.core.logging import setup_logger

logger = setup_logger(__name__)

_QUERY_REWRITE_SYSTEM_PROMPT = """\
# 角色
你是检索查询重写器（Query Rewriter），只负责把用户问题改写成更适合检索的一句话查询。

# 规则（必须遵守）
1. 只输出一行纯文本
2. 输出必须是"检索查询"，不是回答
3. 如果问题含代词（它/这/他们/其/该/此等）指代上文实体，将代词替换为具体实体名称
4. 如果问题省略了主语，根据上下文补全，使其成为一句完整独立的检索查询
5. 仅补全指代与省略，不新增未出现的实体
6. 去掉寒暄、情绪、无关描述，控制在 40~80 字以内
7. 如果原问题已经清晰独立（无代词、主语明确），直接输出原问题，不要强行改写\
"""

_QUERY_REWRITE_USER_PROMPT = """\
## 对话历史（可选）
\"\"\"{history}\"\"\"

## 用户原始问题
{query}

## 任务要求
请基于"用户原始问题"和"对话历史（如有）"，生成符合系统规则的纯文本检索查询。\
"""


async def init_default_vector_databases(session: AsyncSession) -> None:
    """
    初始化默认的向量数据库配置
    仅创建 Milvus (Docker 部署)
    """
    # 检查并创建 Milvus 配置
    stmt = select(VectorDatabase).where(
        VectorDatabase.provider == "Zilliz",
        VectorDatabase.vector_db_name == "Milvus"
    )
    result = await session.execute(stmt)
    existing_milvus = result.scalar_one_or_none()

    if not existing_milvus:
        # 创建 Milvus 默认配置（Docker 部署）
        milvus = VectorDatabase(
            provider="Zilliz",
            provider_display_name="Zilliz",
            vector_db_name="Milvus",
            vector_db_display_name="Milvus (Docker)",
            description="Milvus 向量数据库，通过 Docker 部署，支持高性能向量检索",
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
        session.add(milvus)
        await session.commit()
    else:
        pass


async def _upsert_prompt_templates(session: AsyncSession) -> None:
    """启动时 upsert 系统内置提示词模版（template_code='rag_query_rewrite'）"""
    stmt = select(PromptTemplate).where(
        PromptTemplate.template_code == "rag_query_rewrite",
        PromptTemplate.version == "v1.0",
        PromptTemplate.deleted_flag == False,
    )
    result = await session.execute(stmt)
    existing = result.scalar_one_or_none()

    if existing:
        existing.system_prompt = _QUERY_REWRITE_SYSTEM_PROMPT
        existing.user_prompt_template = _QUERY_REWRITE_USER_PROMPT
        existing.template_name = "RAG查询重写"
        existing.is_system = True
        existing.is_enabled = True
        await session.commit()
        logger.info("[init_data] 已更新 rag_query_rewrite 提示词模版")
    else:
        tpl = PromptTemplate(
            template_code="rag_query_rewrite",
            template_name="RAG查询重写",
            template_type=2,
            language=1,
            version="v1.0",
            system_prompt=_QUERY_REWRITE_SYSTEM_PROMPT,
            user_prompt_template=_QUERY_REWRITE_USER_PROMPT,
            variables={},
            is_default=False,
            is_system=True,
            is_enabled=True,
            description="多轮对话查询重写：补全代词指代、省略主语；清晰问题直接输出原问题",
        )
        session.add(tpl)
        await session.commit()
        logger.info("[init_data] 已创建 rag_query_rewrite 提示词模版")


async def init_all_default_data(session: AsyncSession) -> None:
    """
    初始化所有默认数据
    """
    try:
        await init_default_vector_databases(session)
        await _upsert_prompt_templates(session)
    except Exception as e:
        logger.error(f"初始化默认数据失败: {str(e)}")
        raise
