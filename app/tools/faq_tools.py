"""Tool Calling 层 - FAQ 知识检索工具"""
import logging
from langchain_core.tools import tool
from app.rag.pipeline import RAGPipeline

logger = logging.getLogger(__name__)

# 内置知识库（RAG 不可用时的降级方案）
_BUILTIN_KNOWLEDGE = {
    "退换货": "退换货政策：自签收之日起7天内，商品未使用且包装完好，可申请无理由退换货。数码产品需在签收后48小时内确认外观。退货运费：质量问题由商家承担，非质量问题由买家承担。退款将在收到退货后3-5个工作日内原路返回。",
    "配送": "配送政策：全国包邮（港澳台及偏远地区除外）。下单后24小时内发货，默认使用顺丰速运，配送时效1-3天。订单满99元免运费。",
    "包邮": "全国包邮（港澳台及偏远地区除外）。下单后24小时内发货，默认使用顺丰速运，配送时效1-3天。订单满99元免运费。",
    "支付": "支付方式：支持微信支付、支付宝、银联卡支付。支持分期付款：3期、6期、12期。支付成功后订单状态自动更新为已支付。",
    "售后": "售后服务：所有商品享受国家三包政策。手机、电脑等数码产品享受1年质保。售后热线: 400-888-8888（工作日9:00-18:00）。在线客服工作时间: 每天8:00-22:00。",
    "会员": "会员权益：注册即享会员价。消费满1000元升级银卡(9.5折)，满5000元升级金卡(9折)，满10000元升级钻石会员(8.5折)。会员生日当月享双倍积分。",
    "订单": "订单相关：订单未发货前可修改地址或取消；已发货需拒收后申请退款。下单时可选择电子发票或纸质发票。",
    "退款": "退款政策：签收7天内如发现商品降价，可联系客服申请补差价。团购订单退款需联系客服处理。",
    "发票": "发票开具：下单时可选择开具电子发票或纸质发票，电子发票将在确认收货后发送至邮箱。",
    "修改订单": "订单未发货前可在订单详情页修改收货地址；已发货请联系客服协助处理。",
    "取消订单": "订单未发货前可修改地址或取消；已发货需拒收后申请退款。下单时可选择电子发票或纸质发票。",
}

# 全局 RAG pipeline 实例（延迟初始化）
_rag_pipeline: RAGPipeline | None = None
_rag_init_failed: bool = False


async def get_rag_pipeline() -> RAGPipeline | None:
    """获取 RAG pipeline 单例，失败时返回 None"""
    global _rag_pipeline, _rag_init_failed
    if _rag_pipeline is None and not _rag_init_failed:
        try:
            _rag_pipeline = RAGPipeline()
            await _rag_pipeline.initialize()
            logger.info("RAG Pipeline 初始化成功")
        except Exception as e:
            logger.warning(f"RAG Pipeline 初始化失败: {e}")
            _rag_init_failed = True
            _rag_pipeline = None
    return _rag_pipeline


def _search_builtin_knowledge(query: str) -> str:
    """在内置知识库中搜索，返回纯文本内容（无检索元信息前缀）"""
    results = []
    for keyword, content in _BUILTIN_KNOWLEDGE.items():
        if keyword in query:
            results.append(content)
    if not results:
        return ""  # 空结果让 LLM 自行回答，不再暴露检索前缀

    # 直接返回内容，用换行分隔，不添加 "知识库检索结果:" / "--- 结果 1 ---" 等前缀
    return "\n\n".join(results)


@tool
async def tool_search_knowledge_base(query: str) -> str:
    """在电商知识库中搜索相关信息。

    用于回答产品信息、退换货政策、售后服务、配送政策等FAQ问题。

    Args:
        query: 搜索查询文本

    Returns:
        知识库中检索到的相关内容
    """
    pipeline = await get_rag_pipeline()
    if pipeline is not None:
        try:
            result = await pipeline.query(query)
            if result.get("documents"):
                docs = result["documents"]
                # 纯文本拼接，不添加 "知识库检索结果:" / "--- 来源 1 ---" 等前缀
                contents = [doc["content"] for doc in docs[:3]]
                return "\n\n".join(contents)
        except Exception as e:
            logger.warning(f"RAG 查询失败，使用内置知识库: {e}")

    # 降级到内置知识库
    return _search_builtin_knowledge(query)