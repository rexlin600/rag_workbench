"""
切块策略工厂 - 根据策略代码获取对应的策略实现

目录事实源（阶段 2 · 目录表退役）：策略元数据（display_name / parameters
参数 schema 与默认值）由本模块 ``_STRATEGY_CATALOG`` 常量提供，取代旧
kb_chunking_strategies 目录表（4 行种子见 sql/init.sql 存档；layered /
no_chunk 原表缺行导致查表崩溃，此处按策略类构造参数补默认）。
"""

import copy
from typing import Any

from foundation.utils.parameter_util import extract_default_values

from .base import BaseChunkStrategy

# 切块策略目录（原 kb_chunking_strategies 种子 4 行的代码化迁移 +
# factory 已注册但表缺行的 layered / no_chunk 补默认）。
_STRATEGY_CATALOG: dict[str, dict[str, Any]] = {
    "simple": {
        "display_name": "递归切块",
        "description": "递归切块（保留完整性）",
        "class_path": "langchain_text_splitters.RecursiveCharacterTextSplitter",
        "parameters": [
            {
                "name": "chunk_size", "type": "number", "label": "块大小",
                "widget": "input", "default": 1000, "min": 100, "max": 10000,
                "step": 100, "required": True,
            },
            {
                "name": "chunk_overlap", "type": "number", "label": "重叠大小",
                "widget": "input", "default": 200, "min": 0, "max": 1000,
                "step": 10, "required": True,
            },
            {
                "name": "separators", "type": "string", "label": "分隔符（每行一个）",
                "widget": "textarea", "rows": 4, "required": False,
                "description": (
                    "切分优先级自上而下；留空时按段落/换行/空格递归切分。"
                    "行内字面 \\n 与 \\t 会解析为换行/制表符，其余内容原样保留"
                    "（正则元序列如 \\d 不受影响）。"
                ),
            },
            {
                "name": "is_separator_regex", "type": "boolean", "label": "按正则解析分隔符",
                "widget": "switch", "default": False, "required": False,
            },
            {
                "name": "merge_chunks", "type": "boolean", "label": "合并过小的相邻块",
                "widget": "switch", "default": True, "required": False,
                "description": (
                    "默认开启：切出的小段会回填合并到块大小（通用文档行为）。"
                    "新闻/条目式语料建议关闭——每条独立成块，块大小仅作为超长条的二次切割上限。"
                ),
            },
        ],
    },
    "layered": {
        "display_name": "层级切块",
        "description": "按 Markdown 标题层级切分（代码块/公式块中的标题自动排除）",
        "class_path": (
            "foundation.engine.processing.chunker.strategies.layered_chunk.LayeredChunk"
        ),
        "parameters": [
            {
                "name": "headers_to_split_on", "type": "array", "label": "标题层级",
                "widget": "array", "required": False,
                "default": [
                    {"name": "Header 1", "symbol": "#"},
                    {"name": "Header 2", "symbol": "##"},
                ],
                "description": "留空时按 #/## 两级默认切分",
            },
            {
                "name": "strip_headers", "type": "boolean", "label": "切块中移除标题行",
                "widget": "switch", "default": True, "required": False,
            },
            {
                "name": "return_each_line", "type": "boolean", "label": "逐行返回",
                "widget": "switch", "default": False, "required": False,
            },
            {
                "name": "include_headers", "type": "boolean", "label": "切块内容补层级标题",
                "widget": "switch", "default": True, "required": False,
            },
        ],
    },
    "no_chunk": {
        "display_name": "不切块",
        "description": "保持文档原样，不进行切块（整文档入块）",
        "class_path": "foundation.engine.processing.chunker.strategies.no_chunk.NoChunk",
        "parameters": [],
    },
    "semantic": {
        "display_name": "语义切块",
        "description": "基于语义相似度进行智能切块，自动识别语义边界，保持内容连贯性。",
        "class_path": "langchain_experimental.text_splitter.SemanticChunker",
        "parameters": [
            {
                "name": "embedding_model", "type": "string", "label": "嵌入模型",
                "widget": "select", "default": None, "required": True,
            }
        ],
    },
    "parent_child": {
        "display_name": "父子切块",
        "description": (
            "父子切块（Small-to-Big）：子块入向量索引负责精准召回，"
            "命中后注入父块提供完整生成上下文"
        ),
        "class_path": (
            "foundation.engine.processing.chunker.strategies.parent_child_chunk.ParentChildChunk"
        ),
        "parameters": [
            {
                "name": "parent_mode", "type": "string", "label": "父层切分模式",
                "widget": "select", "default": "recursive", "required": True,
                "options": [
                    {"label": "递归切分（小说/通用）", "value": "recursive"},
                    {"label": "结构分隔符（法律法规/政策）", "value": "separator"},
                    {"label": "Markdown 标题（操作手册）", "value": "markdown_header"},
                ],
            },
            {
                "name": "parent_chunk_size", "type": "number", "label": "父块大小",
                "widget": "input", "default": 2048, "min": 256, "max": 20000,
                "step": 128, "required": True,
            },
            {
                "name": "parent_chunk_overlap", "type": "number", "label": "父块重叠",
                "widget": "input", "default": 0, "min": 0, "max": 2000,
                "step": 16, "required": False,
            },
            {
                "name": "child_chunk_size", "type": "number", "label": "子块大小",
                "widget": "input", "default": 512, "min": 64, "max": 4000,
                "step": 64, "required": True,
            },
            {
                "name": "child_chunk_overlap", "type": "number", "label": "子块重叠",
                "widget": "input", "default": 64, "min": 0, "max": 1000,
                "step": 8, "required": False,
            },
            {
                "name": "parent_separators", "type": "string",
                "label": "父层分隔符（separator 模式）", "widget": "input",
                "default": "", "required": False,
                "description": (
                    "separator 模式必填；支持正则，每个匹配处开启一个父块（如每条法条）"
                ),
            },
            {
                "name": "is_separator_regex", "type": "boolean", "label": "分隔符为正则表达式",
                "widget": "switch", "default": True, "required": False,
            },
            {
                "name": "headers_to_split_on", "type": "array",
                "label": "标题层级（markdown_header 模式）", "widget": "array",
                "required": False,
                "default": [
                    {"name": "Header 1", "symbol": "#"},
                    {"name": "Header 2", "symbol": "##"},
                    {"name": "Header 3", "symbol": "###"},
                ],
            },
            {
                "name": "parent_vector_mode", "type": "string", "label": "父块向量生成",
                "widget": "select", "default": "mean", "required": False,
                "options": [
                    {"label": "子块均值聚合（推荐，零 API 成本）", "value": "mean"},
                    {"label": "独立嵌入（父块也调用 embed API）", "value": "embed"},
                ],
                "description": (
                    "父块默认不参与召回，均值聚合即可；如需父级召回可选独立嵌入"
                ),
            },
        ],
    },
    "record": {
        "display_name": "按记录切分",
        "description": (
            "一条结构化记录切成一块，不按字数再切。正文来自加载时的内容键，"
            "其余字段原样保留，供入库时映射到集合列。"
            "只适用于 JSON / JSONL / CSV / Excel（按行）。"
        ),
        "class_path": (
            "foundation.engine.processing.chunker.strategies.record_chunk.RecordChunk"
        ),
        "parameters": [],
    },
}


