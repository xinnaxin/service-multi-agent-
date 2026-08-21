"""LLM 工厂 - 统一创建和管理 LLM 实例"""
from langchain_openai import ChatOpenAI
from app.config import settings


def create_llm(
    temperature: float = 0.0,
    model: str | None = None,
    max_tokens: int | None = None,
) -> ChatOpenAI:
    """创建 LLM 实例

    Args:
        temperature: 温度参数，0为确定性输出
        model: 模型名称，默认使用配置中的模型
        max_tokens: 最大输出 token 数，None 使用默认值

    Returns:
        ChatOpenAI 实例
    """
    kwargs = dict(
        model=model or settings.llm_model,
        temperature=temperature,
        openai_api_key=settings.openai_api_key,
        openai_api_base=settings.openai_base_url,
    )
    if max_tokens is not None:
        kwargs["max_tokens"] = max_tokens
    return ChatOpenAI(**kwargs)


def create_fast_llm(
    temperature: float = 0.0,
    max_tokens: int = 10,
) -> ChatOpenAI:
    """创建快速 LLM 实例（用于意图识别等简单任务）

    使用更轻量的模型 + 极小的 max_tokens 来加速响应。
    仅需输出一个 Agent 名称，10 个 token 足够。

    Args:
        temperature: 温度参数
        max_tokens: 最大输出 token 数

    Returns:
        ChatOpenAI 实例（轻量配置）
    """
    model = settings.fast_llm_model or settings.llm_model
    return ChatOpenAI(
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
        openai_api_key=settings.openai_api_key,
        openai_api_base=settings.openai_base_url,
    )