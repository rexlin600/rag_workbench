"""直连 HTTP 传输（预留）。

Wave1-C 落地网关 gRPC 承载与凭据链时，把 websearch/rerank 适配器中各自
为政的 ``httpx.AsyncClient(...)`` 构造收敛为共享客户端（统一超时预算
——见 ``provider.runtime.request_timeout``——与连接池复用）。在那之前
各适配器维持现状，本模块不留半成品实现。
"""
