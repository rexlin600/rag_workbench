"""QA 默认配置分区 JSONB 对象模型（服务层运行时内部 DTO）"""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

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

    max_query_chars: int = Field(
        1000,
        ge=1,
        le=10000,
        description="规划输出 retrieval_query 的最大字符数；默认/建议值 1000",
    )


class AdaptiveRoutingConfig(BaseModel):
    """自适应路由配置（no_retrieval / web_search 意图路径）"""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = Field(
        default=False,
        description="启用自适应路由。关闭时所有非闲聊/超范围问题均走完整 RAG 流程。开启时：可能落在已绑定知识库中的问题默认检索；仅与库无关的计算/编程/翻译才允许跳过检索。",
    )
    direct_generation_prompt_template_id: Optional[int] = Field(
        None,
        description="直接生成路径使用的提示词模板 ID；使用本次选择的应答模型",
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


# ── LLM 配置 ──────────────────────────────────────────────────────────────────


class AnswerLLMConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    llm_config_id: Optional[int] = Field(None, description="默认应答 LLM 配置 ID")
    llm_parameters: Dict[str, Any] = Field(default_factory=dict, description="旧应答参数覆盖；新配置保持为空")
    prompt_template_mode: str = Field("system", description="提示词模式: system")
    prompt_template_id: Optional[int] = Field(None, description="所有应答模型共用的提示词模板 ID")

    @model_validator(mode="before")
    @classmethod
    def _migrate_legacy_presets(cls, value):
        """读取旧 JSON 时折叠旧默认项；新模型不再暴露旧候选列表。"""
        if not isinstance(value, dict):
            return value
        data = dict(value)
        presets = data.pop("presets", None)
        if not data.get("llm_config_id") and isinstance(presets, list) and presets:
            default = next(
                (item for item in presets if isinstance(item, dict) and item.get("is_default")),
                presets[0],
            )
            if isinstance(default, dict):
                data["llm_config_id"] = default.get("llm_config_id")
                data["prompt_template_id"] = (
                    data.get("prompt_template_id") or default.get("prompt_template_id")
                )
        return data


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

    retrieve_n: int = Field(100, ge=1, description="召回/融合候选窗口 N（ANN、稀疏、RRF）")
    top_k: int = Field(10, ge=1, description="最终进模型条数 K")
    similarity_threshold: float = Field(
        0.0, ge=0.0, le=1.0,
        description="纯稠密路相似度阈值（混合检索时不对融合分生效）",
    )
    enable_rerank: bool = Field(False, description="是否启用 Rerank")
    rerank_model_id: Optional[int] = Field(None, description="Rerank 模型 ID")
    rerank_top_n: int = Field(
        10, ge=1, le=200,
        description="Rerank 后保留的候选数；须满足 top_k ≤ rerank_top_n ≤ retrieve_n",
    )
    rerank_threshold: float = Field(
        0.0, ge=0.0, le=1.0,
        description="精排分数阈值（仅非混合路径；与向量相似度量纲无关）",
    )
    enable_hybrid_search: bool = Field(False, description="启用混合检索（向量 + 稀疏 RRF 融合）")
    hybrid_fallback_strategy: str = Field(
        "dense_only",
        description="混合检索降级策略: dense_only（静默降级为纯向量）| reject（不支持时报错）",
    )
    enable_graph_retrieve: bool = Field(
        False,
        description="启用图检索（实验；默认关闭。图块经 must-recall 保送，不做等权 RRF 第三路）",
    )
    graph_max_hops: int = Field(2, ge=1, le=2, description="图局部展开最大跳数")
    graph_result_limit: int = Field(20, ge=1, le=100, description="图序列化块数上限")
    graph_edge_type_allowlist: List[str] = Field(
        default_factory=list,
        description="可展开的关系 type 白名单；空=不按 type 过滤",
    )
    graph_id: Optional[str] = Field(
        None,
        description="图作用域；空则运行时从当前知识库/collection 解析",
    )
    graph_store: str = Field(
        "neo4j",
        description="GraphStorage 实现：neo4j（图谱必须是外部持久化基础设施，不再提供进程内 memory 后端；旧值 memory 会被归一化为 neo4j）",
    )
    sparse_quota_terms: int = Field(
        2, ge=0, le=10,
        description=(
            "稀疏锚点数：从原始问题和改写问题中确定性选择 N 个信息词，逐词宽召回；"
            "仅将正分且正文精确命中的结果保底送入重排候选池，不修改检索分数。"
            "0 = 关闭，仅在混合检索开启时生效。"
        ),
    )
    sparse_quota_top_k: int = Field(
        3, ge=1, le=20,
        description="每个配额词保底拼入候选池的命中条数",
    )
    rewrite_scene: Optional[RewriteSceneConfig] = Field(None, description="查询重写场景配置")
    enable_parent_context: bool = Field(
        False,
        description="父子切块 Small-to-Big：搜索时只召回子块；开启后可按模式注入父块上下文",
    )
    inject_parent_content: bool = Field(
        True,
        description="是否将命中子块替换为父块上下文；关闭时直接使用子块，适合精准事实类问题",
    )
    parent_inject_mode: Literal["window", "full"] = Field(
        "window",
        description="父块注入模式：window=以子块为中心截取窗口；full=注入父块全文（超长按 parent_max_tokens 从章首截断）",
    )
    parent_window_tokens: int = Field(
        600, ge=100, le=4000,
        description="window 模式窗口大小（tokens）：以子块命中位置为中心，前 1/3、后 2/3",
    )
    parent_max_tokens: int = Field(
        8000, ge=512, le=32000,
        description="full 模式单个父块注入的 token 上限，超出从章首截断",
    )
    adaptive_routing: Optional[AdaptiveRoutingConfig] = Field(None, description="自适应路由配置（no_retrieval/web_search 意图）")
    web_search_fallback: Optional[WebSearchFallbackConfig] = Field(None, description="Mode A: Web Search 降级配置")

    @model_validator(mode="before")
    @classmethod
    def _migrate_legacy_fields(cls, data):
        """剥离已删除管线字段，以及旧 enable_bm25。"""
        if not isinstance(data, dict):
            return data
        for key in (
            "query_expansion_enabled",
            "query_expansion_count",
            "expansion_scene",
            "grading_scene",
            "crag_config",
            "compression_scene",
            "conflict_check",
            "context_reorder",
            "self_check",
        ):
            data.pop(key, None)
        if "enable_bm25" in data:
            legacy = data.pop("enable_bm25")
            data.setdefault("enable_hybrid_search", legacy)
        return data

    @field_validator("hybrid_fallback_strategy")
    @classmethod
    def _validate_fallback(cls, v: str) -> str:
        if v not in {"dense_only", "reject"}:
            raise ValueError("hybrid_fallback_strategy 仅支持 dense_only | reject")
        return v

    @field_validator("graph_store")
    @classmethod
    def _normalize_graph_store(cls, v: str) -> str:
        # 旧配置可能存有 memory；进程内记忆图后端已删除，统一归一化为 neo4j
        if not v or v.strip().lower() == "memory":
            return "neo4j"
        return v.strip()

    @field_validator("parent_inject_mode")
    @classmethod
    def _validate_parent_inject_mode(cls, v: str) -> str:
        if v not in {"window", "full"}:
            raise ValueError("parent_inject_mode 仅支持 window | full")
        return v

    @model_validator(mode="after")
    def _validate_ranges(self):
        if self.top_k > self.retrieve_n:
            raise ValueError("retrieval_config.top_k 不得超过 retrieve_n")
        if self.rerank_top_n < self.top_k:
            raise ValueError("retrieval_config.rerank_top_n 不得小于 top_k")
        if self.rerank_top_n > self.retrieve_n:
            raise ValueError("retrieval_config.rerank_top_n 不得超过 retrieve_n")
        if self.enable_rerank and not self.rerank_model_id:
            raise ValueError("retrieval_config.enable_rerank=true 时必须提供 rerank_model_id")
        return self


class LongTermMemoryConfig(BaseModel):
    """长期记忆（mem0，跨会话）配置。"""
    model_config = ConfigDict(extra="ignore")

    enabled: bool = Field(False, description="启用长期记忆（跨会话 mem0）")
    llm_config_id: Optional[int] = Field(None, description="mem0 抽取/更新 LLM；留空回退快速/摘要 LLM")
    extraction_prompt_template_id: Optional[int] = Field(
        None,
        description="mem0 抽取/更新使用的 18-长期记忆抽取模板",
    )
    embedding_config_id: Optional[int] = Field(None, description="记忆向量化嵌入模型；留空回退问答嵌入模型")
    vector_db_provider: Optional[str] = Field(None, description="记忆向量库供应商；留空回退问答向量库")
    vector_db_name: Optional[str] = Field(None, description="记忆向量库名称；留空回退问答向量库")
    retrieval_top_k: int = Field(5, ge=0, le=50, description="每次问答注入的相关长期记忆数量")
    retrieval_threshold: float = Field(0.3, ge=0.0, le=1.0, description="mem0 召回相似度阈值")
    collection_isolation: bool = Field(False, description="按知识库隔离记忆；关闭为用户级全局记忆")
    profile_enabled: bool = Field(True, description="维护用户画像 JSON 作为常驻上下文")
    profile_scene: Optional[SceneLLMConfig] = Field(
        None,
        description="用户画像提炼场景；与 profile_enabled 相邻配置",
    )
    profile_max_items: int = Field(20, ge=1, le=200, description="用户画像条目上限")
    profile_max_chars: int = Field(800, ge=100, le=4000, description="用户画像渲染块字数上限")
    flush_every_n_turns: int = Field(5, ge=1, le=50, description="累计多少轮对话后才调用 mem0 抽取")


class MemoryConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")

    # ── 短期记忆（工作记忆窗口） ────────────────────────────────────────────
    stm_enabled: bool = Field(
        False,
        description="启用短期记忆：最近 k 轮原文进入生成 messages[]",
    )
    stm_tail_turns: int = Field(3, ge=0, le=8, description="按时间序保留的最近对话轮数")
    memory_token_budget: int = Field(2000, ge=500, le=8000, description="摘要+尾巴+画像+长期事实的 token 上限")

    rewrite_context_enabled: bool = Field(
        False,
        description="规划检索时参考短期会话历史：开启后规划 LLM 读取当前会话，生成自包含检索句",
    )
    inject_enabled: bool = Field(
        False,
        description="[兼容] 请使用 stm_enabled；读取时会迁移",
    )

    related_top_n: int = Field(3, ge=0, le=10, description="[兼容] 请使用 stm_tail_turns")
    dedup_threshold: float = Field(0.9, ge=0.5, le=1.0, description="语义去重阈值")
    relevance_min_score: float = Field(0.5, ge=0.0, le=1.0, description="[已不用于 STM 组装]")

    enabled: Optional[bool] = Field(None, description="[已废弃] 请使用 rewrite_context_enabled / stm_enabled")
    denoise_enabled: bool = Field(True, description="过滤低价值轮次")
    scan_limit_turns: Optional[int] = Field(None, description="[已废弃] 由系统自动扫描全量会话历史")
    coreference_detection_enabled: Optional[bool] = Field(None, description="[已废弃]")
    rewrite_context_min_score: Optional[float] = Field(None, description="[已废弃]")
    session_history_scan_enabled: bool = Field(False)
    session_history_max_messages: int = Field(2000, ge=100, le=10000)

    summary_scene: Optional[SummarySceneConfig] = Field(None, description="会话标题/摘要生成场景配置")

    long_term: Optional[LongTermMemoryConfig] = Field(None, description="长期记忆（mem0）配置")

    @model_validator(mode="before")
    @classmethod
    def _migrate_stm_fields(cls, data):
        if not isinstance(data, dict):
            return data
        data = dict(data)
        if "stm_enabled" not in data:
            data["stm_enabled"] = bool(data.get("inject_enabled") or data.get("enabled") or False)
        if "stm_tail_turns" not in data:
            raw_n = data.get("related_top_n")
            try:
                n = int(raw_n) if raw_n is not None else 3
            except (TypeError, ValueError):
                n = 3
            data["stm_tail_turns"] = max(0, min(8, n))
        data.setdefault("memory_token_budget", 2000)
        lt = data.get("long_term")
        if isinstance(lt, dict) and "flush_every_n_turns" not in lt:
            data["long_term"] = {**lt, "flush_every_n_turns": 5}
        return data

    @model_validator(mode="after")
    def _migrate_legacy_enabled(self):
        """将旧 enabled 字段迁移到新的拆分字段。"""
        if self.enabled is not None and not self.rewrite_context_enabled and not self.inject_enabled:
            self.rewrite_context_enabled = self.enabled
            self.inject_enabled = self.enabled
            if not self.stm_enabled:
                self.stm_enabled = self.enabled
        if self.stm_enabled and not self.inject_enabled:
            self.inject_enabled = True
        if self.stm_enabled and self.related_top_n != self.stm_tail_turns:
            self.related_top_n = self.stm_tail_turns
        return self

    def is_stm_enabled(self) -> bool:
        return bool(self.stm_enabled or self.inject_enabled or self.enabled)


class QAConfigSections(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer_llm_config: AnswerLLMConfig
    retrieval_config: RetrievalConfig
    memory_config: MemoryConfig
