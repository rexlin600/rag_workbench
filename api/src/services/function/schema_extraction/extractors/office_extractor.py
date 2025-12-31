"""
Office 文档 Schema 抽取器 (DOC, DOCX, PPT, PPTX, RTF)
"""

from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List

try:
    from docx import Document as DocxDocument
except ImportError:
    DocxDocument = None

try:
    from pptx import Presentation
except ImportError:
    Presentation = None

from src.schemas.document_schema import ExtractionStrategy, FieldType
from src.schemas.document_schema import FieldDefinition

from .base_extractor import BaseSchemaExtractor


class OfficeDocumentExtractor(BaseSchemaExtractor):
    """Office 文档 (DOC, DOCX, PPT, PPTX, RTF) 的 Schema 抽取器"""

    def extract(self, file_path: str, **kwargs) -> Dict[str, Any]:
        """
        抽取 Office 文档的 Schema

        Args:
            file_path: Office 文档路径
            **kwargs: 可选参数

        Returns:
            Schema 抽取结果
        """
        file_ext = Path(file_path).suffix.lower()

        if file_ext in [".docx"]:
            return self._extract_docx(file_path)
        elif file_ext in [".pptx"]:
            return self._extract_pptx(file_path)
        elif file_ext in [".doc", ".ppt", ".rtf"]:
            # 旧格式需要特殊处理，返回基础 Schema
            return self._extract_legacy_office(file_path, file_ext)
        else:
            return {
                "fields": [],
                "total_rows": 0,
                "total_columns": 0,
                "extraction_strategy": ExtractionStrategy.OFFICE_METADATA.value,
                "extraction_confidence": 0.0,
                "extraction_metadata": {"error": f"Unsupported file type: {file_ext}"},
            }

    def _extract_docx(self, file_path: str) -> Dict[str, Any]:
        """抽取 DOCX 文件 Schema"""
        if DocxDocument is None:
            return {
                "fields": [],
                "total_rows": 0,
                "total_columns": 0,
                "extraction_strategy": ExtractionStrategy.OFFICE_METADATA.value,
                "extraction_confidence": 0.0,
                "extraction_metadata": {"error": "python-docx not installed"},
            }

        try:
            doc = DocxDocument(file_path)

            # 收集字段统计信息
            field_stats = defaultdict(lambda: {
                "sample_values": set(),
                "is_detected": False,
            })

            # 统计信息
            total_paragraphs = len(doc.paragraphs)
            total_tables = len(doc.tables)
            has_images = False

            # 检测图片
            for rel in doc.part.rels.values():
                if "image" in rel.target_ref:
                    has_images = True
                    field_stats["has_image"]["is_detected"] = True
                    break

            # 获取核心属性
            core_props = doc.core_properties
            has_metadata = False

            if core_props.title:
                has_metadata = True
                field_stats["document_title"]["is_detected"] = True
                field_stats["document_title"]["sample_values"].add(core_props.title)

            if core_props.author:
                has_metadata = True
                field_stats["author"]["is_detected"] = True
                field_stats["author"]["sample_values"].add(core_props.author)

            if core_props.created:
                has_metadata = True
                field_stats["created_date"]["is_detected"] = True
                field_stats["created_date"]["sample_values"].add(str(core_props.created))

            # 提取段落示例
            for idx, para in enumerate(doc.paragraphs[:10], start=1):
                if para.text.strip():
                    # 提取段落索引示例
                    if len(field_stats["paragraph_index"]["sample_values"]) < 5:
                        field_stats["paragraph_index"]["sample_values"].add(idx)

                    # 提取内容示例
                    if len(field_stats["content"]["sample_values"]) < 5:
                        field_stats["content"]["sample_values"].add(para.text[:200])

                    # 检测标题级别
                    if para.style.name.startswith("Heading"):
                        try:
                            level = int(para.style.name.split()[-1])
                            field_stats["heading_level"]["is_detected"] = True
                            if len(field_stats["heading_level"]["sample_values"]) < 5:
                                field_stats["heading_level"]["sample_values"].add(level)
                        except (ValueError, IndexError):
                            pass

            # 标记基础字段
            field_stats["paragraph_index"]["is_detected"] = True
            field_stats["content"]["is_detected"] = True

            # 表格检测
            if total_tables > 0:
                field_stats["is_table"]["is_detected"] = True
                field_stats["table_data"]["is_detected"] = True

            # 构建字段
            fields = self._build_docx_fields(field_stats)

            return {
                "fields": [f.model_dump() for f in fields],
                "total_rows": total_paragraphs,
                "total_columns": len(fields),
                "extraction_strategy": ExtractionStrategy.OFFICE_METADATA.value,
                "extraction_confidence": 0.85,
                "extraction_metadata": {
                    "document_type": "docx",
                    "total_paragraphs": total_paragraphs,
                    "total_tables": total_tables,
                    "has_images": has_images,
                    "has_metadata": has_metadata,
                },
            }
        except Exception as e:
            return {
                "fields": [],
                "total_rows": 0,
                "total_columns": 0,
                "extraction_strategy": ExtractionStrategy.OFFICE_METADATA.value,
                "extraction_confidence": 0.0,
                "extraction_metadata": {"error": str(e)},
            }

    def _extract_pptx(self, file_path: str) -> Dict[str, Any]:
        """抽取 PPTX 文件 Schema"""
        if Presentation is None:
            return {
                "fields": [],
                "total_rows": 0,
                "total_columns": 0,
                "extraction_strategy": ExtractionStrategy.OFFICE_METADATA.value,
                "extraction_confidence": 0.0,
                "extraction_metadata": {"error": "python-pptx not installed"},
            }

        try:
            prs = Presentation(file_path)

            # 收集字段统计信息
            field_stats = defaultdict(lambda: {
                "sample_values": set(),
                "is_detected": False,
            })

            # 统计信息
            total_slides = len(prs.slides)
            has_images = False
            has_tables = False

            # 检测幻灯片内容
            for slide_num, slide in enumerate(prs.slides[:10], start=1):
                # 提取幻灯片编号示例
                if len(field_stats["slide_number"]["sample_values"]) < 5:
                    field_stats["slide_number"]["sample_values"].add(slide_num)

                slide_text = []
                slide_title = None

                for shape in slide.shapes:
                    # 检测图片
                    if hasattr(shape, "image"):
                        has_images = True
                        field_stats["has_image"]["is_detected"] = True
                        field_stats["image_count"]["is_detected"] = True

                    # 检测表格
                    if hasattr(shape, "table"):
                        has_tables = True
                        field_stats["has_table"]["is_detected"] = True

                    # 提取文本
                    if hasattr(shape, "text") and shape.text.strip():
                        # 尝试识别标题
                        if not slide_title and hasattr(shape, "text_frame"):
                            if shape.text_frame and len(shape.text) < 200:
                                slide_title = shape.text.strip()
                        slide_text.append(shape.text.strip())

                # 提取标题示例
                if slide_title and len(field_stats["slide_title"]["sample_values"]) < 5:
                    field_stats["slide_title"]["is_detected"] = True
                    field_stats["slide_title"]["sample_values"].add(slide_title[:100])

                # 提取内容示例
                content = "\n".join(slide_text)
                if content and len(field_stats["content"]["sample_values"]) < 5:
                    field_stats["content"]["sample_values"].add(content[:300])

                # 提取备注示例
                if slide.has_notes_slide:
                    try:
                        notes_text = slide.notes_slide.notes_text_frame.text.strip()
                        if notes_text and len(field_stats["notes"]["sample_values"]) < 5:
                            field_stats["notes"]["is_detected"] = True
                            field_stats["notes"]["sample_values"].add(notes_text[:200])
                    except:
                        pass

            # 标记基础字段
            field_stats["slide_number"]["is_detected"] = True
            field_stats["content"]["is_detected"] = True

            # 构建字段
            fields = self._build_pptx_fields(field_stats)

            return {
                "fields": [f.model_dump() for f in fields],
                "total_rows": total_slides,
                "total_columns": len(fields),
                "extraction_strategy": ExtractionStrategy.OFFICE_METADATA.value,
                "extraction_confidence": 0.85,
                "extraction_metadata": {
                    "document_type": "pptx",
                    "total_slides": total_slides,
                    "has_images": has_images,
                    "has_tables": has_tables,
                },
            }
        except Exception as e:
            return {
                "fields": [],
                "total_rows": 0,
                "total_columns": 0,
                "extraction_strategy": ExtractionStrategy.OFFICE_METADATA.value,
                "extraction_confidence": 0.0,
                "extraction_metadata": {"error": str(e)},
            }

    def _extract_legacy_office(self, file_path: str, file_ext: str) -> Dict[str, Any]:
        """抽取旧版 Office 文档 Schema（DOC, PPT, RTF）"""
        # 旧格式文档需要额外的库支持，这里提供基础 Schema
        fields = []

        if file_ext == ".doc":
            # 基础 DOCX schema
            fields.append(
                FieldDefinition(
                    name="content",
                    type=FieldType.STRING,
                    description="Document content",
                    required=True,
                    unique=False,
                    indexed=False,
                )
            )
        elif file_ext == ".ppt":
            # 基础 PPTX schema
            fields.append(
                FieldDefinition(
                    name="content",
                    type=FieldType.STRING,
                    description="Slide content",
                    required=True,
                    unique=False,
                    indexed=False,
                )
            )
        elif file_ext == ".rtf":
            # RTF schema
            fields.append(
                FieldDefinition(
                    name="content",
                    type=FieldType.STRING,
                    description="RTF document content",
                    required=True,
                    unique=False,
                    indexed=False,
                )
            )

        return {
            "fields": [f.model_dump() for f in fields],
            "total_rows": 0,
            "total_columns": len(fields),
            "extraction_strategy": ExtractionStrategy.OFFICE_METADATA.value,
            "extraction_confidence": 0.50,  # 低置信度，因为无法完整解析
            "extraction_metadata": {
                "document_type": file_ext.lstrip("."),
                "note": "Legacy format - limited extraction capability",
            },
        }

    def _build_docx_fields(self, field_stats: Dict[str, Dict]) -> List[FieldDefinition]:
        """构建 DOCX 文档的字段定义"""
        fields = []

        # paragraph_index
        if field_stats["paragraph_index"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="paragraph_index",
                    type=FieldType.INTEGER,
                    description="Paragraph index in the document",
                    required=True,
                    unique=True,
                    indexed=True,
                    sample_values=sorted(list(field_stats["paragraph_index"]["sample_values"]))[:5],
                )
            )

        # content
        if field_stats["content"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="content",
                    type=FieldType.STRING,
                    description="Paragraph text content",
                    required=True,
                    unique=False,
                    indexed=False,
                    sample_values=list(field_stats["content"]["sample_values"])[:5],
                )
            )

        # heading_level
        if field_stats["heading_level"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="heading_level",
                    type=FieldType.INTEGER,
                    description="Heading level (1-9)",
                    required=False,
                    unique=False,
                    indexed=True,
                    sample_values=sorted(list(field_stats["heading_level"]["sample_values"]))[:5],
                )
            )

        # 元数据字段
        if field_stats["document_title"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="document_title",
                    type=FieldType.STRING,
                    description="Document title from properties",
                    required=False,
                    unique=False,
                    indexed=True,
                    sample_values=list(field_stats["document_title"]["sample_values"])[:5],
                )
            )

        if field_stats["author"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="author",
                    type=FieldType.STRING,
                    description="Document author",
                    required=False,
                    unique=False,
                    indexed=True,
                    sample_values=list(field_stats["author"]["sample_values"])[:5],
                )
            )

        if field_stats["created_date"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="created_date",
                    type=FieldType.DATETIME,
                    description="Document creation date",
                    required=False,
                    unique=False,
                    indexed=True,
                    sample_values=list(field_stats["created_date"]["sample_values"])[:5],
                )
            )

        # 表格字段
        if field_stats["is_table"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="is_table",
                    type=FieldType.BOOLEAN,
                    description="Whether this is a table element",
                    required=False,
                    unique=False,
                    indexed=True,
                    sample_values=[True],
                )
            )

        if field_stats["table_data"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="table_data",
                    type=FieldType.JSON,
                    description="Table data in JSON format",
                    required=False,
                    unique=False,
                    indexed=False,
                )
            )

        # 图片字段
        if field_stats["has_image"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="has_image",
                    type=FieldType.BOOLEAN,
                    description="Whether the paragraph contains images",
                    required=False,
                    unique=False,
                    indexed=True,
                    sample_values=[True],
                )
            )

        return fields

    def _build_pptx_fields(self, field_stats: Dict[str, Dict]) -> List[FieldDefinition]:
        """构建 PPTX 文档的字段定义"""
        fields = []

        # slide_number
        if field_stats["slide_number"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="slide_number",
                    type=FieldType.INTEGER,
                    description="Slide number in the presentation",
                    required=True,
                    unique=True,
                    indexed=True,
                    sample_values=sorted(list(field_stats["slide_number"]["sample_values"]))[:5],
                )
            )

        # slide_title
        if field_stats["slide_title"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="slide_title",
                    type=FieldType.STRING,
                    description="Slide title",
                    required=False,
                    unique=False,
                    indexed=True,
                    sample_values=list(field_stats["slide_title"]["sample_values"])[:5],
                )
            )

        # content
        if field_stats["content"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="content",
                    type=FieldType.STRING,
                    description="Slide text content",
                    required=True,
                    unique=False,
                    indexed=False,
                    sample_values=list(field_stats["content"]["sample_values"])[:5],
                )
            )

        # notes
        if field_stats["notes"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="notes",
                    type=FieldType.STRING,
                    description="Speaker notes for the slide",
                    required=False,
                    unique=False,
                    indexed=False,
                    sample_values=list(field_stats["notes"]["sample_values"])[:5],
                )
            )

        # 表格字段
        if field_stats["has_table"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="has_table",
                    type=FieldType.BOOLEAN,
                    description="Whether the slide contains tables",
                    required=False,
                    unique=False,
                    indexed=True,
                    sample_values=[True],
                )
            )

        # 图片字段
        if field_stats["has_image"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="has_image",
                    type=FieldType.BOOLEAN,
                    description="Whether the slide contains images",
                    required=False,
                    unique=False,
                    indexed=True,
                    sample_values=[True],
                )
            )

        if field_stats["image_count"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="image_count",
                    type=FieldType.INTEGER,
                    description="Number of images on the slide",
                    required=False,
                    unique=False,
                    indexed=False,
                )
            )

        return fields
