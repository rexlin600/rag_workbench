"""
Docx2txtLoader 加载器实现
"""

from pathlib import Path
from typing import List

from langchain_community.document_loaders import Docx2txtLoader as LangChainDocx2txtLoader

from lite_platform.schemas.datahub.pipeline.dto.document_structure_dto import Document
from lite_platform.services.datahub.engine.loaders.base import BaseLoader


class Docx2txtLoader(BaseLoader):
    """Docx2txtLoader 加载器 - 使用 langchain_community.document_loaders.Docx2txtLoader"""

    @classmethod
    def file_types(cls) -> List[str]:
        return [".docx"]

    def _load_impl(self, file_path: str, **kwargs) -> List[Document]:
        """
        加载Word文档的具体实现（使用docx2txt）

        Args:
            file_path: Word文件路径
            **kwargs: 额外参数（docx2txt loader 通常不需要额外参数）

        Returns:
            List[Document]: 文档列表

        注意:
            此加载器仅支持 .docx 格式（新版 Word 格式）。
            对于 .doc 格式（旧版 Word 格式），请使用 unstructured_word_loader。
        """
        # 检查文件扩展名
        file_ext = Path(file_path).suffix.lower()
        if file_ext == ".doc":
            raise ValueError(
                f"Docx2txtLoader 不支持 .doc 格式（旧版 Word 格式）。\n"
                f"文件: {file_path}\n"
                f"解决方案：\n"
                f"1. 将文件转换为 .docx 格式（在 Word 中打开并另存为 .docx）\n"
                f"2. 或使用 unstructured_word_loader 来处理 .doc 文件（需要安装 LibreOffice）"
            )
        elif file_ext not in [".docx"]:
            self.logger.warning(
                f"文件扩展名 {file_ext} 不是标准的 .docx 格式，尝试继续处理..."
            )

        # 构建加载器参数
        loader_kwargs = {
            "file_path": file_path,
        }

        # 创建 LangChain 加载器
        loader = LangChainDocx2txtLoader(**loader_kwargs)

        # 加载文档（捕获 ZIP 文件相关错误）
        try:
            langchain_docs = loader.load()
        except Exception as e:
            error_msg = str(e)
            if "not a zip file" in error_msg.lower() or "BadZipFile" in error_msg:
                raise ValueError(
                    f"加载 Word 文档失败：文件格式不正确。\n"
                    f"Docx2txtLoader 仅支持 .docx 格式（新版 Word 格式，本质上是 ZIP 文件）。\n"
                    f"文件: {file_path}\n"
                    f"可能的原因：\n"
                    f"1. 文件是 .doc 格式（旧版 Word 格式），请使用 unstructured_word_loader\n"
                    f"2. 文件已损坏或不是有效的 Word 文档\n"
                    f"解决方案：\n"
                    f"1. 将文件转换为 .docx 格式（在 Word 中打开并另存为 .docx）\n"
                    f"2. 或使用 unstructured_word_loader 来处理 .doc 文件（需要安装 LibreOffice）\n"
                    f"原始错误: {error_msg}"
                ) from e
            raise

        # 转换为我们的 Document 模型
        documents = []
        for langchain_doc in langchain_docs:
            documents.append(
                Document(
                    content=langchain_doc.page_content,
                    metadata={
                        **langchain_doc.metadata,
                        "source": file_path,
                        "type": "docx",
                        "file_type": "docx",
                    },
                )
            )

        return documents

