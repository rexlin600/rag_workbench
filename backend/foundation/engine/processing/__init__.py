"""处理层：文档加载（loader）与切块（chunker）两条离线处理流水线的能力面。

- ``loader``：多格式文档加载策略（langchain 系 + pymupdf4llm）
- ``chunker``：切块策略（简单/分层/父子/语义/记录/不分块）
- ``structured``：结构化记录（record）的加载/切块/入库共用工具
"""
