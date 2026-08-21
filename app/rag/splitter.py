"""RAG 文本分割器 - 支持可配置的 chunk 大小和重叠"""
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.documents import Document
from app.config import settings


class TextSplitter:
    """文本分割器，将文档切分为指定大小的 chunk"""

    def __init__(
        self,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
    ):
        self.chunk_size = chunk_size or settings.chunk_size
        self.chunk_overlap = chunk_overlap or settings.chunk_overlap
        self._splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.chunk_size,
            chunk_overlap=self.chunk_overlap,
            separators=["\n\n", "\n", "。", "！", "？", "；", "，", " ", ""],
            length_function=len,
            add_start_index=True,
        )

    async def split_documents(self, documents: list[Document]) -> list[Document]:
        """将文档列表分割为 chunk"""
        chunks = self._splitter.split_documents(documents)
        return chunks

    async def split_text(self, text: str, metadata: dict | None = None) -> list[Document]:
        """将单段文本分割为 chunk"""
        doc = Document(page_content=text, metadata=metadata or {})
        return await self.split_documents([doc])