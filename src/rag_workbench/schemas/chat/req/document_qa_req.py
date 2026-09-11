from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DocumentQARequest(BaseModel):
    """文档知识问答请求"""

    provider: str = Field(..., description="向量数据库提供商")
    vector_db_name: str = Field(..., description="向量数据库名称")
    collection_name: str = Field(..., description="集合名称")
    question: str = Field(..., description="用户问题", min_length=1)
    session_id: Optional[int] = Field(None, description="会话 ID（可选）")
    embedding_provider: str = Field(..., description="嵌入模型提供商")
    embedding_model: str = Field(..., description="嵌入模型名称")
    dimension: Optional[int] = Field(None, description="向量维度")
    top_k: int = Field(5, ge=1, le=1000, description="召回数量 Top-K，上限与问答编排 retrieve_n 一致")
    threshold: Optional[float] = Field(None, ge=0.0, le=1.0, description="相似度阈值")
    filter_expression: Optional[str] = Field(None, description="过滤表达式")
    metric_type: Optional[str] = Field("COSINE", description="相似度度量类型")
    search_params: Optional[Dict[str, Any]] = Field(None, description="额外的搜索参数")
    output_fields: Optional[List[str]] = Field(None, description="输出字段列表")
    partition_names: Optional[List[str]] = Field(None, description="分区名称列表")
    consistency_level: Optional[str] = Field(None, description="一致性级别")
    timeout: Optional[float] = Field(None, ge=0, description="搜索超时时间（秒）")
    offset: Optional[int] = Field(None, ge=0, description="分页偏移量")
    rerank_provider: Optional[str] = Field(None, description="Rerank 模型供应商")
    rerank_model: Optional[str] = Field(None, description="Rerank 模型名称")
    recall_top_k: Optional[int] = Field(10, ge=1, le=1000, description="召回数量")
    rerank_top_n: Optional[int] = Field(5, ge=1, le=200, description="Rerank 后返回的数量")
    rerank_threshold: Optional[float] = Field(None, ge=0.0, le=1.0, description="Rerank 相似度阈值")
    prompt_template_mode: str = Field("system", description="提示词模式")
    prompt_template_id: Optional[int] = Field(None, description="系统模板 ID")
    llm_provider: Optional[str] = Field(None, description="LLM 供应商（手动覆盖时提供，使用 preset 时可省略）")
    llm_model: Optional[str] = Field(None, description="LLM 模型名称（手动覆盖时提供）")
    llm_parameters: Dict[str, Any] = Field(default_factory=dict, description="LLM 参数")
    preset_id: Optional[str] = Field(None, description="指定使用的应答 LLM Preset ID（优先于 llm_provider/llm_model）")
    thinking_enabled: Optional[bool] = Field(None, description="是否开启思考模式（None = 沿用 preset 默认值）")
    user_id: Optional[int] = Field(None, description="用户 ID（服务内部注入，长期记忆召回用；不由客户端传入）")
    force_rag: bool = Field(False, description="强制走 RAG 检索路径，忽略自适应路由（评测场景使用，防止 no_retrieval 意图导致 contexts 为空）")
    eval_mode: bool = Field(False, description="评测轻量模式：跳过查询重写、查询扩展、生成自检，减少每题 LLM 调用次数，提升评测吞吐，同时避免触发 API 限流")

    @field_validator("preset_id", mode="before")
    @classmethod
    def _coerce_preset_id(cls, value: Any) -> Optional[str]:
        if value is None or value == "":
            return None
        return str(value)

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "provider": "Milvus",
                "vector_db_name": "test_db",
                "collection_name": "docs",
                "question": "什么是机器学习？",
                "embedding_provider": "ZhipuAI",
                "embedding_model": "embedding-2",
                "top_k": 5,
                "metric_type": "COSINE",
                "llm_provider": "ZhipuAI",
                "llm_model": "glm-4",
                "llm_parameters": {"temperature": 0.7},
            }
        }
    )


class DocumentQASubmitRequest(DocumentQARequest):
    """异步任务提交请求（session_id 必填，附带消息去重 ID）"""

    session_id: int = Field(..., description="会话 ID（必填）")  # type: ignore[assignment]
    user_client_id: str = Field(..., description="客户端消息唯一 ID，用于消息去重")
    persist_user: bool = Field(True, description="是否立即持久化用户消息")
