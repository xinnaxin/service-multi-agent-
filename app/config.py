"""全局配置模块 - 使用 pydantic-settings 管理环境变量"""
from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    """应用配置，自动从 .env 文件和环境变量加载"""

    # LLM 配置（对话模型）
    openai_api_key: str = "your-api-key-here"
    openai_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"

    # 意图识别快速模型（轻量模型，仅输出 Agent 名称）
    fast_llm_model: str = ""  # 为空则使用 llm_model

    # Embedding 配置（可独立配置不同的 API）
    embedding_api_key: str = ""
    embedding_base_url: str = ""
    embedding_model: str = "text-embedding-3-small"

    # MySQL 配置
    mysql_host: str = "localhost"
    mysql_port: int = 3306
    mysql_user: str = "root"
    mysql_password: str = ""
    mysql_database: str = "service_agent"
    mysql_pool_size: int = 10

    # Milvus 配置
    milvus_host: str = "localhost"
    milvus_port: int = 19530
    milvus_user: str = ""
    milvus_password: str = ""
    milvus_secure: bool = False
    milvus_collection_name: str = "ecommerce_faq"

    # Redis 配置
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0
    redis_password: Optional[str] = None

    # 向量存储配置 (chromadb / milvus)
    vector_store_type: str = "chromadb"
    chroma_persist_dir: str = "./data/chroma_db"

    # RAG 配置
    chunk_size: int = 512
    chunk_overlap: int = 50
    top_k_retrieval: int = 5
    rerank_top_k: int = 3

    # HITL (Human-in-the-Loop) 人工审核配置
    hitl_refund_threshold: float = 500.00  # 退款金额 >= 该阈值时进入人工审核

    # 服务配置
    service_host: str = "0.0.0.0"
    service_port: int = 8000
    log_level: str = "info"

    # OpenTelemetry 追踪配置
    tracing_enabled: bool = True  # 是否启用追踪
    otlp_endpoint: str = "http://localhost:4318/v1/traces"  # OTLP HTTP 端点（Jaeger）

    # MCP (Model Context Protocol) 配置
    mcp_server_url: str = ""  # 远程 MCP Server URL（为空则本地 in-process 调用）
    mcp_timeout: float = 30.0  # MCP 工具调用超时（秒）

    @property
    def effective_embedding_api_key(self) -> str:
        """如果未单独配置 embedding key，则回退到 LLM 的 key"""
        return self.embedding_api_key or self.openai_api_key

    @property
    def effective_embedding_base_url(self) -> str:
        """如果未单独配置 embedding url，则回退到 LLM 的 url"""
        return self.embedding_base_url or self.openai_base_url

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
    }

    @property
    def redis_url(self) -> str:
        if self.redis_password:
            return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/{self.redis_db}"
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"


settings = Settings()