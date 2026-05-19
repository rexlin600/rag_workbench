"""
文档知识问答 (Document QA) 相关的 Pydantic 模型
"""
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, ConfigDict


class DocumentQARequest(BaseModel):
    """文档知识问答请求"""

    # === 1. 知识库配置 ===
    provider: str = Field(..., description="向量数据库提供商")
    vector_db_name: str = Field(..., description="向量数据库名称")
    collection_name: str = Field(..., description="集合名称")

    # === 2. 问题 ===
    question: str = Field(..., description="用户问题", min_length=1)
    session_id: Optional[int] = Field(None, description="会话 ID（可选）")
    scenario: Literal["qa", "evaluation"] = Field("qa", description="调用场景: qa/evaluation")

    # === 3. 检索配置 ===
    embedding_provider: str = Field(..., description="嵌入模型提供商")
    embedding_model: str = Field(..., description="嵌入模型名称")
    dimension: Optional[int] = Field(None, description="向量维度（可选，默认使用模型默认维度）")
    top_k: int = Field(5, ge=1, le=100, description="召回数量")
    threshold: Optional[float] = Field(None, ge=0.0, le=1.0, description="相似度阈值 (0-1)")

    # 向量检索参数
    filter_expression: Optional[str] = Field(None, description="过滤表达式")
    metric_type: Optional[str] = Field("COSINE", description="相似度度量类型")
    search_params: Optional[Dict[str, Any]] = Field(None, description="额外的搜索参数")
    output_fields: Optional[List[str]] = Field(None, description="输出字段列表")
    partition_names: Optional[List[str]] = Field(None, description="分区名称列表")
    consistency_level: Optional[str] = Field(None, description="一致性级别")
    timeout: Optional[float] = Field(None, ge=0, description="搜索超时时间（秒）")
    offset: Optional[int] = Field(None, ge=0, description="分页偏移量")

    # Rerank 配置（可选）
    rerank_provider: Optional[str] = Field(None, description="Rerank 模型供应商")
    rerank_model: Optional[str] = Field(None, description="Rerank 模型名称")
    recall_top_k: Optional[int] = Field(10, ge=1, le=1000, description="召回数量（使用 Rerank 时有效）")
    rerank_top_n: Optional[int] = Field(5, ge=1, le=200, description="Rerank 后返回的数量")
    rerank_threshold: Optional[float] = Field(None, ge=0.0, le=1.0, description="Rerank 相似度阈值")

    # === 4. 提示词配置 ===
    prompt_template_mode: str = Field(
        "system",
        description="提示词模式: system-使用系统模板"
    )
    prompt_template_id: Optional[int] = Field(None, description="系统模板 ID (template_type=1-RAG查询)")

    # === 5. LLM 配置 ===
    llm_provider: str = Field(..., description="LLM 供应商")
    llm_model: str = Field(..., description="LLM 模型名称")
    llm_parameters: Dict[str, Any] = Field(
        default_factory=dict,
        description="LLM 参数 (temperature, top_p, max_tokens等)"
    )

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
                "threshold": 0.7,
                # Rerank 参数（可选）
                "rerank_provider": "ZhipuAI",
                "rerank_model": "rerank-2",
                "recall_top_k": 10,
                "rerank_top_n": 5,
                "rerank_threshold": 0.5,
                # 提示词配置
                "prompt_template_mode": "system",
                "prompt_template_id": 1,
                # LLM 配置
                "llm_provider": "ZhipuAI",
                "llm_model": "glm-4",
                "llm_parameters": {
                    "temperature": 0.7,
                    "top_p": 0.9,
                    "max_tokens": 2000
                }
            }
        }
    )


