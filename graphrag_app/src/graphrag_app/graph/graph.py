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

from graphrag_app.graph.router import route_after_grading, route_after_memory, route_intent
from graphrag_app.graph.state import RAGState

# ── 节点可视化元数据 ──────────────────────────────────────────────
RAG_NODE_META: Dict[str, Dict[str, str]] = {
    "__start__": {"label": "用户提问", "description": "问题进入 RAG 流程", "color": "#4b5563", "icon": "user"},
    "resolve_config": {"label": "解析配置", "description": "合并默认配置与请求级覆盖", "color": "#6366f1", "icon": "config"},
    "classify_intent": {"label": "意图分类", "description": "LLM 判断 rag / chitchat / out_of_scope", "color": "#f59e0b", "icon": "classify"},
    "preload_memory": {"label": "记忆预加载", "description": "与意图分类并行：DB 加载 + 去噪 + Phase 1 相关性评分", "color": "#c084fc", "icon": "memory"},
    "intent_gate": {"label": "意图汇合", "description": "等待意图分类与记忆预加载同时完成后路由", "color": "#f97316", "icon": "gate"},
    "__end__": {"label": "输出", "description": "流程结束", "color": "#3b82f6", "icon": "check"},
    "build_memory": {"label": "记忆构建", "description": "查询重写 + Phase 2 相关性精排（使用预加载数据）", "color": "#8b5cf6", "icon": "memory"},
    "rewrite_query": {"label": "查询重写", "description": "独立查询重写（仅在记忆未启用时执行）", "color": "#14b8a6", "icon": "rewrite"},
    "retrieve": {"label": "检索执行", "description": "查询扩展(可选) -> 向量检索 -> BM25(可选) -> Rerank(可选)", "color": "#06b6d4", "icon": "search"},
    "inject_parent": {"label": "父块注入", "description": "Small-to-Big：命中子块替换为父块上下文（可选）", "color": "#0ea5e9", "icon": "expand"},
    "grade_documents": {"label": "文档分级", "description": "LLM 对召回 chunk 打相关性三档分，全部无关时触发兜底（可选）", "color": "#f59e0b", "icon": "grade"},
    "crag_correct": {"label": "CRAG 纠错", "description": "递增纠错计数、重置查询、清除分级结果，准备换向检索", "color": "#ef4444", "icon": "retry"},
    "crag_rewrite": {"label": "CRAG 换向改写", "description": "强制生成与失败查询语义不同的新检索问句", "color": "#f43f5e", "icon": "pivot"},
    "compress_context": {"label": "上下文压缩", "description": "过滤 chunk 无关段落，减少 token 消耗（可选）", "color": "#7c3aed", "icon": "compress"},
    "complete": {"label": "准备生成回答", "description": "检索完成，退出 LangGraph 进入后续 LLM 回答生成", "color": "#22c55e", "icon": "generate"},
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
            "<br/><span style='font-size:12px;color:#64748b'>LLM 判断问答 / 闲聊 / 超范围</span>"
        ),
        "preload_memory": (
            "记忆预加载"
            "<br/><span style='font-size:13px;color:#64748b'>与意图分类并行：DB 加载、去噪去重、Phase 1 相关性评分</span>"
        ),
        "intent_gate": (
            "意图汇合"
            "<br/><span style='font-size:13px;color:#64748b'>等待意图分类与预加载同时完成后路由</span>"
        ),
        "build_memory": (
            "记忆构建"
            "<br/><span style='font-size:13px;color:#64748b'>查询重写 + Phase 2 相关性精排（使用预加载数据）</span>"
        ),
        "rewrite_query": (
            "查询重写"
            "<br/><span style='font-size:13px;color:#64748b'>独立查询重写，仅在记忆未启用时执行</span>"
        ),
        "retrieve": (
            "检索执行"
            "<br/><span style='font-size:13px;color:#64748b'>查询扩展、向量检索、BM25 与 Rerank，返回最相关证据</span>"
        ),
        "inject_parent": (
            "父块注入"
            "<br/><span style='font-size:13px;color:#64748b'>Small-to-Big：命中子块替换为父块完整上下文（可选）</span>"
        ),
        "grade_documents": (
            "文档分级"
            "<br/><span style='font-size:13px;color:#64748b'>LLM 打相关性三档分，全部无关时触发兜底（可选）</span>"
        ),
        "crag_correct": (
            "CRAG 纠错"
            "<br/><span style='font-size:13px;color:#64748b'>递增计数、重置查询，收集负样本</span>"
        ),
        "crag_rewrite": (
            "CRAG 换向改写"
            "<br/><span style='font-size:13px;color:#64748b'>强制生成与失败查询语义不同的新检索问句</span>"
        ),
        "compress_context": (
            "上下文压缩"
            "<br/><span style='font-size:13px;color:#64748b'>过滤 chunk 无关段落，减少 token 消耗（可选）</span>"
        ),
        "complete": (
            "准备生成回答"
            "<br/><span style='font-size:13px;color:#64748b'>退出 LangGraph，进入后续 LLM 回答生成</span>"
        ),
        "__end__": (
            "流程结束"
            "<br/><span style='font-size:13px;color:#64748b'>提前返回或完成生成</span>"
        ),
    }
    edge_label_map = {
        "early_return": "提前返回",
        "continue": "知识库问答",
        "generate": "有命中",
        "skip_rewrite": "已含重写",
        "standalone_rewrite": "独立重写",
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
    mermaid = re.sub(
        r'intent_gate\["(<p>.*?</p>)"\]',
        r'intent_gate{"\1"}',
        mermaid,
    )
    return mermaid


def _apply_mermaid_node_styles(mermaid: str) -> str:
    """为 Mermaid 节点追加更丰富的节点级配色。"""
    class_defs = """
\tclassDef startNode fill:#f8fafc,stroke:#94a3b8,color:#334155,stroke-width:1.5px;
\tclassDef configNode fill:#eef2ff,stroke:#818cf8,color:#3730a3,stroke-width:1.5px;
\tclassDef intentNode fill:#fff7ed,stroke:#fb923c,color:#c2410c,stroke-width:1.5px;
\tclassDef preloadNode fill:#fdf4ff,stroke:#d946ef,color:#86198f,stroke-width:1.5px;
\tclassDef gateNode fill:#fff7ed,stroke:#f97316,color:#9a3412,stroke-width:1.5px;
\tclassDef memoryNode fill:#f5f3ff,stroke:#a78bfa,color:#6d28d9,stroke-width:1.5px;
\tclassDef rewriteNode fill:#ecfeff,stroke:#2dd4bf,color:#0f766e,stroke-width:1.5px;
\tclassDef retrieveNode fill:#eff6ff,stroke:#38bdf8,color:#1d4ed8,stroke-width:1.5px;
\tclassDef injectNode fill:#f0f9ff,stroke:#0ea5e9,color:#0369a1,stroke-width:1.5px;
\tclassDef gradeNode fill:#fffbeb,stroke:#f59e0b,color:#92400e,stroke-width:1.5px;
\tclassDef cragNode fill:#fff1f2,stroke:#f87171,color:#991b1b,stroke-width:1.5px;
	classDef cragRewriteNode fill:#ffe4e6,stroke:#f43f5e,color:#881337,stroke-width:1.5px;
\tclassDef compressNode fill:#f5f3ff,stroke:#7c3aed,color:#4c1d95,stroke-width:1.5px;
\tclassDef generateNode fill:#f0fdf4,stroke:#4ade80,color:#166534,stroke-width:1.5px;
\tclassDef endNode fill:#ede9fe,stroke:#8b5cf6,color:#5b21b6,stroke-width:1.5px;
\tclass __start__ startNode;
\tclass resolve_config configNode;
\tclass classify_intent intentNode;
\tclass preload_memory preloadNode;
\tclass intent_gate gateNode;
\tclass build_memory memoryNode;
\tclass rewrite_query rewriteNode;
\tclass retrieve retrieveNode;
\tclass inject_parent injectNode;
\tclass grade_documents gradeNode;
\tclass crag_correct cragNode;
	class crag_rewrite cragRewriteNode;
\tclass compress_context compressNode;
\tclass complete generateNode;
\tclass __end__ endNode;
""".strip("\n")

    mermaid = re.sub(r"\n\tclassDef default .*", "", mermaid)
    mermaid = re.sub(r"\n\tclassDef first .*", "", mermaid)
    mermaid = re.sub(r"\n\tclassDef last .*", "", mermaid)
    return f"{mermaid}\n{class_defs}\n"


def build_rag_graph(session: Any, service: Any, request: Any) -> Any:
    """
    构建并编译绑定了运行时依赖的 RAG DAG。

    DAG 拓扑（含条件分支）：

        START -> resolve_config
          -> [classify_intent, preload_memory]  ← 并行执行
          -> intent_gate（fan-in 汇合点）
            |- early_return (闲聊/超范围) -> END
            |- continue -> build_memory（使用预加载数据，只做重写 + Phase 2 精排）
                |- skip_rewrite    (记忆已启用，重写在 build_memory 中完成) -> retrieve
                |- standalone_rewrite (记忆未启用) -> rewrite_query -> retrieve
          retrieve
            |- early_return (无命中) -> END
            |- generate    (有命中) -> inject_parent（父块注入，可选）-> grade_documents（文档分级，可选）
              |- correct (可回答性=no + CRAG 轮次未耗尽) -> crag_correct -> crag_rewrite（强制换向）-> retrieve（重检循环）
              |- compress_context (正常路径 / CRAG 兜底 / 轮次耗尽) -> [compress_context 节点：段落过滤，可选 no-op] -> complete -> END

    Args:
        session: AsyncSession (DB)
        service: DocumentQAService 实例
        request: DocumentQARequest 实例

    Returns:
        Compiled StateGraph
    """
    from graphrag_app.graph.nodes import (
        build_memory,
        check_retrieval_hit,
        classify_intent,
        complete,
        compress_context,
        crag_correct,
        crag_rewrite,
        grade_documents,
        inject_parent,
        preload_memory,
        resolve_config,
        retrieve,
        rewrite_query,
    )

    graph = StateGraph(RAGState)

    # 绑定运行时依赖
    graph.add_node(
        "resolve_config",
        partial(resolve_config, session=session, request=request),
    )
    graph.add_node(
        "classify_intent",
        partial(classify_intent, service=service),
    )
    graph.add_node(
        "preload_memory",
        partial(preload_memory, service=service, session=session, request=request),
    )
    graph.add_node(
        "intent_gate",
        lambda state: {},  # fan-in 汇合点：等待 classify_intent + preload_memory 均完成后路由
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
    graph.add_node(
        "inject_parent",
        partial(inject_parent, service=service, session=session, request=request),
    )
    graph.add_node(
        "grade_documents",
        partial(grade_documents, service=service, session=session, request=request),
    )
    graph.add_node(
        "crag_correct",
        partial(crag_correct, service=service, session=session, request=request),
    )
    graph.add_node(
        "crag_rewrite",
        partial(crag_rewrite, service=service, session=session, request=request),
    )
    graph.add_node(
        "compress_context",
        partial(compress_context, service=service, session=session, request=request),
    )
    graph.add_node("complete", complete)

    # 边
    graph.add_edge(START, "resolve_config")

    # resolve_config → 并行触发 classify_intent 和 preload_memory
    graph.add_edge("resolve_config", "classify_intent")
    graph.add_edge("resolve_config", "preload_memory")

    # 两路 fan-in 到 intent_gate（LangGraph 等待两者都完成后才执行 intent_gate）
    graph.add_edge("classify_intent", "intent_gate")
    graph.add_edge("preload_memory", "intent_gate")

    # 意图路由：闲聊/超范围 → END，否则进入记忆构建
    graph.add_conditional_edges(
        "intent_gate",
        route_intent,
        {"early_return": END, "continue": "build_memory"},
    )

    # 记忆构建 -> 条件分支：已含重写直接检索，否则走独立重写
    graph.add_conditional_edges(
        "build_memory",
        route_after_memory,
        {"skip_rewrite": "retrieve", "standalone_rewrite": "rewrite_query"},
    )
    graph.add_edge("rewrite_query", "retrieve")

    # 检索后条件分支：无命中直接结束，有命中先做父块注入（可选）再进入 complete
    graph.add_conditional_edges(
        "retrieve",
        check_retrieval_hit,
        {"early_return": END, "generate": "inject_parent"},
    )
    graph.add_edge("inject_parent", "grade_documents")
    graph.add_conditional_edges(
        "grade_documents",
        route_after_grading,
        {"compress_context": "compress_context", "correct": "crag_correct"},
    )
    graph.add_edge("crag_correct", "crag_rewrite")
    graph.add_edge("crag_rewrite", "retrieve")
    graph.add_edge("compress_context", "complete")
    graph.add_edge("complete", END)

    return graph.compile()
