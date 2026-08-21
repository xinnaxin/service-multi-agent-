"""Human Agent - 转人工客服

优化点：
- 摘要和回复 LLM 调用并行执行
- OpenTelemetry 全链路追踪
"""
import asyncio
from datetime import datetime
from langchain_core.messages import HumanMessage, SystemMessage
from app.llm_factory import create_llm
from app.models.schemas import AgentState, Message
from app.observability.tracing import trace_agent, trace_llm

HUMAN_SYSTEM_PROMPT = """你是一个智能客服系统的转人工助手。
当系统无法自动处理用户请求时，负责安抚用户、生成摘要、告知转人工。
规则：态度友好真诚，用中文回答。"""


@trace_agent("human_agent")
async def human_agent(state: AgentState) -> AgentState:
    """Human Agent - 转人工客服处理"""
    user_input = state["user_input"]
    llm = create_llm(temperature=0.3)

    # 构建对话历史摘要
    messages = state.get("messages", [])
    history_summary = ""
    if messages:
        history_lines = []
        for msg in messages[-5:]:
            role = "用户" if msg.role == "user" else "客服"
            history_lines.append(f"[{role}]: {msg.content}")
        history_summary = "\n".join(history_lines)

    # 并行执行：摘要生成 + 回复生成（带追踪）
    @trace_llm("gen_summary")
    async def _gen_summary():
        return await llm.ainvoke([
            SystemMessage(content=HUMAN_SYSTEM_PROMPT),
            HumanMessage(content=f"""请为以下对话生成转人工客服摘要：
用户当前问题: {user_input}
对话历史: {history_summary or '无'}
请生成：1. 用户问题摘要 2. 已尝试方案 3. 建议关注重点"""),
        ])

    @trace_llm("gen_reply")
    async def _gen_reply():
        return await llm.ainvoke([
            SystemMessage(content=HUMAN_SYSTEM_PROMPT),
            HumanMessage(content=f"用户问题: {user_input}\n\n请生成友好的转人工回复。"),
        ])

    summary_response, final_response = await asyncio.gather(_gen_summary(), _gen_reply())

    answer = (
        f"{final_response.content}\n\n"
        f"--- 客服摘要 ---\n"
        f"{summary_response.content}\n"
        f"转接时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    )

    return {
        "user_input": state["user_input"],
        "intent": state.get("intent", "human"),
        "messages": state.get("messages", []),
        "result": "human_agent",
        "response": answer,
    }