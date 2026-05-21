"""
RAG LangGraph StateGraph 构建器

通过工厂函数注入运行时依赖（session/service/request），
编译后的 graph 可直接 invoke。
"""
from __future__ import annotations

from functools import partial
import re
from typing import Any, Dict

from langgraph.graph import END, START, StateGraph
from langchain_core.runnables.graph import CurveStyle

from .router import route_intent
from .state import RAGState

# ── 节点可视化元数据 ──────────────────────────────────────────────
# 当 graph 拓扑变更时，同步更新此字典。
RAG_NODE_META: Dict[str, Dict[str, str]] = {
    "__start__": {"label": "用户提问", "description": "问题进入 RAG 流程", "color": "#4b5563", "icon": "user"},
    "resolve_config": {"label": "解析配置", "description": "合并默认配置与请求级覆盖", "color": "#6366f1", "icon": "config"},
    "classify_intent": {"label": "意图分类", "description": "fast LLM 判断 rag / chitchat / out_of_scope", "color": "#f59e0b", "icon": "classify"},
    "__end__": {"label": "输出", "description": "流程结束", "color": "#3b82f6", "icon": "check"},
    "build_memory": {"label": "记忆构建", "description": "加载摘要 → 去噪 → 去重 → 相关性评分", "color": "#8b5cf6", "icon": "memory"},
    "rewrite_query": {"label": "查询重写", "description": "基于记忆上下文改写查询（无记忆时跳过）", "color": "#14b8a6", "icon": "rewrite"},
    "retrieve": {"label": "检索执行", "description": "查询扩展(可选) → 向量检索 → BM25(可选) → Rerank(可选)", "color": "#06b6d4", "icon": "search"},
}

def get_rag_graph_mermaid() -> str:
    """返回由 LangGraph 官方能力生成的 Mermaid 文本。"""
    graph = build_rag_graph(session=None, service=None, request=None)
    mermaid = graph.get_graph().draw_mermaid(
        curve_style=CurveStyle.LINEAR,
        with_styles=True,
        frontmatter_config={
            "config": {
                "theme": "base",
                "flowchart": {
                    "curve": "linear",
                    "nodeSpacing": 44,
                    "rankSpacing": 70,
                    "padding": 12,
                    "htmlLabels": True,
                },
                "themeVariables": {
                    "fontFamily": "ui-sans-serif, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif",
                    "fontSize": "16px",
                    "primaryColor": "#eef2ff",
                    "primaryTextColor": "#312e81",
                    "primaryBorderColor": "#a5b4fc",
                    "lineColor": "#94a3b8",
                    "secondaryColor": "#f8fafc",
                    "tertiaryColor": "#ecfeff",
                },
            }
        },
    )
    return _decorate_mermaid_labels(mermaid)


def _decorate_mermaid_labels(mermaid: str) -> str:
    """将 LangGraph 默认节点 ID 替换为更易读的中文标签。"""
    label_map = {
        "__start__": (
            "用户提问"
            "<br/><span style='font-size:13px;color:#64748b'>输入问题、会话信息与请求级参数</span>"
        ),
        "resolve_config": (
            "解析配置"
            "<br/><span style='font-size:13px;color:#64748b'>合并默认配置与请求覆盖，确定本次 QA 的有效运行参数</span>"
        ),
        "classify_intent": (
            "意图分类"
            "<br/><span style='font-size:12px;color:#64748b'>fast LLM 判断问答 / 闲聊 / 超范围</span>"
        ),
        "build_memory": (
            "记忆构建"
            "<br/><span style='font-size:13px;color:#64748b'>加载历史摘要与轮次，去噪去重并做相关性筛选</span>"
        ),
        "rewrite_query": (
            "查询重写"
            "<br/><span style='font-size:13px;color:#64748b'>基于记忆与用户偏好改写检索问题，减少歧义与上下文缺失</span>"
        ),
        "retrieve": (
            "检索执行"
            "<br/><span style='font-size:13px;color:#64748b'>查询扩展、向量检索、BM25 与 Rerank，返回最相关证据</span>"
        ),
        "__end__": (
            "图阶段结束"
            "<br/><span style='font-size:13px;color:#64748b'>无命中时直接结束；有命中时退出 LangGraph，进入后续 LLM 回答生成</span>"
        ),
    }
    edge_label_map = {
        "early_return": "提前返回",
        "continue": "知识库问答",
        "generate": "进入回答生成",
    }

    for node_id, label in label_map.items():
        patterns = [
            rf"{re.escape(node_id)}\(\[<p>{re.escape(node_id)}</p>\]\)",
            rf"{re.escape(node_id)}\({re.escape(node_id)}\)",
        ]
        replacement = f'{node_id}["<p>{label}</p>"]'
        for pattern in patterns:
            mermaid = re.sub(pattern, replacement, mermaid)

    for raw, display in edge_label_map.items():
        mermaid = mermaid.replace(f"&nbsp;{raw}&nbsp;", f"&nbsp;{display}&nbsp;")

    mermaid = _apply_mermaid_node_shapes(mermaid)
    return _apply_mermaid_node_styles(mermaid)


