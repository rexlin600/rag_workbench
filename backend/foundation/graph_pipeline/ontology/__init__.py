"""图谱词表（ontology）。

- schema_service：词表解析与 CRUD（本库覆盖行 > 全局预设 > ontology.yaml 兜底）
- loader：ontology.yaml 加载器（DB 词表不可用时的代码兜底）
- ontology.yaml：基础层词表数据文件，与 loader 同目录（loader 按 ``__file__`` 定位）
"""
