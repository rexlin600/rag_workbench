"""
提示词模板参数注册表

各模板类型支持的占位符在此统一定义，是后端渲染与前端参数提示的唯一来源。
新增或修改参数时，只需改此文件，渲染层与 UI 层均自动跟随。

占位符格式（双花括号）：
  {{question}}  — 用户当前问题
  {{context}}   — 向量检索到的文档内容（仅 RAG 查询类型）
  {{history}}   — 对话历史 Q&A 轮次（最近 N 轮）
  {{dialog}}    — 本轮新增对话内容（仅内容摘要类型）
  {{summary}}   — 已有会话摘要，用于增量合并（仅内容摘要类型）
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Set

# 匹配 {{variable_name}} 格式的占位符
_TPL_RE = re.compile(r"\{\{([a-zA-Z_][a-zA-Z0-9_]*)\}\}")


@dataclass(frozen=True)
class TemplateParam:
    name: str
    description: str
    example: str = ""


@dataclass(frozen=True)
class TemplateTypeSpec:
    type_id: int
    type_name: str
    params: List[TemplateParam]

    def param_names(self) -> List[str]:
        return [p.name for p in self.params]

    def build_data(self, **kwargs: str) -> Dict[str, str]:
        """按本类型参数集构建渲染字典，未传入的参数默认空串。"""
        return {p.name: str(kwargs.get(p.name, "")) for p in self.params}


def render_template(type_id: int, template: str, **kwargs: str) -> str:
    """
    按模板类型渲染提示词。

    占位符格式为 {{variable}}，只注入该类型已定义的参数；
    未知占位符或未传入的参数原样保留（不抛异常）。
    type_id 未在注册表中时，将所有 kwargs 直接传入渲染（宽松模式）。
    """
    spec = TEMPLATE_TYPE_SPECS.get(type_id)
    data: Dict[str, str] = spec.build_data(**kwargs) if spec is not None else {k: str(v) for k, v in kwargs.items()}

    def _replace(m: re.Match) -> str:
        key = m.group(1)
        return data.get(key, m.group(0))  # 缺失 key 保留原始 {{key}}

    return _TPL_RE.sub(_replace, template)


def extract_template_variables(template: str) -> Set[str]:
    """Return the machine-level placeholder names declared by a template."""
    return set(_TPL_RE.findall(template or ""))


# ── 全局参数词汇表 ────────────────────────────────────────────────────────
_P_QUESTION = TemplateParam(
    "question",
    "用户当前问题",
    "当前问题文本",
)
_P_CONTEXT = TemplateParam(
    "context",
    "向量检索到的文档内容",
    "[doc:1]\n检索文档内容",
)
_P_HISTORY = TemplateParam(
    "history",
    "对话历史 Q&A（最近 N 轮，用于代词消解和上下文补全）",
    "Q1: 上一轮问题\nA1: 上一轮回答",
)
_P_DIALOG = TemplateParam(
    "dialog",
    "本轮 Q&A 对话内容（格式: Q: ...\nA: ...，可含多轮）",
    "Q: 本轮问题\nA: 本轮回答",
)
_P_SUMMARY = TemplateParam(
    "summary",
    "历史会话摘要（上轮摘要结果，用于增量合并；新会话时为空）",
    "已有会话摘要",
)
_P_DOCUMENT = TemplateParam(
    "document",
    "待处理的文档片段内容",
    "待处理文档内容",
)
_P_PROFILE = TemplateParam("profile", "用户画像内容", "画像内容")
_P_LONG_TERM_MEMORY = TemplateParam("long_term_memory", "长期记忆内容", "长期记忆内容")
_P_CONTENT = TemplateParam("content", "待优化的提示词正文", "待优化内容")
_P_SCOPE = TemplateParam("scope", "优化范围", "system")
_P_COUNTERPART = TemplateParam("counterpart", "同模板另一侧提示词", "")
_P_TEMPLATE_TYPE = TemplateParam("template_type", "模板类型", "1")
_P_TEMPLATE_VARIABLES = TemplateParam("template_variables", "模板变量契约", "[]")
_P_LANGUAGE = TemplateParam("language", "目标语言代码", "1")
_P_DESCRIPTION = TemplateParam("description", "模板业务描述", "")
_P_MEMORIES = TemplateParam("memories", "长期记忆事实列表", "记忆事实")
_P_KNOWLEDGE_BASE = TemplateParam("knowledge_base", "当前知识库机器数据", "{}")
_P_ALLOWED_INTENTS = TemplateParam("allowed_intents", "允许输出的意图枚举", "[]")

# ── 各模板类型参数集 ──────────────────────────────────────────────────────
TEMPLATE_TYPE_SPECS: Dict[int, TemplateTypeSpec] = {
    1:  TemplateTypeSpec(
        1,
        "RAG查询",
        [_P_CONTEXT, _P_QUESTION, _P_HISTORY, _P_PROFILE, _P_LONG_TERM_MEMORY],
    ),
    2:  TemplateTypeSpec(2,  "规划检索", [_P_HISTORY, _P_QUESTION]),
    3:  TemplateTypeSpec(3,  "HyDE",     [_P_QUESTION]),
    5:  TemplateTypeSpec(5,  "内容摘要", [_P_DIALOG, _P_SUMMARY]),
    6:  TemplateTypeSpec(6,  "查询扩展", [_P_QUESTION]),
    7:  TemplateTypeSpec(7,  "查询分解", [_P_QUESTION]),
    9:  TemplateTypeSpec(9,  "文本翻译", [_P_QUESTION]),
    10: TemplateTypeSpec(10, "答案精炼", [_P_QUESTION]),
    11: TemplateTypeSpec(11, "格式转换", [_P_QUESTION]),
    12: TemplateTypeSpec(
        12,
        "意图识别",
        [_P_QUESTION, _P_KNOWLEDGE_BASE, _P_ALLOWED_INTENTS],
    ),
    13: TemplateTypeSpec(13, "文档分级", [_P_QUESTION, _P_DOCUMENT]),
    14: TemplateTypeSpec(
        14,
        "提示词优化",
        [
            _P_CONTENT,
            _P_SCOPE,
            _P_COUNTERPART,
            _P_TEMPLATE_TYPE,
            _P_TEMPLATE_VARIABLES,
            _P_LANGUAGE,
            _P_DESCRIPTION,
        ],
    ),
    15: TemplateTypeSpec(15, "上下文压缩", [_P_QUESTION, _P_DOCUMENT]),
    16: TemplateTypeSpec(16, "直接生成", [_P_QUESTION, _P_HISTORY]),
    17: TemplateTypeSpec(17, "用户画像提炼", [_P_MEMORIES]),
    18: TemplateTypeSpec(18, "长期记忆抽取", []),
}
