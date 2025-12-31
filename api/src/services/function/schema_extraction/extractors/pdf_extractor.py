"""
PDF Schema 抽取器
"""

from collections import defaultdict
from typing import Any, Dict, List

try:
    import PyPDF2
except ImportError:
    PyPDF2 = None

from src.schemas.document_schema import ExtractionStrategy, FieldType
from src.schemas.document_schema import FieldDefinition

from .base_extractor import BaseSchemaExtractor


class PDFSchemaExtractor(BaseSchemaExtractor):
    """PDF 文件的 Schema 抽取器"""

    def extract(self, file_path: str, **kwargs) -> Dict[str, Any]:
        """
        抽取 PDF 文件的 Schema

        Args:
            file_path: PDF 文件路径
            **kwargs: 可选参数
                - sample_pages: 采样页数（默认 10）

        Returns:
            Schema 抽取结果
        """
        if PyPDF2 is None:
            return {
                "fields": [],
                "total_rows": 0,
                "total_columns": 0,
                "extraction_strategy": ExtractionStrategy.PDF_METADATA.value,
                "extraction_confidence": 0.0,
                "extraction_metadata": {"error": "PyPDF2 not installed"},
            }

        sample_pages = kwargs.get("sample_pages", 10)

        try:
            # 收集字段统计信息
            field_stats = defaultdict(lambda: {
                "sample_values": set(),
                "is_detected": False,
            })

            with open(file_path, "rb") as f:
                pdf_reader = PyPDF2.PdfReader(f)
                total_pages = len(pdf_reader.pages)

                # 获取 PDF 元数据
                metadata = pdf_reader.metadata if pdf_reader.metadata else {}

                # 提取元数据示例值
                if metadata:
                    if metadata.get("/Title"):
                        field_stats["document_title"]["is_detected"] = True
                        field_stats["document_title"]["sample_values"].add(str(metadata["/Title"]))

                    if metadata.get("/Author"):
                        field_stats["author"]["is_detected"] = True
                        field_stats["author"]["sample_values"].add(str(metadata["/Author"]))

                    if metadata.get("/Subject"):
                        field_stats["subject"]["is_detected"] = True
                        field_stats["subject"]["sample_values"].add(str(metadata["/Subject"]))

                    if metadata.get("/CreationDate"):
                        field_stats["creation_date"]["is_detected"] = True
                        field_stats["creation_date"]["sample_values"].add(str(metadata["/CreationDate"]))

                # 分析采样页面
                has_images = False
                has_tables = False
                sampled_pages = min(sample_pages, total_pages)

                for i in range(sampled_pages):
                    page = pdf_reader.pages[i]

                    # 提取页面编号示例
                    if len(field_stats["page_number"]["sample_values"]) < 5:
                        field_stats["page_number"]["sample_values"].add(i + 1)

                    # 检测图片
                    if "/XObject" in page.get("/Resources", {}):
                        try:
                            x_objects = page["/Resources"]["/XObject"].get_object()
                            for obj in x_objects.values():
                                if obj.get("/Subtype") == "/Image":
                                    has_images = True
                                    field_stats["has_image"]["is_detected"] = True
                                    field_stats["image_count"]["is_detected"] = True
                                    break
                        except:
                            pass

                    # 提取文本内容示例
                    try:
                        text = page.extract_text()
                        if text:
                            text_cleaned = text.strip()
                            if text_cleaned and len(field_stats["content"]["sample_values"]) < 5:
                                field_stats["content"]["sample_values"].add(text_cleaned[:300])

                            # 检测表格（启发式：多个连续空格或制表符）
                            if "  " in text or "\t" in text:
                                has_tables = True
                                field_stats["has_table"]["is_detected"] = True
                                field_stats["table_data"]["is_detected"] = True

                            # 尝试提取章节标题（简单启发式：首行或全大写行）
                            lines = text_cleaned.split('\n')
                            for line in lines[:3]:  # 检查前3行
                                if line and (line.isupper() or len(line) < 100):
                                    if len(field_stats["section_title"]["sample_values"]) < 5:
                                        field_stats["section_title"]["sample_values"].add(line[:100])
                                        field_stats["section_title"]["is_detected"] = True
                                    break
                    except:
                        pass

                # 标记基础字段为已检测
                field_stats["page_number"]["is_detected"] = True
                field_stats["content"]["is_detected"] = True

            # 构建字段定义
            fields = self._build_pdf_fields(field_stats)

            return {
                "fields": [f.model_dump() for f in fields],
                "total_rows": total_pages,
                "total_columns": len(fields),
                "extraction_strategy": ExtractionStrategy.PDF_METADATA.value,
                "extraction_confidence": 0.75,
                "extraction_metadata": {
                    "total_pages": total_pages,
                    "sampled_pages": sampled_pages,
                    "has_images": has_images,
                    "has_tables": has_tables,
                    "pdf_metadata": {
                        k: str(v) for k, v in metadata.items() if v is not None
                    } if metadata else {},
                },
            }
        except Exception as e:
            return {
                "fields": [],
                "total_rows": 0,
                "total_columns": 0,
                "extraction_strategy": ExtractionStrategy.PDF_METADATA.value,
                "extraction_confidence": 0.0,
                "extraction_metadata": {"error": str(e)},
            }

    def _build_pdf_fields(self, field_stats: Dict[str, Dict]) -> List[FieldDefinition]:
        """构建 PDF 文件的字段定义"""
        fields = []

        # 基础字段 - page_number
        if field_stats["page_number"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="page_number",
                    type=FieldType.INTEGER,
                    description="Page number in the PDF",
                    required=True,
                    unique=True,
                    indexed=True,
                    sample_values=sorted(list(field_stats["page_number"]["sample_values"]))[:5],
                )
            )

        # 基础字段 - content
        if field_stats["content"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="content",
                    type=FieldType.STRING,
                    description="Text content extracted from the page",
                    required=True,
                    unique=False,
                    indexed=False,
                    sample_values=list(field_stats["content"]["sample_values"])[:5],
                )
            )

        # section_title
        if field_stats["section_title"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="section_title",
                    type=FieldType.STRING,
                    description="Section or chapter title",
                    required=False,
                    unique=False,
                    indexed=True,
                    sample_values=list(field_stats["section_title"]["sample_values"])[:5],
                )
            )

        # 元数据字段
        if field_stats["document_title"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="document_title",
                    type=FieldType.STRING,
                    description="Document title from metadata",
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
                    description="Document author from metadata",
                    required=False,
                    unique=False,
                    indexed=True,
                    sample_values=list(field_stats["author"]["sample_values"])[:5],
                )
            )

        if field_stats["subject"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="subject",
                    type=FieldType.STRING,
                    description="Document subject from metadata",
                    required=False,
                    unique=False,
                    indexed=True,
                    sample_values=list(field_stats["subject"]["sample_values"])[:5],
                )
            )

        if field_stats["creation_date"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="creation_date",
                    type=FieldType.DATETIME,
                    description="Document creation date",
                    required=False,
                    unique=False,
                    indexed=True,
                    sample_values=list(field_stats["creation_date"]["sample_values"])[:5],
                )
            )

        # 内容特征字段
        if field_stats["has_table"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="has_table",
                    type=FieldType.BOOLEAN,
                    description="Whether the page contains tables",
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
                    description="Extracted table data in JSON format",
                    required=False,
                    unique=False,
                    indexed=False,
                )
            )

        if field_stats["has_image"]["is_detected"]:
            fields.append(
                FieldDefinition(
                    name="has_image",
                    type=FieldType.BOOLEAN,
                    description="Whether the page contains images",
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
                    description="Number of images on the page",
                    required=False,
                    unique=False,
                    indexed=False,
                )
            )

        return fields