class DocumentQAStats(BaseModel):
    """知识问答统计信息"""
    # 时间统计（各阶段耗时）
    search_time: float = Field(..., description="检索耗时（秒）")
    rerank_time: Optional[float] = Field(None, description="Rerank 耗时（秒）")
    reasoning_time: Optional[float] = Field(None, description="思考耗时（秒），启用思考模式时有值")
    generation_time: float = Field(..., description="答案生成耗时（秒），不包含思考时间")
    total_time: float = Field(..., description="总耗时（秒）= search + reasoning + generation")

    # Token 统计（各阶段 tokens）
    search_tokens: Optional[int] = Field(None, description="检索消耗 tokens（如果有 rerank）")
    rerank_tokens: Optional[int] = Field(None, description="Rerank 消耗 tokens")
    reasoning_tokens: Optional[int] = Field(None, description="思考过程 tokens，启用思考模式时有值")
    input_tokens: int = Field(..., description="答案输入 tokens（不含思考）")
    output_tokens: int = Field(..., description="答案输出 tokens")
    total_tokens: int = Field(..., description="总 tokens = input + output [+ reasoning_tokens]")

    # 查询重写 debug 字段
    original_query: Optional[str] = Field(None, description="用户原始问题")
    retrieval_query: Optional[str] = Field(None, description="实际用于检索的查询（重写后）")
    rewrite_applied: Optional[bool] = Field(None, description="是否发生了查询重写")

    # 查询扩展 debug 字段
    query_expansion_applied: Optional[bool] = Field(None, description="是否触发了查询扩展")
    expansion_query_count: Optional[int] = Field(None, description="实际生成并检索的扩展变体数")

    # 记忆注入 debug 字段
    memory_relevance_mode: Optional[str] = Field(None, description="记忆相关性评分模式: embedding/sequence/none")
    memory_related_injected: Optional[int] = Field(None, description="实际注入的记忆轮次数")
    memory_summary_preview: Optional[str] = Field(None, description="会话摘要预览（若本次注入了摘要）")
    memory_used: Optional[bool] = Field(None, description="本次是否使用了历史对话")
    memory_reason: Optional[str] = Field(None, description="本次是否使用历史对话的人类可读说明")
    memory_recent_turns_preview: Optional[List[Dict[str, Any]]] = Field(None, description="注入的历史问答预览")

    # 意图路由
    early_reason: Optional[str] = Field(None, description="早返回原因: no_retrieval_hit/chitchat/out_of_scope")


class PromptUsed(BaseModel):
    """实际使用的提示词"""
    system_prompt: str = Field(..., description="系统提示词")
    user_prompt: str = Field(..., description="用户提示词")


class DocumentQAResponseData(BaseModel):
    """知识问答响应数据"""
    search_results: Any = Field(..., description="检索结果（VectorSearchResponseData 或 RerankSearchResponseData）")
    answer: str = Field(..., description="生成的答案")
    prompt_used: PromptUsed = Field(..., description="实际使用的提示词")
    stats: DocumentQAStats = Field(..., description="统计信息")


class DocumentQAResponse(BaseModel):
    """知识问答响应（非流式）"""
    success: bool = Field(..., description="是否成功")
    message: Optional[str] = Field(None, description="响应消息")
    data: Optional[DocumentQAResponseData] = Field(None, description="响应数据")


# ==================== 流式输出相关 ====================

class StreamChunkType:
    """流式输出 Chunk 类型"""
    SEARCH_RESULT = "search_result"    # 检索结果
    REASONING_CHUNK = "reasoning_chunk"  # 思考过程片段
    ANSWER_CHUNK = "answer_chunk"      # 答案片段
    DONE = "done"                      # 完成
    ERROR = "error"                    # 错误


class StreamChunk(BaseModel):
    """流式输出 Chunk（支持思考过程）"""
    type: str = Field(..., description="chunk 类型: search_result/reasoning_chunk/answer_chunk/done/error/heartbeat")
    content: Optional[str] = Field(None, description="内容 (reasoning_chunk 或 answer_chunk 类型)")
    data: Optional[Any] = Field(None, description="附加数据 (search_result 类型)")
    stats: Optional[DocumentQAStats] = Field(None, description="统计信息 (done 类型)")
    error: Optional[str] = Field(None, description="错误信息 (error 类型)")
    status: Optional[str] = Field(None, description="任务状态 (heartbeat 类型)")


# ==================== 任务式异步提交相关 ====================

class DocumentQASubmitRequest(DocumentQARequest):
    """异步任务提交请求（session_id 必填，附带消息去重 ID）"""
    session_id: int = Field(..., description="会话 ID（必填）")  # type: ignore[assignment]
    user_client_id: str = Field(..., description="客户端消息唯一 ID，用于消息去重")
    persist_user: bool = Field(True, description="是否立即持久化用户消息")


class QASubmitResponse(BaseModel):
    """异步任务提交响应"""
    task_id: str = Field(..., description="任务 ID，用于订阅 SSE 流")
    status: str = Field(..., description="任务状态: generating | queued")


class QASessionStatusResponse(BaseModel):
    """会话当前任务状态"""
    active_task_id: Optional[str] = Field(None, description="当前活跃任务 ID")
    active_task_status: Optional[str] = Field(None, description="当前活跃任务状态")
    has_queued: bool = Field(False, description="是否有排队中的任务")
