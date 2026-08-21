"""LangGraph 工作流定义 - Multi-Agent 状态图

架构:
    User -> Supervisor -> FAQ/Order/Refund/Human Agent -> Response
"""
import logging
from typing import Literal
from langgraph.graph import StateGraph, END
from app.models.schemas import AgentState, AgentNode
from app.agents.supervisor_agent import supervisor_agent
from app.agents.faq_agent import faq_agent
from app.agents.order_agent import order_agent
from app.agents.refund_agent import refund_agent
from app.agents.human_agent import human_agent

logger = logging.getLogger(__name__)


def _route_after_supervisor(state: AgentState) -> Literal["faq_agent", "order_agent", "refund_agent", "human_agent"]:
    """Supervisor 路由函数 - 根据 intent 决定下一个 Agent"""
    result = state.get("result", "")
    route_map = {
        AgentNode.FAQ_AGENT.value: "faq_agent",
        AgentNode.ORDER_AGENT.value: "order_agent",
        AgentNode.REFUND_AGENT.value: "refund_agent",
        AgentNode.HUMAN_AGENT.value: "human_agent",
    }
    target = route_map.get(result, "faq_agent")
    logger.info(f"Supervisor 路由: {result} -> {target}")
    return target


def create_agent_graph() -> StateGraph:
    """创建 Multi-Agent 工作流图

    所有 Agent 必须作为 Node 添加到 workflow 中。

    Returns:
        编译后的 StateGraph
    """
    # 创建状态图
    workflow = StateGraph(AgentState)

    # 添加 Agent 节点
    workflow.add_node("supervisor", supervisor_agent)
    workflow.add_node("faq_agent", faq_agent)
    workflow.add_node("order_agent", order_agent)
    workflow.add_node("refund_agent", refund_agent)
    workflow.add_node("human_agent", human_agent)

    # 设置入口点
    workflow.set_entry_point("supervisor")

    # 添加条件边：Supervisor -> 各子 Agent
    workflow.add_conditional_edges(
        "supervisor",
        _route_after_supervisor,
        {
            "faq_agent": "faq_agent",
            "order_agent": "order_agent",
            "refund_agent": "refund_agent",
            "human_agent": "human_agent",
        },
    )

    # 各子 Agent 完成后结束
    workflow.add_edge("faq_agent", END)
    workflow.add_edge("order_agent", END)
    workflow.add_edge("refund_agent", END)
    workflow.add_edge("human_agent", END)

    # 编译
    compiled_graph = workflow.compile()
    logger.info("Agent 工作流图已创建并编译完成")

    return compiled_graph


# 全局 Agent 图实例
agent_graph = create_agent_graph()