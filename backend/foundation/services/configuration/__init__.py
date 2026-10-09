"""跨服务共享的配置类服务：LLM / 重排 / 提示词模板 / 问答配置解析 / 切块与加载配置。

与 ``server/services/configuration/`` 的分工：只有被 worker 或引擎复用的配置能力
下沉到本包；纯 HTTP 编排（路由层专属）留在 server 侧。

迁移到 backend/ 时，``rag/services/configuration/`` 这一层曾被压平到
``foundation/services/`` 根，本次恢复；层内文件与迁移前一致。
"""
