"""Supervisor Agent - 意图分析与路由

职责：
- 分析用户意图
- 路由到合适的子 Agent
- 管理 State

优化点：
- 关键词快速路由（跳过 LLM 调用）
- 工作记忆意图缓存（相似输入秒级命中）
- 长期记忆用户画像注入（个性化路由）
- OpenTelemetry 全链路追踪（路由耗时与 LLM Token）
"""
import re
from langchain_core.messages import HumanMessage, SystemMessage
from app.llm_factory import create_fast_llm
from app.models.schemas import AgentState, AgentNode, Intent, Message
from app.memory.working_memory import working_memory
from app.memory.long_term_memory import long_term_memory
from app.observability.tracing import trace_agent, trace_llm, add_span_event


SUPERVISOR_SYSTEM_PROMPT = """你是智能客服调度员。分析意图并路由到专业 Agent。

可用 Agent:
- faq_agent: 退换货、配送、支付、售后、会员权益等知识类问题
- order_agent: 订单查询、物流、支付状态、商品查询
- refund_agent: 退款申请、退款状态查询
- human_agent: 转人工客服

只输出 Agent 名称（小写），不要输出其他内容。"""

# 关键词快速路由规则（前缀匹配，跳过 LLM 调用）
KEYWORD_ROUTES = [
    # 退款类
    (r"退款|退钱|退货|申请退款|退款状态|退款进度", "refund_agent"),
    # 订单查询类
    (r"订单|ORD-\d+|物流|快递|发货|到哪了|支付状态|支付成功|付款", "order_agent"),
    # 商品查询类
    (r"商品|产品|在售|有什么|有什么卖|分类|价格|多少钱|尺码|库存|颜色|款式", "order_agent"),
    # FAQ 知识类
    (r"退换货|换货|配送|包邮|运费|支付方式|售后|保修|会员|优惠券|积分|怎么|如何|政策|规则|流程|几天|多久", "faq_agent"),
    # 转人工
    (r"转人工|人工客服|人工服务|找客服|找真人|投诉", "human_agent"),
]


def _fast_route(user_input: str) -> str | None:
    """关键词快速路由，命中则跳过 LLM 调用"""
    for pattern, agent in KEYWORD_ROUTES:
        if re.search(pattern, user_input):
            return agent
    return None


@trace_agent("supervisor")
async def supervisor_agent(state: AgentState) -> AgentState:
    """Supervisor Agent - 分析意图并路由（三层记忆增强 + 全链路追踪）"""
    user_input = state["user_input"]
    user_id = state.get("user_id")

    # ======== 长期记忆：加载用户画像上下文 ========
    profile_context = ""
    if user_id:
        try:
            profile_context = await long_term_memory.build_profile_context(user_id)
        except Exception:
            pass  # 长期记忆不可用时不阻塞

    # ======== 工作记忆：意图缓存命中 ========
    agent_name = working_memory.get_intent(user_input)
    if agent_name:
        add_span_event("supervisor.intent_cache_hit", {"agent.target": agent_name})

    if not agent_name:
        # 关键词快速路由（跳过 LLM 调用）
        agent_name = _fast_route(user_input)
        if agent_name:
            add_span_event("supervisor.keyword_route", {"agent.target": agent_name})

    if not agent_name:
        # LLM 路由（使用快速模型，max_tokens=10，仅输出 Agent 名称）
        llm = create_fast_llm(temperature=0.0, max_tokens=10)
        # 注入长期记忆画像（个性化路由参考）
        sys_prompt = SUPERVISOR_SYSTEM_PROMPT
        if profile_context:
            sys_prompt = f"{SUPERVISOR_SYSTEM_PROMPT}\n\n{profile_context}"

        @trace_llm("intent_route")
        async def _route(messages):
            return await llm.ainvoke(messages)

        response = await _route([
            SystemMessage(content=sys_prompt),
            HumanMessage(content=user_input),
        ])
        agent_name = response.content.strip().lower()

    # 工作记忆：缓存意图识别结果
    working_memory.set_intent(user_input, agent_name)

    # 验证路由结果
    valid_agents = {
        AgentNode.FAQ_AGENT.value,
        AgentNode.ORDER_AGENT.value,
        AgentNode.REFUND_AGENT.value,
        AgentNode.HUMAN_AGENT.value,
    }

    if agent_name not in valid_agents:
        agent_name = AgentNode.FAQ_AGENT.value

    # 映射 agent 名称到 intent
    intent_map = {
        AgentNode.FAQ_AGENT.value: Intent.FAQ.value,
        AgentNode.ORDER_AGENT.value: Intent.ORDER.value,
        AgentNode.REFUND_AGENT.value: Intent.REFUND.value,
        AgentNode.HUMAN_AGENT.value: Intent.HUMAN.value,
    }

    return {
        "user_input": state["user_input"],
        "intent": intent_map.get(agent_name, Intent.UNKNOWN.value),
        "messages": state.get("messages", []),
        "result": agent_name,
        "response": "",
        "profile_context": profile_context,
    }