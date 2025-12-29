"""
PyMuPDF4LLM Loader Implementation - Converts PDF to Markdown
"""
from typing import List, Dict, Any
from src.services.function.loaders.factory.base import BaseLoader
from src.schemas.document import Document
import pymupdf4llm

class PyMuPDF4LLMLoader(BaseLoader):
    """
    PyMuPDF4LLM Loader - Uses pymupdf4llm to load a PDF and convert it to Markdown.
    """

    @classmethod
    def file_types(cls) -> List[str]:
        return [".pdf"]

    def _load_impl(self, file_path: str, **kwargs: Any) -> List[Document]:
        """
        Load a PDF file and convert its content to Markdown.
        
        Args:
            file_path: The path to the PDF file.
            **kwargs: Additional parameters for pymupdf4llm.to_markdown, such as:
                - pages (List[int]): A list of page numbers to process.
                - hdr_info (bool): Whether to auto-identify headers.
                - write_images (bool): Whether to extract and save images.
                - image_path (str): The directory to save images.
                - image_format (str): The format for saved images (e.g., "png").
                - graphics (bool): Whether to convert vector graphics.
                - page_chunks (bool): Whether to return a list of markdown content per page.
        
        Returns:
            A list of Document objects. If page_chunks is True, each Document corresponds
            to a page; otherwise, a single Document contains the full text.
        """
        try:
            # Extract relevant parameters for pymupdf4llm, providing defaults if necessary
            to_markdown_params: Dict[str, Any] = {
                "pages": kwargs.get("pages"),
                "hdr_info": kwargs.get("hdr_info", True),
                "write_images": kwargs.get("write_images", False),
                "image_path": kwargs.get("image_path"),
                "image_format": kwargs.get("image_format"),
                "graphics": kwargs.get("graphics", True),
                "page_chunks": kwargs.get("page_chunks", False),
            }

            # Filter out None values so we don't pass them to the function
            # if they were not provided in the loader's default or user params.
            final_params = {k: v for k, v in to_markdown_params.items() if v is not None}

            self.logger.info(f"Calling pymupdf4llm.to_markdown with params: {final_params}")
            
            # Convert the PDF to Markdown using pymupdf4llm
            output = pymupdf4llm.to_markdown(file_path, **final_params)
            
            documents: List[Document] = []
            
            # If page_chunks is True, output is a list of dictionaries
            if isinstance(output, list):
                for i, page_output in enumerate(output):
                    page_content = page_output.get("text", "") # pymupdf4llm returns a dict with a 'text' key
                    page_num = final_params.get("pages", [])
                    page_index = page_num[i] if page_num and i < len(page_num) else i
                    doc = Document(
                        content=page_content,
                        metadata={
                            "source": file_path,
                            "file_type": "pdf",
                            "page": page_index
                        }
                    )
                    documents.append(doc)
            # If page_chunks is False, output is a single string
            elif isinstance(output, str):
                doc = Document(
                    content=output,
                    metadata={
                        "source": file_path,
                        "file_type": "pdf",
                    }
                )
                documents.append(doc)

            return documents
        except Exception as e:
            self.logger.error(f"Failed to load and convert PDF to Markdown: {e}", exc_info=True)
            raise