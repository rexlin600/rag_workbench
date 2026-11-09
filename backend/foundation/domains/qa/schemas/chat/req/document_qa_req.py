from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from foundation.domains.qa.schemas.retrieval_mode import RetrievalMode


class ConversationMessage(BaseModel):
    """调用方随请求提供的历史消息；服务端不会保存。"""

    role: Literal["user", "assistant", "system"] = Field(..., description="消息角色")
    content: str = Field(..., min_length=1, max_length=32_000, description="消息内容")


class DocumentQARequest(BaseModel):
    """文档知识问答请求"""

    provider: str = Field(..., description="向量数据库提供商")
    vector_db_name: str = Field(..., description="向量数据库名称")
    collection_name: str = Field(..., description="集合名称（主集合：图检索作用域与引用默认来源）")
    collection_names: list[str] | None = Field(
        None,
        max_length=10,
        description="同租户多集合问答（路径 A）：额外集合并行召回（稠密/稀疏按模式）+ 客户端 RRF 融合 + "
            "引用透传来源集合。为空时退回单集合；各集合须在同一 vector_db_name 下且嵌入维度一致；"
            "图路径仅作用于主集合 collection_name",
    )
    question: str = Field(..., description="用户问题", min_length=1)
    embedding_provider: str = Field(..., description="嵌入模型提供商")
    embedding_model: str = Field(..., description="嵌入模型名称")
    dimension: int | None = Field(None, description="向量维度")
    top_k: int = Field(5, ge=1, le=1000, description="召回数量 Top-K，上限与问答编排 retrieve_n 一致")
    threshold: float | None = Field(None, ge=0.0, le=1.0, description="相似度阈值")
    filter_expression: str | None = Field(None, description="过滤表达式")
    metric_type: str | None = Field("COSINE", description="相似度度量类型")
    search_params: dict[str, Any] | None = Field(None, description="额外的搜索参数")
    output_fields: list[str] | None = Field(None, description="输出字段列表")
    partition_names: list[str] | None = Field(None, description="分区名称列表")
    consistency_level: str | None = Field(None, description="一致性级别")
    timeout: float | None = Field(None, ge=0, description="搜索超时时间（秒）")
    offset: int | None = Field(None, ge=0, description="分页偏移量")
    rerank_provider: str | None = Field(None, description="Rerank 模型供应商")
    rerank_model: str | None = Field(None, description="Rerank 模型名称")
    recall_top_k: int | None = Field(10, ge=1, le=1000, description="召回数量")
    rerank_top_n: int | None = Field(5, ge=1, le=200, description="Rerank 后返回的数量")
    rerank_threshold: float | None = Field(None, ge=0.0, le=1.0, description="Rerank 相似度阈值")
    prompt_template_mode: str = Field("system", description="提示词模式")
    prompt_template_id: int | None = Field(None, description="系统模板 ID")
    llm_provider: str | None = Field(None, description="LLM 供应商（手动覆盖时提供，使用 preset 时可省略）")
    llm_model: str | None = Field(None, description="LLM 模型名称（手动覆盖时提供）")
    llm_parameters: dict[str, Any] = Field(default_factory=dict, description="LLM 参数")
    answer_llm_config_id: int | None = Field(
        None,
        description="本次问答使用的已启用 LLM 配置 ID；为空时使用默认应答 LLM",
    )
    thinking_enabled: bool | None = Field(None, description="是否开启思考模式（None = 沿用模型默认值）")
    conversation_history: list[ConversationMessage] = Field(
        default_factory=list,
        max_length=128,
        description="调用方提供的短期会话记忆（最近若干轮原文）：供规划检索改写出自包含检索句，并渲染进应答模板 {{history}}；"
            "轮数裁剪由调用方负责，可用 rewrite_use_history / answer_use_history 分别关闭两侧参考",
    )
    rewrite_use_history: bool = Field(
        True,
        description="规划检索是否参考 conversation_history；false 时只按当前单句规划，多轮追问需调用方自行消解指代",
    )
    answer_use_history: bool = Field(
        True,
        description="应答生成是否参考 conversation_history；false 时应答只看当前问题与检索上下文",
    )
    memory_context: str | None = Field(
        None,
        max_length=16_000,
        description="调用方提供的非知识库上下文，仅追加为回答语境，不是会话历史，不能作为引用证据",
    )
    response_instructions: str | None = Field(
        None,
        max_length=4_000,
        description="调用方提供的回答风格或格式要求",
    )
    include_references: bool = Field(False, description="是否返回最终采用的引用")
    include_chunk_content: bool = Field(False, description="是否在引用中返回完整 chunk 原文")
    trace_level: Literal["none", "summary", "debug"] = Field(
        "none", description="检索可观测性等级：none、summary、debug"
    )
    max_references: int = Field(5, ge=0, le=20, description="最多返回的最终引用数")
    force_rag: bool = Field(False, description="强制走 RAG 检索路径，忽略自适应路由（评测场景使用，防止 no_retrieval 意图导致 contexts 为空）")
    eval_mode: bool = Field(False, description="评测轻量模式：跳过查询重写、查询扩展、生成自检，减少每题 LLM 调用次数，提升评测吞吐，同时避免触发 API 限流")
    retrieval_overrides: dict[str, Any] | None = Field(
        None,
        description="检索编排按字段覆盖（评测按 run 快照传入；字段同 RetrievalConfig，优先于实时编排）。"
            "force_rag=true 时自适应路由同时被禁用，意图恒为 rag",
    )
    preset_intent_config: dict[str, Any] | None = Field(
        None,
        description="内部运行时字段：所选问答预设的意图识别节",
        exclude=True,
    )
    preset_planner_config: dict[str, Any] | None = Field(
        None,
        description="内部运行时字段：所选问答预设的检索规划节",
        exclude=True,
    )
    preset_answer_config: dict[str, Any] | None = Field(
        None,
        description="内部运行时字段：所选问答预设的应答节（提示词模板 type=1；应答模型固定走全局编排）",
        exclude=True,
    )
    retrieval_mode: RetrievalMode | None = Field(
        None,
        description="检索模式覆盖（路径预设）：vector=纯向量；hybrid=稠密+稀疏；local/global/graph 为图路径预设；mix=全路径。"
            "缺省时使用问答编排的 retrieval_mode；图路径在作用域内无图谱产物时按治理规则收缩并 fail-open 到 hybrid",
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "provider": "milvus",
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

    @model_validator(mode="after")
    def validate_response_options(self) -> "DocumentQARequest":
        if self.include_chunk_content and not self.include_references:
            raise ValueError("include_chunk_content=true 时必须同时设置 include_references=true")
        return self
