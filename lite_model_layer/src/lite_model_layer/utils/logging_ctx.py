"""
请求级别追踪 ID — 在每个请求入口处通过 request_id_var.set() 注入。
库包（lite_model_layer / lite_knowledge_layer / lite_graph_rag_app）统一从此处 import，
避免依赖 app.core.logging。
"""
from contextvars import ContextVar

request_id_var: ContextVar[str] = ContextVar('request_id', default='-')