def _apply_mermaid_node_shapes(mermaid: str) -> str:
    """调整关键节点形状：开始/结束为椭圆，路由节点为菱形。"""
    mermaid = re.sub(
        r'__start__\["(<p>.*?</p>)"\]:::first',
        r'__start__(["\1"]):::first',
        mermaid,
    )
    mermaid = re.sub(
        r'__end__\["(<p>.*?</p>)"\]:::last',
        r'__end__(["\1"]):::last',
        mermaid,
    )
    mermaid = re.sub(
        r'classify_intent\["(<p>.*?</p>)"\]',
        r'classify_intent{"\1"}',
        mermaid,
    )
    return mermaid


def _apply_mermaid_node_styles(mermaid: str) -> str:
    """为 Mermaid 节点追加更丰富的节点级配色。"""
    class_defs = """
\tclassDef startNode fill:#f8fafc,stroke:#94a3b8,color:#334155,stroke-width:1.5px;
\tclassDef configNode fill:#eef2ff,stroke:#818cf8,color:#3730a3,stroke-width:1.5px;
\tclassDef intentNode fill:#fff7ed,stroke:#fb923c,color:#c2410c,stroke-width:1.5px;
\tclassDef memoryNode fill:#f5f3ff,stroke:#a78bfa,color:#6d28d9,stroke-width:1.5px;
\tclassDef rewriteNode fill:#ecfeff,stroke:#2dd4bf,color:#0f766e,stroke-width:1.5px;
\tclassDef retrieveNode fill:#eff6ff,stroke:#38bdf8,color:#1d4ed8,stroke-width:1.5px;
\tclassDef endNode fill:#ede9fe,stroke:#8b5cf6,color:#5b21b6,stroke-width:1.5px;
\tclass __start__ startNode;
\tclass resolve_config configNode;
\tclass classify_intent intentNode;
\tclass build_memory memoryNode;
\tclass rewrite_query rewriteNode;
\tclass retrieve retrieveNode;
\tclass __end__ endNode;
""".strip("\n")

    mermaid = re.sub(r"\n\tclassDef default .*", "", mermaid)
    mermaid = re.sub(r"\n\tclassDef first .*", "", mermaid)
    mermaid = re.sub(r"\n\tclassDef last .*", "", mermaid)
    return f"{mermaid}\n{class_defs}\n"


def build_rag_graph(session: Any, service: Any, request: Any) -> Any:
    """
    构建并编译绑定了运行时依赖的 RAG DAG。

    DAG 拓扑：
        START → resolve_config → classify_intent
          → early_return (chitchat/out_of_scope) → END
          → continue → build_memory → rewrite_query → retrieve → END

    Args:
        session: AsyncSession (DB)
        service: DocumentQAService 实例
        request: DocumentQARequest 实例

    Returns:
        Compiled StateGraph
    """
    from .nodes import (
        build_memory,
        check_retrieval_hit,
        classify_intent,
        resolve_config,
        retrieve,
        rewrite_query,
    )

    graph = StateGraph(RAGState)

    # 绑定运行时依赖
    graph.add_node(
        "resolve_config",
        partial(resolve_config, session=session),
    )
    graph.add_node(
        "classify_intent",
        partial(classify_intent, service=service),
    )
    graph.add_node(
        "build_memory",
        partial(build_memory, service=service, session=session, request=request),
    )
    graph.add_node(
        "rewrite_query",
        partial(rewrite_query, service=service, session=session, request=request),
    )
    graph.add_node(
        "retrieve",
        partial(retrieve, service=service, session=session, request=request),
    )

    # 边
    graph.add_edge(START, "resolve_config")
    graph.add_edge("resolve_config", "classify_intent")

    graph.add_conditional_edges(
        "classify_intent",
        route_intent,
        {"early_return": END, "continue": "build_memory"},
    )

    graph.add_edge("build_memory", "rewrite_query")
    graph.add_edge("rewrite_query", "retrieve")

    # retrieve 后检查是否有结果
    graph.add_conditional_edges(
        "retrieve",
        check_retrieval_hit,
        {"early_return": END, "generate": END},
    )

    return graph.compile()
