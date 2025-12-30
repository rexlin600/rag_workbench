"""
Schema 映射器
"""

from typing import Any, Dict, List

from src.schemas.document_schema import FieldDefinition


class SchemaMapper:
    """Schema 映射器"""

    @staticmethod
    def to_simplified(doc_type: str, file_type: str, fields: List[FieldDefinition]) -> Dict[str, Any]:
        """
        转换为简化版 Schema（用于 chunk metadata）

        Args:
            doc_type: 文档类型
            file_type: 文件类型
            fields: 字段定义列表

        Returns:
            简化版 Schema 字典
        """
        simplified_fields = []
        for field in fields:
            simplified_fields.append(
                {
                    "name": field.name,
                    "type": field.type.value,
                    "source_field": field.source_field,
                    "indexed": field.indexed,
                    "required": field.required,
                }
            )

        return {"doc_type": doc_type, "file_type": file_type, "fields": simplified_fields}

    @staticmethod
    def generate_vector_schema(
        fields: List[FieldDefinition], vector_dimension: int = 768, include_all_fields: bool = False
    ) -> Dict[str, Any]:
        """
        生成向量数据库 Schema 配置

        Args:
            fields: 字段定义列表
            vector_dimension: 向量维度
            include_all_fields: 是否包含所有字段

        Returns:
            向量数据库 Schema 配置
        """
        # 固定字段
        schema_fields = [
            {"name": "id", "type": "string", "primary_key": True, "max_length": 128},
            {"name": "vector", "type": "float_vector", "dimension": vector_dimension},
            {"name": "content", "type": "string", "max_length": 65535},
        ]

        # 映射文档字段
        if include_all_fields:
            mapped = [SchemaMapper._convert_field(f) for f in fields]
        else:
            # 仅包含关键字段（唯一、索引、必填）
            mapped = [
                SchemaMapper._convert_field(f) for f in fields if f.unique or f.indexed or f.required
            ]

        schema_fields.extend([m for m in mapped if m is not None])

        # 元数据字段
        schema_fields.append({"name": "metadata", "type": "json"})

        return {
            "schema_fields": schema_fields,
            "index_config": {"metric_type": "L2", "index_type": "IVF_FLAT"},
            "field_mapping": SchemaMapper._generate_mapping(fields),
        }

    @staticmethod
    def _convert_field(field: FieldDefinition) -> Dict[str, Any]:
        """
        转换字段到向量数据库字段

        Args:
            field: 字段定义

        Returns:
            向量数据库字段配置或 None
        """
        type_map = {
            "string": "string",
            "integer": "int64",
            "float": "double",
            "boolean": "bool",
            "date": "int64",
            "datetime": "int64",
            "json": "json",
            "array": "array",
        }

        vector_type = type_map.get(field.type.value)
        if not vector_type:
            return None

        result = {"name": field.name, "type": vector_type, "indexed": field.indexed}

        if vector_type == "string" and field.max_length:
            result["max_length"] = min(field.max_length, 65535)

        return result

    @staticmethod
    def _generate_mapping(fields: List[FieldDefinition]) -> Dict[str, Any]:
        """
        生成字段映射规则

        Args:
            fields: 字段定义列表

        Returns:
            映射规则字典
        """
        mappings = {
            "id": {"source": "chunk_id"},
            "vector": {"source": "embedding", "required": True},
            "content": {"source": "page_content"},
            "metadata": {"source": "metadata"},
        }

        for field in fields:
            if field.source_field:
                mappings[field.name] = {"source": f"metadata.{field.source_field}", "default": ""}

        return {"mappings": mappings}
