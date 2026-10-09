from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class EffectiveContextItem(BaseModel):
    """实际参与答案生成的检索上下文片段。"""

    doc_ref: str = Field(..., description="回答提示词中使用的文档引用标识，如 [doc:1]")
    doc_id: Optional[str] = Field(None, description="原始检索结果中的文档 ID")
    score: Optional[float] = Field(None, description="用于排序的相似度或 rerank 分数")
    content: str = Field(..., description="实际参与生成的上下文文本")
    collection: Optional[str] = Field(
        None,
        description="来源集合（多集合问答时逐块透传；单集合为请求的 collection_name）",
    )


class PipelineTraceStep(BaseModel):
    """RAG 执行链路中单个节点的追踪记录。"""

    order: int = Field(..., description="执行顺序（从 1 开始）")
    node: str = Field(..., description="节点名（英文标识）")
    label: str = Field(..., description="节点中文名")
    status: str = Field("ok", description="执行状态：ok / error / skipped")
    elapsed_ms: float = Field(0.0, description="节点耗时（毫秒）")
    detail: Optional[str] = Field(None, description="节点执行详情（如召回条数、分级结果等）")
    data: Optional[Dict[str, Any]] = Field(None, description="步骤级结构化数据（如图检索的 hops/block_count、各阶段分来源计数）")


class DocumentQAStats(BaseModel):
    """知识问答统计信息（服务层构建，序列化入响应）"""

    search_time: float = Field(..., description="检索耗时（秒）")
    rerank_time: Optional[float] = Field(None, description="Rerank 耗时（秒）")
    reasoning_time: Optional[float] = Field(None, description="思考耗时（秒）")
    generation_time: float = Field(..., description="答案生成耗时（秒）")
    total_time: float = Field(..., description="总耗时（秒）")
    search_tokens: Optional[int] = Field(None, description="检索消耗 tokens")
    rerank_tokens: Optional[int] = Field(None, description="Rerank 消耗 tokens")
    reasoning_tokens: Optional[int] = Field(None, description="思考过程 tokens")
    input_tokens: int = Field(..., description="答案输入 tokens")
    output_tokens: int = Field(..., description="答案输出 tokens")
    total_tokens: int = Field(..., description="总 tokens")
    original_query: Optional[str] = Field(None, description="用户原始问题")
    retrieval_query: Optional[str] = Field(None, description="实际用于检索的查询")
    rewrite_applied: Optional[bool] = Field(None, description="是否发生了查询重写")
    memory_relevance_mode: Optional[str] = Field(None, description="记忆相关性评分模式")
    memory_related_injected: Optional[int] = Field(None, description="实际注入的记忆轮次数")
    memory_summary_preview: Optional[str] = Field(None, description="会话摘要预览")
    memory_used: Optional[bool] = Field(None, description="本次是否使用了历史对话")
    memory_reason: Optional[str] = Field(None, description="是否使用历史对话的说明")
    memory_recent_turns_preview: Optional[List[Dict[str, Any]]] = Field(None, description="注入的历史问答预览")
    context_limit_tokens: Optional[int] = Field(None, description="应答模型最大输入 tokens")
    context_limit_source: Optional[str] = Field(None, description="输入上限来源")
    context_candidate_docs: Optional[int] = Field(None, description="候选文档数")
    context_injected_docs: Optional[int] = Field(None, description="实际注入文档数")
    context_document_tokens: Optional[int] = Field(None, description="注入文档 tokens")
    context_history_tokens: Optional[int] = Field(None, description="历史消息 tokens")
    context_truncated_docs: Optional[int] = Field(None, description="被截断文档数")
    context_stop_reason: Optional[str] = Field(None, description="上下文装配停止原因")
    context_final_input_tokens: Optional[int] = Field(None, description="最终完整 messages 输入 tokens")
    early_reason: Optional[str] = Field(None, description="早返回原因")
    trace_id: Optional[str] = Field(None, description="请求追踪 ID，与后端日志 request_id 一致")
    parent_context_applied: Optional[bool] = Field(None, description="是否执行了父块上下文注入（Small-to-Big）")
    parent_stats: Optional[Dict[str, Any]] = Field(None, description="父块注入统计（去重/回补/缓存命中/截断等）")
    pipeline_trace: Optional[List[PipelineTraceStep]] = Field(None, description="RAG 执行链路逐节点追踪（耗时/状态/详情）")


class PromptUsed(BaseModel):
    """实际使用的提示词"""

    system_prompt: str = Field(..., description="系统提示词")
    user_prompt: str = Field(..., description="用户提示词")


class StreamChunkType:
    """流式输出 Chunk 类型常量"""

    SEARCH_RESULT = "search_result"
    PROGRESS = "progress"
    REASONING_CHUNK = "reasoning_chunk"
    ANSWER_CHUNK = "answer_chunk"
    DONE = "done"
    ERROR = "error"
    CANCELLED = "cancelled"
