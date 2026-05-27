"""请求级别追踪 ID — 在每个请求入口处通过 request_id_var.set() 注入。"""
from contextvars import ContextVar

request_id_var: ContextVar[str] = ContextVar('request_id', default='-')
