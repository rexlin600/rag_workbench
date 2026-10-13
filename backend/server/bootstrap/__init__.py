"""服务装配包：create_app / lifespan / 中间件 / 异常处理 / OpenAPI 文档。

main.py 只剩薄壳（``from server.bootstrap.app_factory import create_app``）；
装配关注点按文件拆分：

- ``app_factory``：FastAPI 实例装配（中间件栈 / 路由 / 异常处理 / 探活）；
- ``lifespan``：启动初始化（DB / 内置向量库 / 产物回填 / app_context）与关闭；
- ``middleware``：RequestId 中间件（请求 ID 注入 + 全量访问日志）；
- ``errors``：统一错误体与全局异常处理器；
- ``openapi``：Scalar 文档装配与 OpenAPI 常量。
"""
