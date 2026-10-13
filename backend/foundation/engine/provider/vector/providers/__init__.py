"""按后端归一的向量库 provider 实现。

每个模块内含一对策略类，共享同一份写入 / 读回实现：

- ``XxxVectorStoreStrategy`` —— 写入与读回（含 Milvus 2.4 兼容补齐、稀疏编码等）
- ``XxxSearchStrategy(XxxVectorStoreStrategy)`` —— 仅补充检索专属能力
  （集合列举、能力声明、按业务键反查、混合 / 稀疏检索）

不在此处 re-export 具体策略类：工厂按需延迟导入，避免启动时加载重型 SDK。
"""
