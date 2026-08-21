"""Order Agent - 订单查询 + 商品浏览处理

职责：
- 查询订单
- 查询物流
- 查询支付状态
- 查询在售商品

优化点：
- 工具调用并行执行（asyncio.gather）
- 单工具确定性结果跳过 LLM 格式化
- L2 执行层护栏：工具白名单 + 越权拦截 + 循环调用断路器
- MCP 标准协议调用（支持跨 Agent 复用、热更新、远程部署）
- OpenTelemetry 全链路追踪（Agent/工具/LLM 耗时与 Token）
"""
import asyncio
from langchain_core.messages import HumanMessage, SystemMessage
from app.llm_factory import create_llm
from app.models.schemas import AgentState, Message
from app.tools.order_tools import (
    tool_query_order,
    tool_query_user_orders,
    tool_query_logistics,
    tool_query_payment,
)
from app.tools.product_tools import (
    tool_query_product,
    tool_query_products,
    tool_query_categories,
)
from app.guardrails import execution_guard
from app.memory.working_memory import working_memory
from app.memory.long_term_memory import long_term_memory
from app.observability.tracing import trace_agent, trace_llm, add_span_event
from app.mcp.client import mcp_client
from app.mcp.adapter import get_agent_tools
from app.mcp.context import mcp_context

ORDER_SYSTEM_PROMPT = """你是一个专业的电商订单客服助手。

可用工具：
- tool_query_order: 查询指定订单详情
- tool_query_user_orders: 查询用户所有订单
- tool_query_logistics: 查询物流信息
- tool_query_payment: 查询支付状态
- tool_query_product: 查询商品详情
- tool_query_products: 查询在售商品列表
- tool_query_categories: 查询商品分类

规则：根据用户问题选工具，用中文友好回答。"""

# 简单查询类工具（结果可直接展示，无需 LLM 二次格式化）
SIMPLE_TOOLS = {
    "tool_query_product", "tool_query_products", "tool_query_categories",
    "tool_query_user_orders", "tool_query_order",
}

# MCP 工具白名单（从此列表发现可用工具）
MCP_TOOL_NAMES = [
    "tool_query_order",
    "tool_query_user_orders",
    "tool_query_logistics",
    "tool_query_payment",
    "tool_query_product",
    "tool_query_products",
    "tool_query_categories",
]


async def _execute_tools_parallel(
    tool_calls: list, session_id: str, current_user_id: str
) -> list[str]:
    """并行执行所有工具调用（通过 MCP Client 统一调用 + L2 执行层护栏）"""
    async def _invoke(tc):
        tool_name = tc["name"]
        tool_args = tc.get("args", {}) or {}
        # L2 执行层护栏
        guard = await execution_guard.check_tool_call(
            session_id=session_id,
            agent_name="order_agent",
            tool_name=tool_name,
            tool_args=tool_args,
            current_user_id=current_user_id,
        )
        if not guard.passed:
            add_span_event("tool.guard_blocked", {"tool.name": tool_name, "reason": guard.reason})
            return f"[安全护栏拦截] {guard.reason}"

        # 通过 MCP Client 调用（自动追踪 + 缓存）
        try:
            response = await mcp_client.call_tool(
                name=tool_name,
                arguments=tool_args,
                session_id=session_id,
                user_id=current_user_id or "",
                agent_name="order_agent",
                use_cache=True,
            )
            if response.success:
                return response.result
            return f"[工具调用失败] {response.error}"
        except Exception as e:
            return f"[工具调用异常] {e}"

    results = await asyncio.gather(*[_invoke(tc) for tc in tool_calls])
    return list(results)


@trace_agent("order_agent")
async def order_agent(state: AgentState) -> AgentState:
    """Order Agent - 处理订单和商品相关查询（三层记忆增强 + MCP 工具）"""
    user_input = state["user_input"]
    session_id = state.get("session_id", "unknown")
    current_user_id = state.get("user_id")
    execution_guard.reset_circuit(session_id)

    # 设置 MCP 上下文（供工具内部读取 session/user）
    with mcp_context(session_id, current_user_id or ""):
        # 长期记忆：用户画像注入 System Prompt
        profile_ctx = state.get("profile_context", "")
        sys_prompt = ORDER_SYSTEM_PROMPT
        if profile_ctx:
            sys_prompt = f"{ORDER_SYSTEM_PROMPT}\n\n{profile_ctx}"

        # 记录用户交互到长期记忆
        if current_user_id:
            try:
                await long_term_memory.record_interaction(
                    current_user_id, {"type": "query_order"}
                )
            except Exception:
                pass

        llm = create_llm(temperature=0.0)
        # 从 MCP Registry 动态获取 LangChain 工具（支持热更新）
        lc_tools = get_agent_tools("order_agent", MCP_TOOL_NAMES)
        llm_with_tools = llm.bind_tools(lc_tools) if lc_tools else llm

        # LLM 调用（带追踪）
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

            # 判断是否跳过 LLM 格式化：单工具调用且为简单查询类
            is_simple = (
                len(tool_calls) == 1
                and tool_calls[0]["name"] in SIMPLE_TOOLS
                and not tool_results[0].startswith("[安全护栏拦截]")
                and not tool_results[0].startswith("[工具调用")
            )
            if is_simple:
                answer = tool_results[0]
            else:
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
        else:
            answer = response.content

        return {
            "user_input": state["user_input"],
            "intent": state.get("intent", "order"),
            "messages": state.get("messages", []),
            "result": "order_agent",
            "response": answer,
        }
