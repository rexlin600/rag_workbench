"""QA 默认配置分区 JSONB 对象模型（服务层运行时内部 DTO）"""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from foundation.domains.qa.schemas.retrieval_mode import RetrievalMode

# ── 场景级 LLM 配置 ──────────────────────────────────────────────────────────


class SceneLLMConfig(BaseModel):
    """单个管线场景的 LLM 配置（嵌入 RetrievalConfig）"""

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


class ModeRoutingConfig(BaseModel):
    """规划器路由配置：请求未显式指定检索模式时按问题特征自动选模式"""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = Field(
        default=False,
        description=(
            "启用规划器路由（零 LLM 往返的规则路由）：宏观/全局题 → global，"
            "关系/多跳题 → graph，其余跟随编排默认 hybrid。仅对未显式指定 "
            "retrieval_mode 的请求生效；路由值仍走可用性收缩与 fail-open"
        ),
    )


class QueryDecomposeConfig(BaseModel):
    """查询分解配置：全局聚合题的多轮检索（收口 hybrid CR 缺口）"""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = Field(
        default=False,
        description=(
            "启用查询分解：聚合类问题（「围绕 X 有哪些…」「X 主要涉及什么」）"
            "经 LLM 分解为子查询，各跑一路稠密召回后加权 RRF 融合，精排仍用"
            "原问题单次打分。分解失败/模板缺失 fail-open 回退单查询检索。"
            "LLM 复用查询重写场景配置（rewrite_scene），提示词模板类型 7"
        ),
    )
    max_sub_queries: int = Field(
        default=4, ge=1, le=8,
        description="子查询数量上限（超出截断；分解输出少于 2 条视为无效回退单查询）",
    )
    max_query_chars: int = Field(
        default=200, ge=20, le=1000,
        description="单条子查询的最大字符数（超出截断）",
    )
    prompt_template_id: Optional[int] = Field(
        None,
        description="类型 7（查询分解）提示词模板 ID；缺省自动取最新启用的类型 7 模板，无可用模板时分解静默跳过",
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


class EvalLLMConfig(BaseModel):
    """评测 Judge LLM 配置（RAGAS 离线评分专用，挂在 fast_llm_config.eval 下）

    评测任务（eval_runs）发起时由后端从此处解析 Judge 模型并快照进 run，
    请求侧传入的 llm_config_id 不再生效——跨 run 对比必须钉死同一 judge（V7 教训），
    且 judge 只能来自「已启用」的 LLM 配置。
    """

    model_config = ConfigDict(extra="forbid")

    llm_config_id: Optional[int] = Field(None, description="评测 Judge LLM 配置 ID（必填，仅限已启用模型）")
    llm_parameters: Dict[str, Any] = Field(
        default_factory=dict,
        description="Judge LLM 参数覆盖（合并进模型 default_parameters 后供 RAGAS 评分链使用；如 temperature）",
    )
    prompt_template_id: Optional[int] = Field(
        None,
        description="RAGAS 评测专用提示词模板 ID（必填，仅限已启用模板）",
    )


class GraphExtractLLMConfig(BaseModel):
    """图谱抽取场景配置（挂在 fast_llm_config.graph_extract 下，）

    图谱构建的模型与提示词以编排配置为唯一事实源（与评测 Judge 同款管理方式），
    代码不再内置写死的模型/提示词——内置默认仅作场景未配置时的兜底。
    """

    model_config = ConfigDict(extra="forbid")

    llm_config_id: Optional[int] = Field(None, description="图谱抽取 LLM 配置 ID；缺省回退意图/规划 LLM")
    llm_parameters: Dict[str, Any] = Field(
        default_factory=dict,
        description="抽取 LLM 参数覆盖（合并进模型 default_parameters；如 temperature/max_tokens）",
    )
    prompt_template_id: Optional[int] = Field(
        None,
        description="图谱抽取提示词模板 ID（类型 19）；缺省使用内置默认抽取提示词",
    )


class GraphKeywordsLLMConfig(BaseModel):
    """图谱关键词抽取场景配置（挂在 fast_llm_config.graph_keywords 下）

    graph_global 路径查询期双层关键词抽取（ll 实体级 / hl 主题级）。
    模型缺省回退 graph_extract 场景（共用抽取 LLM 降成本）；
    提示词模板类型 22，缺省使用内置默认关键词抽取提示词。
    """

    model_config = ConfigDict(extra="forbid")

    llm_config_id: Optional[int] = Field(
        None, description="关键词抽取 LLM 配置 ID；缺省回退 graph_extract 场景 LLM"
    )
    llm_parameters: Dict[str, Any] = Field(
        default_factory=dict,
        description="关键词抽取 LLM 参数覆盖（合并进模型 default_parameters；如 temperature）",
    )
    prompt_template_id: Optional[int] = Field(
        None,
        description="关键词抽取提示词模板 ID（类型 22）；缺省使用内置默认提示词",
    )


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
    enable_hybrid_search: bool = Field(False, description="启用混合检索（向量 + 稀疏 RRF 融合）；retrieval_mode 引入后仅作迁移来源，语义以 retrieval_mode 为准")
    retrieval_mode: RetrievalMode = Field(
        "hybrid",
        description="检索模式（路径预设）：vector=纯向量；hybrid=稠密+稀疏（默认，v2 基线口径）；local/global/graph 为图路径预设；mix=全路径",
    )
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
    graph_bridge_embed_rank: bool = Field(
        True,
        description="两跳桥边专查结果按「桥边关系行向量 × 问句嵌入」余弦相似度排序后再保送（替代存储层任意序 LIMIT，graph 单模 0.3 墙的击穿路径）；索引行缺失/嵌入通道缺席 fail-open 回退原序",
    )
    graph_bridge_candidate_limit: int = Field(
        200,
        ge=40,
        le=500,
        description="嵌入评分开启时的桥边专查候选窗口（任意序 LIMIT 只保证有桥边不保证有金桥：窗口 40 时仅 13/38 题金桥入候选，放宽到 200 命中 24/38）；评分关闭时维持 max(graph_result_limit*2, 40) 现状口径",
    )
    graph_source_enrich: bool = Field(
        True,
        description="图证据块回捞源 chunk 原文拼入块尾（对齐 MS GraphRAG local search 的 text units 双形态证据；local/graph 纯图模式主要受益）",
    )
    graph_source_enrich_top_k: int = Field(
        8, ge=0, le=50,
        description="回捞原文的图证据块数（按排序取前 N；同一 chunk 只随首个引用块注入）",
    )
    graph_source_enrich_max_chars: int = Field(
        800, ge=100, le=4000,
        description="每块回捞源原文的字符上限（截断防提示膨胀）",
    )
    graph_global_inject_quota: int = Field(
        6, ge=0, le=50,
        description="graph 双路并跑时 global 证据块保底注入席位数（自 top_k 预留）；top_k 截断按池序裁剪，无配比时 local 三元组块会把 global 挤占殆尽。0=关闭配比（local 全量优先）",
    )
    graph_mix_inject_quota: int = Field(
        8, ge=0, le=50,
        description="混合路径模式（mix 系）图证据块在最终注入池的席位上限（精排后按序保留前 N 块图块，超额图块让位给向量块回填）：图三元组与问句实体词高度重叠，精排会把大量图块排到前列挤占散文块（六模式基线 mix CP -0.045 归因）。0=不限。仅精排路径生效",
    )
    graph_global_result_limit: int = Field(
        8, ge=1, le=30,
        description="graph_global 路径证据块数上限（双层关键词 → 实体/关系向量 + 受限图扩展 + 源文回捞）",
    )
    graph_global_vector_top_k: int = Field(
        16, ge=1, le=50,
        description="graph_global 双路向量各路召回宽度（ll→实体行 / hl→关系行）",
    )
    graph_text_unit_top_k: int = Field(
        6, ge=0, le=20,
        description="local 路文本单元补充数（MS GraphRAG local search 的 text units 口径）：链接实体关联切块按问句语义相似度选入 top-K，补足关系边外的事实型证据。0=关闭",
    )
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
    dense_weight: float = Field(
        1.0, ge=0.0, le=10.0,
        description="加权 RRF：稠密路融合权重；1.0=等权（v2 基线口径）。模式决定开哪些路，权重只决定多路合并时各路的排序先验",
    )
    sparse_weight: float = Field(
        1.0, ge=0.0, le=10.0,
        description="加权 RRF：稀疏路融合权重；1.0=等权。图证据块走 must-recall 保送通道，不受此权重影响",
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
    mode_routing: Optional[ModeRoutingConfig] = Field(None, description="规划器路由配置（按问题特征自动选检索模式；仅请求未显式指定时生效）")
    query_decompose: Optional[QueryDecomposeConfig] = Field(None, description="查询分解配置（全局聚合题多轮检索；聚合问句触发，子查询各跑一路稠密召回后融合）")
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
        # retrieval_mode 迁移（H12 双写规则）：mode 未显式给出时才从旧开关推导，
        # mode 显式存在时以 mode 为准，旧布尔只作兼容字段保留。
        if not data.get("retrieval_mode"):
            data["retrieval_mode"] = (
                "hybrid" if data.get("enable_hybrid_search") else "vector"
            ) if "enable_hybrid_search" in data else "hybrid"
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
