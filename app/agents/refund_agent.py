"""Refund Agent - 退款处理

优化点：
- 工具调用并行执行
- L2 执行层护栏：工具白名单 + 越权拦截 + 循环调用断路器
- MCP 标准协议调用（支持跨 Agent 复用、热更新、远程部署）
- OpenTelemetry 全链路追踪（Agent/工具/LLM 耗时与 Token）
"""
import asyncio
from langchain_core.messages import HumanMessage, SystemMessage
from app.llm_factory import create_llm
from app.models.schemas import AgentState, Message
from app.tools.refund_tools import (
    tool_create_refund,
    tool_query_refund,
    tool_query_refunds_by_order,
    tool_query_refunds_by_user,
)
from app.guardrails import execution_guard
from app.memory.working_memory import working_memory
from app.memory.long_term_memory import long_term_memory
from app.observability.tracing import trace_agent, trace_llm, add_span_event
from app.mcp.client import mcp_client
from app.mcp.adapter import get_agent_tools
from app.mcp.context import mcp_context

REFUND_SYSTEM_PROMPT = """你是一个专业的电商退款客服助手。

可用工具：
- tool_create_refund: 创建退款申请（需要 order_id, user_id, reason）
- tool_query_refund: 查询退款状态（需要 refund_id）
- tool_query_refunds_by_order: 查询订单关联的退款记录
- tool_query_refunds_by_user: 查询用户的所有退款记录

规则：信息不完整时主动询问，用中文友好回答。"""

# 不缓存结果的工具（写入类工具）
NON_CACHE_TOOLS = {"tool_create_refund"}

# MCP 工具白名单
MCP_TOOL_NAMES = [
    "tool_create_refund",
    "tool_query_refund",
    "tool_query_refunds_by_order",
    "tool_query_refunds_by_user",
]


async def _execute_tools_parallel(
    tool_calls: list, session_id: str, current_user_id: str
) -> list[str]:
    """并行执行所有工具调用（通过 MCP Client + L2 执行层护栏）"""
    async def _invoke(tc):
        tool_name = tc["name"]
        tool_args = tc.get("args", {}) or {}
        # L2 执行层护栏
        guard = await execution_guard.check_tool_call(
            session_id=session_id,
            agent_name="refund_agent",
            tool_name=tool_name,
            tool_args=tool_args,
            current_user_id=current_user_id,
        )
        if not guard.passed:
            add_span_event("tool.guard_blocked", {"tool.name": tool_name, "reason": guard.reason})
            return f"[安全护栏拦截] {guard.reason}"

        # 通过 MCP Client 调用（自动追踪 + 缓存控制）
        try:
            response = await mcp_client.call_tool(
                name=tool_name,
                arguments=tool_args,
                session_id=session_id,
                user_id=current_user_id or "",
                agent_name="refund_agent",
                use_cache=tool_name not in NON_CACHE_TOOLS,
            )
            if response.success:
                return response.result
            return f"[工具调用失败] {response.error}"
        except Exception as e:
            return f"[工具调用异常] {e}"

    results = await asyncio.gather(*[_invoke(tc) for tc in tool_calls])
    return list(results)


@trace_agent("refund_agent")
async def refund_agent(state: AgentState) -> AgentState:
    """Refund Agent - 处理退款请求（三层记忆增强 + MCP 工具）"""
    user_input = state["user_input"]
    session_id = state.get("session_id", "unknown")
    current_user_id = state.get("user_id")
    # 每轮对话开始时重置断路器计数
    execution_guard.reset_circuit(session_id)

    with mcp_context(session_id, current_user_id or ""):
        # 长期记忆：用户画像注入 System Prompt
        profile_ctx = state.get("profile_context", "")
        sys_prompt = REFUND_SYSTEM_PROMPT
        if profile_ctx:
            sys_prompt = f"{REFUND_SYSTEM_PROMPT}\n\n{profile_ctx}"

        llm = create_llm(temperature=0.0)
        # 从 MCP Registry 动态获取 LangChain 工具
        lc_tools = get_agent_tools("refund_agent", MCP_TOOL_NAMES)
        llm_with_tools = llm.bind_tools(lc_tools) if lc_tools else llm

        @trace_llm("intent_and_tools")
        async def _invoke_llm(messages):
            return await llm_with_tools.ainvoke(messages)

        response = await _invoke_llm([
            SystemMessage(content=sys_prompt),
            HumanMessage(content=user_input),
        ])

        tool_calls = getattr(response, "tool_calls", None)

        if tool_calls:
            tool_results = await _execute_tools_parallel(tool_calls, session_id, current_user_id)
            context = "\n\n".join(tool_results)

            @trace_llm("format_response")
            async def _format_response(messages):
                return await llm.ainvoke(messages)
            final_response = await _format_response([
                SystemMessage(content=sys_prompt),
                HumanMessage(content=user_input),
                SystemMessage(content=f"工具查询结果:\n{context}\n\n请基于以上结果，用友好清晰的方式回答用户。"),
            ])
            answer = final_response.content

            # 如果触发了退款创建，记录到长期记忆
            if current_user_id and any(tc["name"] == "tool_create_refund" for tc in tool_calls):
                try:
                    await long_term_memory.record_interaction(
                        current_user_id,
                        {"type": "refund", "order_id": "auto", "amount": 0},
                    )
                except Exception:
                    pass
        else:
            answer = response.content

        return {
            "user_input": state["user_input"],
            "intent": state.get("intent", "refund"),
            "messages": state.get("messages", []),
            "result": "refund_agent",
            "response": answer,
        }
