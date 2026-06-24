"""QA 默认配置分区 JSONB 对象模型（服务层运行时内部 DTO）"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


# ── 场景级 LLM 配置 ──────────────────────────────────────────────────────────


class SceneLLMConfig(BaseModel):
    """单个管线场景的 LLM 配置（嵌入 MemoryConfig / RetrievalConfig）"""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = Field(True, description="是否启用该场景")
    llm_config_id: Optional[int] = Field(None, description="场景使用的 LLM 配置 ID")
    llm_parameters: Dict[str, Any] = Field(default_factory=dict, description="LLM 参数覆盖")
    prompt_template_id: Optional[int] = Field(None, description="提示词模板 ID")
    prompt_template_mode: str = Field("system", description="提示词模式: system")

    @field_validator("prompt_template_mode")
    @classmethod
    def _validate_prompt_mode(cls, v: str):
        if v != "system":
            raise ValueError("prompt_template_mode 仅支持 system")
        return v

    @model_validator(mode="after")
    def _validate_enabled_scene(self):
        if self.enabled and not self.llm_config_id:
            raise ValueError("启用场景时必须提供 llm_config_id")
        return self


class SummarySceneConfig(SceneLLMConfig):
    """摘要生成场景配置（嵌入 MemoryConfig）"""

    summary_max_tokens: Optional[int] = Field(None, ge=0, description="摘要最大长度")
    summary_update: Optional[str] = Field(None, description="摘要更新策略: every_turn/on_overflow")

    @model_validator(mode="after")
    def _validate_summary_fields(self):
        if self.summary_update is not None and self.summary_update not in {"every_turn", "on_overflow"}:
            raise ValueError("summary_update 仅支持 every_turn/on_overflow")
        return self


class RewriteSceneConfig(SceneLLMConfig):
    """查询重写场景配置（嵌入 RetrievalConfig）"""

    pass


class GradingSceneConfig(SceneLLMConfig):
    """文档分级场景配置（嵌入 RetrievalConfig）。enabled 由 SceneLLMConfig 继承。"""

    @model_validator(mode="before")
    @classmethod
    def _strip_legacy_fields(cls, data):
        """向后兼容：静默丢弃旧版 irrelevant_threshold 字段，避免 extra=forbid 报错。"""
        if isinstance(data, dict):
            data.pop("irrelevant_threshold", None)
        return data


class CRAGConfig(BaseModel):
    """CRAG（Corrective RAG）纠错循环配置（依赖文档分级）"""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = Field(default=False, description="启用 CRAG 纠错循环")
    max_correction_rounds: int = Field(
        default=2, ge=1, le=5,
        description="最大纠错轮次（每轮触发查询重写+重新检索，超出后返回兜底回复）",
    )


class AdaptiveRoutingConfig(BaseModel):
    """自适应路由配置（no_retrieval / web_search 意图路径）"""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = Field(
        default=False,
        description="启用自适应路由。关闭时所有非闲聊/超范围问题均走完整 RAG 流程。",
    )


class WebSearchFallbackConfig(BaseModel):
    """Mode A 降级链：本地 KB 检索失败后降级到外部 Web Search"""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = Field(False, description="启用 Web Search 降级")
    web_search_config_id: Optional[int] = Field(None, description="使用的 WebSearch 配置 ID")
    max_results: int = Field(5, ge=1, le=20, description="Web Search 返回最大结果数")

    @model_validator(mode="after")
    def _validate_config_id(self):
        if self.enabled and self.web_search_config_id is None:
            raise ValueError("启用 Web Search 降级时必须提供 web_search_config_id")
        return self


class ConflictCheckConfig(BaseModel):
    """Mode C 交叉验证：检测检索结果中的事实矛盾"""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = Field(False, description="启用冲突检测")
    top_k_to_check: int = Field(5, ge=2, le=30, description="检测的 Top-K 结果数")
    llm_config_id: Optional[int] = Field(None, description="冲突检测用 LLM；为空时沿用 intent_llm")
    llm_parameters: Dict[str, Any] = Field(default_factory=dict, description="LLM 参数覆盖")


class ContextReorderConfig(BaseModel):
    """长上下文重排（Lost-in-the-Middle，Liu et al. 2023）配置。

    将最相关的 chunk 置于上下文首尾、最不相关的置于中部（V 形分布），
    缓解 LLM 对长上下文中部信息的遗忘效应。零额外 LLM 成本，仅重排顺序。
    """

    model_config = ConfigDict(extra="forbid")

    enabled: bool = Field(True, description="启用长上下文重排（V 形重排，缓解 Lost-in-the-Middle）")
    min_chunks: int = Field(
        3, ge=3, le=50,
        description="触发重排的最小 chunk 数；chunk 数达到该值时生效（< 3 条重排无意义）",
    )


class SelfCheckConfig(BaseModel):
    """Self-RAG 生成自检（Asai et al. 2023）配置。

    生成答案后用 LLM 评估答案与检索上下文的一致性（支持度）：
    unsupported 时非流式路径触发一次加固重生成，仍不支撑则追加免责声明。
    """

    model_config = ConfigDict(extra="forbid")

    enabled: bool = Field(False, description="启用 Self-RAG 生成自检")
    llm_config_id: Optional[int] = Field(None, description="自检 LLM 配置 ID；为空时降级沿用应答 LLM")
    llm_parameters: Dict[str, Any] = Field(default_factory=dict, description="LLM 参数覆盖")
    prompt_template_id: Optional[int] = Field(None, description="自检提示词模板 ID（可选）")
    max_retries: int = Field(
        1, ge=0, le=2,
        description="自检判定为 unsupported 时的最大加固重生成次数（仅非流式路径生效）",
    )


class CompressionSceneConfig(BaseModel):
    """上下文压缩场景配置（检索结果喂给 LLM 前过滤无关段落）"""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = Field(default=False, description="启用上下文压缩")
    mode: str = Field(default="embedding", description="压缩模式: embedding（余弦相似度段落过滤）| llm（LLM 抽取）")

    # Embedding 模式（使用会话的 embedding provider/model，无需额外配置）
    similarity_threshold: float = Field(
        default=0.3, ge=0.0, le=1.0,
        description="段落相似度阈值，低于此值的段落被过滤（embedding 模式）",
    )
    min_segments: int = Field(
        default=1, ge=1,
        description="每个 chunk 至少保留的段落数，防止全部过滤",
    )

    # LLM 模式
    llm_config_id: Optional[int] = Field(None, description="LLM 模式使用的 LLM 配置 ID")
    llm_parameters: Dict[str, Any] = Field(default_factory=dict, description="LLM 参数覆盖")
    prompt_template_id: Optional[int] = Field(None, description="LLM 模式的抽取提示词模板 ID")
    max_extracted_tokens: int = Field(
        default=300, ge=50,
        description="LLM 模式每个 chunk 最大抽取 token 数",
    )

    @field_validator("mode")
    @classmethod
    def _validate_mode(cls, v: str) -> str:
        if v not in {"embedding", "llm"}:
            raise ValueError("mode 仅支持 embedding | llm")
        return v

    @model_validator(mode="after")
    def _validate_llm_mode(self):
        if self.enabled and self.mode == "llm" and not self.llm_config_id:
            raise ValueError("LLM 压缩模式启用时必须提供 llm_config_id")
        return self


class ExpansionSceneConfig(BaseModel):
    """查询扩展场景 LLM 配置（嵌入 RetrievalConfig）"""

    model_config = ConfigDict(extra="forbid")

    llm_config_id: Optional[int] = Field(None, description="扩展场景使用的 LLM 配置 ID")
    llm_parameters: Dict[str, Any] = Field(default_factory=dict, description="LLM 参数覆盖")

    @model_validator(mode="after")
    def _validate_llm_id(self):
        if not self.llm_config_id:
            raise ValueError("查询扩展场景必须提供 llm_config_id")
        return self


# ── LLM 配置 ──────────────────────────────────────────────────────────────────


class ThinkingConfig(BaseModel):
    """思考模式配置（仅标记支持状态；enable_thinking/thinking_budget 由 llm_parameters.provider_extra 管理）"""

    model_config = ConfigDict(extra="allow")

    supported: bool = Field(False, description="该 LLM 是否支持思考模式（用于前端决定是否显示 toggle）")


class AnswerLLMPreset(BaseModel):
    """单个应答 LLM Preset"""

    model_config = ConfigDict(extra="allow")

    id: str = Field(..., description="Preset 标识符（slug，前端用于选择）")
    label: str = Field(default="", description="前端显示名称（留空由前端取 model_name）")
    llm_config_id: int = Field(..., description="关联的 LLM 配置 ID")
    llm_parameters: Dict[str, Any] = Field(default_factory=dict, description="LLM 参数覆盖")
    thinking: Optional[ThinkingConfig] = Field(None, description="思考模式配置")
    is_default: bool = Field(False, description="是否为默认 Preset")
    prompt_template_id: Optional[int] = Field(None, description="Preset 专用提示词模板 ID")


class AnswerLLMConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    llm_config_id: Optional[int] = Field(None, description="应答 LLM 配置 ID（单 preset 兼容字段）")
    llm_parameters: Dict[str, Any] = Field(default_factory=dict, description="应答 LLM 参数")
    prompt_template_mode: str = Field("system", description="提示词模式: system")
    prompt_template_id: Optional[int] = Field(None, description="提示词模板 ID（所有 preset 共用）")
    presets: List[AnswerLLMPreset] = Field(default_factory=list, description="多应答 LLM Preset 列表")


class IntentLLMConfig(BaseModel):
    """意图识别与流程控制 LLM 配置"""

    model_config = ConfigDict(extra="forbid")

    llm_config_id: Optional[int] = Field(None, description="意图识别 LLM 配置 ID")
    llm_parameters: Dict[str, Any] = Field(default_factory=dict, description="意图识别 LLM 参数")
    prompt_template_id: Optional[int] = Field(None, description="意图识别专用提示词模板 ID（可选）")


# ── 旧格式兼容（迁移用）──────────────────────────────────────────────────────


class FastPromptTemplateConfig(BaseModel):
    """旧格式：快速场景提示词绑定（仅用于从旧数据迁移）"""

    model_config = ConfigDict(extra="forbid")

    category: int = Field(..., description="场景类别: 1-生成摘要, 2-查询重写")
    enabled: bool = Field(True, description="是否启用该场景")
    summary_max_tokens: Optional[int] = Field(None, ge=0)
    summary_update: Optional[str] = Field(None)
    prompt_template_id: Optional[int] = None
    prompt_template_mode: str = Field("system")


class FastLLMConfig(BaseModel):
    """旧格式：共享快速 LLM（仅用于从旧数据迁移，不再出现在新配置中）"""

    model_config = ConfigDict(extra="forbid")

    llm_config_id: Optional[int] = Field(None, description="快速 LLM 配置 ID")
    llm_parameters: Dict[str, Any] = Field(default_factory=dict, description="快速 LLM 参数")
    prompt_template_config: list[FastPromptTemplateConfig] = Field(default_factory=list)


# ── 管线配置 ──────────────────────────────────────────────────────────────────


class RetrievalConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    retrieve_n: int = Field(100, ge=1, description="向量检索候选数量 N")
    top_k: int = Field(10, ge=1, description="召回数量 Top-K")
    similarity_threshold: float = Field(0.0, ge=0.0, le=1.0, description="相似度阈值")
    enable_rerank: bool = Field(False, description="是否启用 Rerank")
    rerank_model_id: Optional[int] = Field(None, description="Rerank 模型 ID")
    rerank_top_n: int = Field(5, ge=1, le=200, description="Rerank 后返回的 Top-N")
    rerank_threshold: float = Field(0.0, ge=0.0, le=1.0, description="Rerank 阈值")
    enable_hybrid_search: bool = Field(False, description="启用混合检索（向量 + BM25 RRF 融合）")
    hybrid_fallback_strategy: str = Field(
        "dense_only",
        description="混合检索降级策略: dense_only（静默降级为纯向量）| reject（不支持时报错）",
    )
    query_expansion_enabled: bool = Field(False, description="启用查询扩展")
    query_expansion_count: int = Field(2, ge=1, le=4, description="查询扩展变体数")
    expansion_scene: Optional[ExpansionSceneConfig] = Field(None, description="查询扩展场景 LLM 配置")
    rewrite_scene: Optional[RewriteSceneConfig] = Field(None, description="查询重写场景配置")
    enable_parent_context: bool = Field(
        False,
        description="父子切块 Small-to-Big：搜索时只召回子块；可配合 inject_parent_content 决定是否注入父块窗口上下文",
    )
    inject_parent_content: bool = Field(
        True,
        description="是否将命中子块替换为父块窗口上下文（Sentence-Window）；"
                    "关闭时直接使用子块，适合精准事实类问题，无需上下文压缩",
    )
    parent_window_tokens: int = Field(
        600, ge=100, le=4000,
        description="Sentence-Window 窗口大小（tokens）：以子块命中位置为中心向前后扩展，"
                    "子块前 1/3、后 2/3，典型值 400~800",
    )
    parent_max_tokens: int = Field(8000, ge=512, description="（已弃用，由 parent_window_tokens 替代）单个父块注入的 token 上限")
    grading_scene: Optional[GradingSceneConfig] = Field(None, description="文档分级场景配置")
    crag_config: Optional[CRAGConfig] = Field(None, description="CRAG 纠错循环配置（依赖 grading_scene 启用）")
    compression_scene: Optional[CompressionSceneConfig] = Field(None, description="上下文压缩配置（喂给 LLM 前过滤无关段落）")
    adaptive_routing: Optional[AdaptiveRoutingConfig] = Field(None, description="自适应路由配置（no_retrieval/web_search 意图）")
    web_search_fallback: Optional[WebSearchFallbackConfig] = Field(None, description="Mode A: Web Search 降级配置")
    conflict_check: Optional[ConflictCheckConfig] = Field(None, description="Mode C: 冲突检测配置")
    context_reorder: Optional[ContextReorderConfig] = Field(None, description="长上下文重排配置（Lost-in-the-Middle 缓解，默认开启）")
    self_check: Optional[SelfCheckConfig] = Field(None, description="Self-RAG 生成自检配置")

    @model_validator(mode="before")
    @classmethod
    def _migrate_enable_bm25(cls, data):
        """向后兼容：始终剥离旧字段 enable_bm25；仅当未显式提供 enable_hybrid_search 时用其作为回退。"""
        if isinstance(data, dict) and "enable_bm25" in data:
            legacy = data.pop("enable_bm25")
            data.setdefault("enable_hybrid_search", legacy)
        return data

    @field_validator("hybrid_fallback_strategy")
    @classmethod
    def _validate_fallback(cls, v: str) -> str:
        if v not in {"dense_only", "reject"}:
            raise ValueError("hybrid_fallback_strategy 仅支持 dense_only | reject")
        return v

    @model_validator(mode="after")
    def _validate_ranges(self):
        if self.top_k > self.retrieve_n:
            raise ValueError("retrieval_config.top_k 不得超过 retrieve_n")
        if self.rerank_top_n > self.top_k:
            raise ValueError("retrieval_config.rerank_top_n 不得超过 top_k")
        if self.rerank_threshold < self.similarity_threshold:
            raise ValueError("retrieval_config.rerank_threshold 不得低于 similarity_threshold")
        if self.enable_rerank and not self.rerank_model_id:
            raise ValueError("retrieval_config.enable_rerank=true 时必须提供 rerank_model_id")
        return self


class LongTermMemoryConfig(BaseModel):
    """长期记忆（mem0，跨会话）配置。"""
    model_config = ConfigDict(extra="ignore")

    enabled: bool = Field(False, description="启用长期记忆（跨会话 mem0）")
    llm_config_id: Optional[int] = Field(None, description="mem0 抽取/更新 LLM；留空回退快速/摘要 LLM")
    embedding_config_id: Optional[int] = Field(None, description="记忆向量化嵌入模型；留空回退问答嵌入模型")
    vector_db_provider: Optional[str] = Field(None, description="记忆向量库供应商；留空回退问答向量库")
    vector_db_name: Optional[str] = Field(None, description="记忆向量库名称；留空回退问答向量库")
    retrieval_top_k: int = Field(5, ge=0, le=50, description="每次问答注入的相关长期记忆数量")
    retrieval_threshold: float = Field(0.3, ge=0.0, le=1.0, description="mem0 召回相似度阈值")
    collection_isolation: bool = Field(False, description="按知识库隔离记忆；关闭为用户级全局记忆")
    profile_enabled: bool = Field(True, description="维护用户画像 JSON 作为常驻上下文")
    profile_max_items: int = Field(20, ge=1, le=200, description="用户画像条目上限")
    profile_max_chars: int = Field(800, ge=100, le=4000, description="用户画像渲染块字数上限")


class MemoryConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")

    # ── 新字段：解耦"重写参考历史"与"答案注入历史" ──────────────────────────
    rewrite_context_enabled: bool = Field(
        False,
        description="查询重写时参考短期会话历史：开启后重写 LLM 全量读取当前会话上下文，自主进行代词消解与补全",
    )
    inject_enabled: bool = Field(
        False,
        description="答案生成时注入历史对话：开启后将经过相关性过滤的历史轮次送入最终生成 Prompt",
    )

    # ── 注入过滤参数（仅在 inject_enabled=True 时生效） ──────────────────────
    related_top_n: int = Field(3, ge=0, le=10, description="最终注入 LLM 回答 Prompt 的相关对话轮数上限")
    dedup_threshold: float = Field(0.9, ge=0.5, le=1.0, description="语义去重阈值")
    relevance_min_score: float = Field(0.5, ge=0.0, le=1.0, description="答案注入相关性过滤阈值")

    # ── 已废弃字段（保留用于向后兼容 + 数据迁移） ──────────────────────────
    enabled: Optional[bool] = Field(None, description="[已废弃] 请使用 rewrite_context_enabled / inject_enabled")
    denoise_enabled: bool = Field(True, description="过滤低价值轮次")
    scan_limit_turns: Optional[int] = Field(None, description="[已废弃] 由系统自动扫描全量会话历史")
    coreference_detection_enabled: Optional[bool] = Field(None, description="[已废弃]")
    rewrite_context_min_score: Optional[float] = Field(None, description="[已废弃]")
    session_history_scan_enabled: bool = Field(False)
    session_history_max_messages: int = Field(2000, ge=100, le=10000)

    summary_scene: Optional[SummarySceneConfig] = Field(None, description="会话标题/摘要生成场景配置")

    # ── 长期记忆（mem0，跨会话） ────────────────────────────────────────────
    long_term: Optional[LongTermMemoryConfig] = Field(None, description="长期记忆（mem0）配置")

    @model_validator(mode="after")
    def _migrate_legacy_enabled(self):
        """将旧 enabled 字段迁移到新的拆分字段。"""
        if self.enabled is not None and not self.rewrite_context_enabled and not self.inject_enabled:
            self.rewrite_context_enabled = self.enabled
            self.inject_enabled = self.enabled
        return self


class QAConfigSections(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer_llm_config: AnswerLLMConfig
    retrieval_config: RetrievalConfig
    memory_config: MemoryConfig
