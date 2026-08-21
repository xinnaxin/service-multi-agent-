"""FAQ Agent - 知识库查询与 RAG 回答

优化点：
- 本地知识库关键词快速命中（跳过 LLM，<100ms）
- 工具调用并行执行
- 常见问题 Redis 缓存
- L2 执行层护栏：工具白名单 + 越权拦截 + 循环调用断路器
- MCP 标准协议调用 + OpenTelemetry 全链路追踪
"""
import asyncio
import hashlib
import json
from langchain_core.messages import HumanMessage, SystemMessage
from app.llm_factory import create_llm
from app.models.schemas import AgentState, Message
from app.tools.faq_tools import tool_search_knowledge_base, _search_builtin_knowledge, _BUILTIN_KNOWLEDGE
from app.services.redis_cache import redis_cache
from app.guardrails import execution_guard
from app.memory.working_memory import working_memory
from app.memory.long_term_memory import long_term_memory
from app.observability.tracing import trace_agent, trace_llm, add_span_event
from app.mcp.client import mcp_client
from app.mcp.adapter import get_agent_tools
from app.mcp.context import mcp_context

FAQ_SYSTEM_PROMPT = """你是一个专业的电商客服FAQ助手。

规则：
1. 使用 tool_search_knowledge_base 检索知识库
2. 基于检索到的参考信息，用自己的话自然地回答用户问题，不要暴露检索过程或引用标记
3. 如果检索到的参考信息不足以回答问题，建议用户转人工客服
4. 用中文回答。"""

FAQ_CACHE_TTL = 3600  # FAQ 缓存 1 小时


def _faq_cache_key(query: str) -> str:
    return f"faq:cache:{hashlib.md5(query.strip().encode()).hexdigest()[:16]}"


def _try_local_faq_hit(user_input: str) -> str | None:
    """本地知识库关键词快速命中（跳过 LLM）

    命中条件：用户输入包含知识库任一关键词，直接返回对应内容。
    避免简单 FAQ 走完整 LLM 链路，响应时间从 3-5s 降到 <100ms。
    """
    normalized = user_input.strip()
    if not normalized or len(normalized) > 200:
        return None
    # 精确关键词命中
    for keyword, content in _BUILTIN_KNOWLEDGE.items():
        if keyword in normalized:
            return content
    return None


@trace_agent("faq_agent")
async def faq_agent(state: AgentState) -> AgentState:
    """FAQ Agent - 使用 RAG 回答用户问题（三层记忆增强 + MCP 工具）"""
    user_input = state["user_input"]
    normalized = user_input.strip()
    session_id = state.get("session_id", "unknown")
    current_user_id = state.get("user_id")
    execution_guard.reset_circuit(session_id)

    with mcp_context(session_id, current_user_id or ""):
        # 长期记忆：用户画像注入 System Prompt
        profile_ctx = state.get("profile_context", "")
        sys_prompt = FAQ_SYSTEM_PROMPT
        if profile_ctx:
            sys_prompt = f"{FAQ_SYSTEM_PROMPT}\n\n{profile_ctx}"

        # 1. 尝试 Redis 缓存命中
        if redis_cache.is_connected:
            cached = await redis_cache.redis.get(_faq_cache_key(normalized))
            if cached:
                return {
                    "user_input": state["user_input"],
                    "intent": state.get("intent", "faq"),
                    "messages": state.get("messages", []),
                    "result": "faq_agent",
                    "response": cached,
                }

        # 2. 本地知识库快速命中（跳过 LLM，<100ms）
        local_answer = _try_local_faq_hit(user_input)
        if local_answer:
            # 记录用户交互到长期记忆
            if current_user_id:
                try:
                    await long_term_memory.record_interaction(
                        current_user_id, {"type": "faq", "question": normalized[:50]}
                    )
                except Exception:
                    pass
            # 写入 Redis 缓存
            if redis_cache.is_connected:
                await redis_cache.redis.setex(_faq_cache_key(normalized), FAQ_CACHE_TTL, local_answer)
            return {
                "user_input": state["user_input"],
                "intent": state.get("intent", "faq"),
                "messages": state.get("messages", []),
                "result": "faq_agent",
                "response": local_answer,
            }

        # 3. LLM 判断 + 工具调用（惰性创建 LLM）
        llm = create_llm(temperature=0.3)
        # 从 MCP Registry 动态获取 LangChain 工具
        lc_tools = get_agent_tools("faq_agent", ["tool_search_knowledge_base"])
        llm_with_tools = llm.bind_tools(lc_tools) if lc_tools else llm

        @trace_llm("intent_and_tools")
        async def _invoke_llm(messages):
            return await llm_with_tools.ainvoke(messages)

        response = await _invoke_llm([
            SystemMessage(content=sys_prompt),
            HumanMessage(content=user_input),
        ])

        tool_calls = getattr(response, "tool_calls", None)
        retrieval_context = None

        if tool_calls:
            async def _invoke(tc):
                tool_name = tc["name"]
                tool_args = tc.get("args", {}) or {}
                # L2 执行层护栏
                guard = await execution_guard.check_tool_call(
                    session_id=session_id,
                    agent_name="faq_agent",
                    tool_name=tool_name,
                    tool_args=tool_args,
                    current_user_id=current_user_id,
                )
                if not guard.passed:
                    add_span_event("tool.guard_blocked", {"tool.name": tool_name, "reason": guard.reason})
                    return f"[安全护栏拦截] {guard.reason}"
                # 通过 MCP Client 调用（自动追踪 + 缓存）
                try:
                    mcp_resp = await mcp_client.call_tool(
                        name=tool_name,
                        arguments=tool_args,
                        session_id=session_id,
                        user_id=current_user_id or "",
                        agent_name="faq_agent",
                        use_cache=True,
                    )
                    if mcp_resp.success:
                        return mcp_resp.result
                    return f"[工具调用失败] {mcp_resp.error}"
                except Exception as e:
                    return f"[工具调用异常] {e}"

            results = await asyncio.gather(*[_invoke(tc) for tc in tool_calls])
            # 过滤空结果（工具可能返回空字符串）
            valid_results = [r for r in results if r and r.strip()]
            retrieval_context = "\n\n".join(valid_results) if valid_results else ""
            context = retrieval_context

            @trace_llm("format_response")
            async def _format_response(messages):
                return await llm.ainvoke(messages)

            if context:
                final_response = await _format_response([
                    SystemMessage(content=sys_prompt),
                    HumanMessage(content=user_input),
                    SystemMessage(content=f'参考信息（仅供你参考，不要在回答中提及"参考信息"或任何检索标记）：\n{context}'),
                ])
            else:
                # 无检索结果：让 LLM 直接回答，或建议转人工
                final_response = await _format_response([
                    SystemMessage(content=sys_prompt),
                    HumanMessage(content=user_input),
                ])
            answer = final_response.content
        else:
            answer = response.content

        # 记录用户交互到长期记忆
        if current_user_id:
            try:
                await long_term_memory.record_interaction(
                    current_user_id, {"type": "faq", "question": normalized[:50]}
                )
            except Exception:
                pass

        # 4. 写入 Redis 缓存
        if redis_cache.is_connected and answer and not retrieval_context:
            await redis_cache.redis.setex(_faq_cache_key(normalized), FAQ_CACHE_TTL, answer)

        return {
            "user_input": state["user_input"],
            "intent": state.get("intent", "faq"),
            "messages": state.get("messages", []),
            "result": "faq_agent",
            "response": answer,
        }