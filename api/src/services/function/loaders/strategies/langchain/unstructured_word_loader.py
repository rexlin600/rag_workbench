"""
Unstructured Word 加载器实现
支持 .doc 和 .docx 格式

重要提示：
- 处理 .doc 文件（旧版 Word 格式）时，必须安装 LibreOffice，没有替代方案
"""

import shutil
from typing import List, Dict, Any
from pathlib import Path
from src.services.function.loaders.factory.base import BaseLoader
from src.schemas.document import Document
from langchain_community.document_loaders import UnstructuredWordDocumentLoader as LangChainUnstructuredWordDocumentLoader


class UnstructuredWordDocumentLoader(BaseLoader):
    """Unstructured Word 加载器 - 使用 langchain_community.document_loaders.UnstructuredWordDocumentLoader
    
    支持格式：
    - .doc（旧版 Word 格式）- 必须安装 LibreOffice
    - .docx（新版 Word 格式）
    
    系统要求：
    处理 .doc 文件时，必须安装 LibreOffice，没有替代方案。
    """

    @classmethod
    def file_types(cls) -> List[str]:
        return [".docx", ".doc"]

    def _check_libreoffice_installed(self) -> bool:
        """检查系统中是否安装了 LibreOffice"""
        # 检查常见的 LibreOffice 可执行文件名称
        # soffice 是 LibreOffice 的主要命令行工具
        return shutil.which("soffice") is not None or shutil.which("libreoffice") is not None

    def _load_impl(self, file_path: str, **kwargs) -> List[Document]:
        """
        加载Word文档的具体实现（使用Unstructured）

        Args:
            file_path: Word文件路径（支持 .doc 和 .docx 格式）
            **kwargs: 额外参数
                - mode: 加载模式，默认 "single"，可选值: "single"（整个文件作为一个文档）或 "elements"（按元素分割）
                - strategy: 解析策略，默认 "auto"，可选值: "auto", "fast", "hi_res"
                - chunking_strategy: 分块策略，可选值: None, "by_title"（在 elements 模式下如何进一步分块）
                - unstructured_kwargs: 传递给 Unstructured 库的其他额外参数（字典）

        Returns:
            List[Document]: 文档列表

        重要提示:
            .doc 文件（旧版 Word 格式）必须安装 LibreOffice 才能处理，没有替代方案。
            如果处理 .doc 文件时未安装 LibreOffice，加载会失败并提示安装。
        """
        # 检查文件扩展名
        file_ext = Path(file_path).suffix.lower()
        if file_ext == ".doc":
            # 预先检查 LibreOffice 是否安装
            if not self._check_libreoffice_installed():
                raise RuntimeError(
                    f"加载 .doc 文件失败：系统中未检测到 LibreOffice。\n"
                    f"处理 .doc 文件（旧版 Word 格式）必须安装 LibreOffice，没有其他替代方案。\n"
                    f"请安装 LibreOffice：\n"
                    f"  - Mac: brew install --cask libreoffice\n"
                    f"  - Debian/Ubuntu: sudo apt-get install libreoffice\n"
                    f"  - 其他系统: https://www.libreoffice.org/get-help/install-howto/"
                )

            self.logger.info(
                f"检测到 .doc 文件（旧版 Word 格式），正在使用 UnstructuredWordDocumentLoader 处理。"
                f" 注意：处理 .doc 文件必须安装 LibreOffice，如果未安装请先安装 LibreOffice。"
            )
        elif file_ext not in [".docx"]:
            self.logger.warning(
                f"文件扩展名 {file_ext} 不是标准的 Word 格式（.doc 或 .docx），尝试继续处理..."
            )

        # 处理 mode 参数（默认 single）
        mode = kwargs.pop("mode", "single")
        if mode not in ["single", "elements"]:
            raise ValueError(f"mode 参数必须是 'single' 或 'elements'，当前值: {mode}")

        # 处理 strategy 参数（默认 auto）
        strategy = kwargs.pop("strategy", "auto")
        if not isinstance(strategy, str):
            raise ValueError(f"strategy 参数必须是字符串，当前值: {strategy}")
        valid_strategies = ["auto", "fast", "hi_res"]
        if strategy not in valid_strategies:
            raise ValueError(
                f"strategy 参数必须是以下值之一: {valid_strategies}，当前值: {strategy}"
            )

        # 处理 chunking_strategy 参数（可选）
        chunking_strategy = kwargs.pop("chunking_strategy", None)
        if chunking_strategy is not None:
            if not isinstance(chunking_strategy, str):
                raise ValueError(f"chunking_strategy 参数必须是字符串，当前值: {chunking_strategy}")
            valid_chunking_strategies = ["by_title"]
            if chunking_strategy not in valid_chunking_strategies:
                raise ValueError(
                    f"chunking_strategy 参数必须是以下值之一: {valid_chunking_strategies}，当前值: {chunking_strategy}"
                )

        # 处理 unstructured_kwargs 参数（字典，传递给 Unstructured 库）
        unstructured_kwargs = kwargs.pop("unstructured_kwargs", {})
        if not isinstance(unstructured_kwargs, dict):
            raise ValueError("unstructured_kwargs 必须是一个字典对象")

        # 将参数添加到 unstructured_kwargs 中（这些参数会传递给 unstructured 库）
        # 添加 strategy 参数（总是传递，因为有默认值）
        unstructured_kwargs["strategy"] = strategy

        # 添加 chunking_strategy 参数（仅在提供时传递）
        if chunking_strategy is not None:
            unstructured_kwargs["chunking_strategy"] = chunking_strategy

        # 合并其他剩余的 kwargs（如果有）
        unstructured_kwargs.update(kwargs)

        # 构建加载器参数
        loader_kwargs = {
            "file_path": file_path,
            "mode": mode,
        }

        # 将所有 unstructured 参数传递给加载器
        loader_kwargs.update(unstructured_kwargs)

        # 创建 LangChain 加载器（使用 UnstructuredWordDocumentLoader）
        loader = LangChainUnstructuredWordDocumentLoader(**loader_kwargs)

        # 加载文档（捕获 LibreOffice 相关错误）
        try:
            langchain_docs = loader.load()
        except FileNotFoundError as e:
            error_msg = str(e)
            if "soffice" in error_msg or "libreoffice" in error_msg.lower():
                file_ext_check = Path(file_path).suffix.lower()
                if file_ext_check == ".doc":
                    # .doc 文件必须使用 LibreOffice，没有替代方案
                    raise RuntimeError(
                        f"加载 .doc 文件失败：缺少 LibreOffice。\n"
                        f"处理 .doc 文件（旧版 Word 格式）必须安装 LibreOffice，没有其他替代方案。\n"
                        f"请安装 LibreOffice：\n"
                        f"  - Mac: brew install --cask libreoffice\n"
                        f"  - Debian/Ubuntu: sudo apt-get install libreoffice\n"
                        f"  - 其他系统: https://www.libreoffice.org/get-help/install-howto/\n"
                        f"原始错误: {error_msg}"
                    ) from e
                else:
                    # .docx 文件遇到 LibreOffice 错误时，正常抛出错误，无需特殊说明
                    raise RuntimeError(
                        f"加载 Word 文档失败：{error_msg}"
                    ) from e
            raise
        except Exception as e:
            error_msg = str(e)
            if "soffice" in error_msg or "libreoffice" in error_msg.lower():
                file_ext_check = Path(file_path).suffix.lower()
                if file_ext_check == ".doc":
                    # .doc 文件必须使用 LibreOffice，没有替代方案
                    raise RuntimeError(
                        f"加载 .doc 文件失败：缺少 LibreOffice。\n"
                        f"处理 .doc 文件（旧版 Word 格式）必须安装 LibreOffice，没有其他替代方案。\n"
                        f"请安装 LibreOffice：\n"
                        f"  - Mac: brew install --cask libreoffice\n"
                        f"  - Debian/Ubuntu: sudo apt-get install libreoffice\n"
                        f"  - 其他系统: https://www.libreoffice.org/get-help/install-howto/\n"
                        f"原始错误: {error_msg}"
                    ) from e
                else:
                    # .docx 文件遇到 LibreOffice 错误时，正常抛出错误，无需特殊说明
                    raise RuntimeError(
                        f"加载 Word 文档失败：{error_msg}"
                    ) from e
            raise

        # 根据实际文件扩展名确定文件类型
        file_ext = Path(file_path).suffix.lower()
        file_type = "doc" if file_ext == ".doc" else "docx"

        # 转换为我们的 Document 模型
        documents = []
        for langchain_doc in langchain_docs:
            documents.append(
                Document(
                    content=langchain_doc.page_content,
                    metadata={
                        **langchain_doc.metadata,
                        "source": file_path,
                        "type": file_type,
                        "file_type": file_type,
                        "mode": mode,
                        "strategy": strategy,
                        "chunking_strategy": chunking_strategy,
                    },
                )
            )

        return documents

