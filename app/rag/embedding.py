"""RAG 嵌入模型 - 支持 OpenAI 兼容和千问 DashScope 原生 API"""
import logging
from typing import List
import httpx
from langchain_core.embeddings import Embeddings
from app.config import settings

logger = logging.getLogger(__name__)


class DashScopeEmbeddings(Embeddings):
    """千问 DashScope 原生 Embedding API 封装"""

    def __init__(
        self,
        model: str = "text-embedding-v2",
        api_key: str | None = None,
        base_url: str = "https://dashscope.aliyuncs.com/api/v1/services/embeddings/text-embedding/text-embedding",
    ):
        self.model = model
        self.api_key = api_key or settings.effective_embedding_api_key
        self.base_url = base_url

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """同步批量嵌入文档"""
        embeddings = []
        for text in texts:
            result = self._call_api(text)
            embeddings.append(result)
        return embeddings

    def embed_query(self, text: str) -> List[float]:
        """同步嵌入查询文本"""
        return self._call_api(text)

    async def aembed_documents(self, texts: List[str]) -> List[List[float]]:
        """异步批量嵌入文档"""
        results = []
        async with httpx.AsyncClient(timeout=30.0) as client:
            for text in texts:
                resp = await self._async_call_api(client, text)
                results.append(resp)
        return results

    async def aembed_query(self, text: str) -> List[float]:
        """异步嵌入查询文本"""
        async with httpx.AsyncClient(timeout=30.0) as client:
            return await self._async_call_api(client, text)

    def _call_api(self, text: str) -> List[float]:
        """同步调用 DashScope API"""
        with httpx.Client(timeout=30.0) as client:
            return self._do_call(client, text)

    async def _async_call_api(self, client: httpx.AsyncClient, text: str) -> List[float]:
        """异步调用 DashScope API"""
        return await self._do_async_call(client, text)

    def _do_call(self, client: httpx.Client, text: str) -> List[float]:
        """执行同步 API 调用"""
        response = client.post(
            self.base_url,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model,
                "input": {"texts": [text]},
            },
        )
        response.raise_for_status()
        data = response.json()
        return self._parse_response(data)

    async def _do_async_call(self, client: httpx.AsyncClient, text: str) -> List[float]:
        """执行异步 API 调用"""
        response = await client.post(
            self.base_url,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model,
                "input": {"texts": [text]},
            },
        )
        response.raise_for_status()
        data = response.json()
        return self._parse_response(data)

    def _parse_response(self, data: dict) -> List[float]:
        """解析 DashScope API 响应"""
        output = data.get("output", {})
        embeddings = output.get("embeddings", [])
        if embeddings:
            return embeddings[0].get("embedding", [])
        return []


class EmbeddingModel:
    """嵌入模型封装，自动选择适配器"""

    def __init__(self):
        self._model = None

    def get_model(self):
        """获取嵌入模型实例"""
        if self._model is None:
            base_url = settings.effective_embedding_base_url
            # 千问 DashScope 使用原生 API
            if "dashscope.aliyuncs.com" in base_url:
                logger.info("检测到千问 DashScope，使用原生 Embedding API")
                self._model = DashScopeEmbeddings(
                    model=settings.embedding_model,
                    api_key=settings.effective_embedding_api_key,
                )
            else:
                # OpenAI 兼容 API
                from langchain_openai import OpenAIEmbeddings
                self._model = OpenAIEmbeddings(
                    model=settings.embedding_model,
                    openai_api_key=settings.effective_embedding_api_key,
                    openai_api_base=base_url,
                )
        return self._model

    async def embed_query(self, text: str) -> List[float]:
        """对查询文本进行嵌入"""
        model = self.get_model()
        return await model.aembed_query(text)

    async def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """对文档列表进行批量嵌入"""
        model = self.get_model()
        return await model.aembed_documents(texts)