class ChunkStrategyFactory:
    """切块策略工厂类，负责创建和管理切块策略实例"""

    _strategy_registry: dict[str, type[BaseChunkStrategy]] | None = None

    @classmethod
    def _ensure_registry(cls) -> None:
        """延迟初始化注册表，避免重型依赖在不必要时加载"""
        if cls._strategy_registry is not None:
            return

        from foundation.engine.processing.chunker.strategies.layered_chunk import LayeredChunk
        from foundation.engine.processing.chunker.strategies.no_chunk import NoChunk
        from foundation.engine.processing.chunker.strategies.parent_child_chunk import (
            ParentChildChunk,
        )
        from foundation.engine.processing.chunker.strategies.record_chunk import RecordChunk
        from foundation.engine.processing.chunker.strategies.semantic_chunk import SemanticChunk
        from foundation.engine.processing.chunker.strategies.simple_chunk import SimpleChunk

        cls._strategy_registry = {
            "simple": SimpleChunk,
            "layered": LayeredChunk,
            "no_chunk": NoChunk,
            "semantic": SemanticChunk,
            "parent_child": ParentChildChunk,
            "record": RecordChunk,
        }

    @classmethod
    def create(
        cls,
        strategy_code: str,
        strategy_config: dict[str, Any] | None = None,
    ) -> BaseChunkStrategy:
        """
        创建策略实例

        Args:
            strategy_code: 策略代码
            strategy_config: 策略配置

        Returns:
            BaseChunkStrategy: 策略实例
        """
        cls._ensure_registry()
        if strategy_code not in cls._strategy_registry:
            raise ValueError(f"未找到切块策略: {strategy_code}")

        strategy_class = cls._strategy_registry[strategy_code]
        if strategy_config is None:
            strategy_config = {}

        return strategy_class(strategy_code, strategy_config)

    @classmethod
    def is_registered(cls, strategy_code: str) -> bool:
        """
        检查策略是否已注册

        Args:
            strategy_code: 策略代码

        Returns:
            bool: 是否已注册
        """
        cls._ensure_registry()
        return strategy_code in cls._strategy_registry

    # ─── 目录元数据（阶段 2：目录表退役，事实源 = 本模块常量）──────────────────

    @classmethod
    def catalog(cls) -> list[dict[str, Any]]:
        """
        切块策略目录清单（原 kb_chunking_strategies 表的代码化替代）

        Returns:
            List[Dict[str, Any]]: [{code, display_name, description, class_path,
            parameters}]，按 code 排序；parameters 为参数定义列表（含默认值）
        """
        entries = []
        for code, entry in _STRATEGY_CATALOG.items():
            entries.append({"code": code, **copy.deepcopy(entry)})
        entries.sort(key=lambda e: e["code"])
        return entries

    @classmethod
    def display_name(cls, strategy_code: str) -> str | None:
        """目录展示名；未注册的码返回 None。"""
        entry = _STRATEGY_CATALOG.get(strategy_code)
        return entry["display_name"] if entry else None

    @classmethod
    def default_parameters(cls, strategy_code: str) -> dict[str, Any]:
        """
        从目录参数定义中提取默认值

        Args:
            strategy_code: 策略代码

        Returns:
            Dict[str, Any]: {参数名: 默认值}；未注册或无默认值返回空 dict
        """
        entry = _STRATEGY_CATALOG.get(strategy_code)
        if entry is None:
            return {}
        return extract_default_values(entry.get("parameters"))
