"""RAG 文档加载器 - 支持多种格式的文档加载"""
import os
from typing import Optional
from langchain_core.documents import Document


class DocumentLoader:
    """文档加载器，支持从文件目录加载知识文档"""

    def __init__(self, knowledge_dir: str = "./data/faq_knowledge"):
        self.knowledge_dir = knowledge_dir

    async def load_documents(self) -> list[Document]:
        """加载知识库目录下的所有文档"""
        documents: list[Document] = []

        # 确保目录和默认文档存在
        if not os.path.exists(self.knowledge_dir):
            os.makedirs(self.knowledge_dir, exist_ok=True)
            self._create_default_documents()

        # 加载目录下的所有 .txt 文件
        try:
            for root, dirs, files in os.walk(self.knowledge_dir):
                for file in files:
                    if file.endswith(".txt"):
                        file_path = os.path.join(root, file)
                        with open(file_path, "r", encoding="utf-8") as f:
                            content = f.read()
                        if content.strip():
                            documents.append(
                                Document(
                                    page_content=content,
                                    metadata={"source": file, "file_path": file_path},
                                )
                            )
        except Exception:
            pass

        # 如果没有找到文档，使用默认文档
        if not documents:
            documents = self._load_default_documents()

        return documents

    def _create_default_documents(self) -> None:
        """创建默认的电商FAQ知识文档"""
        faq_content = """# 电商客服FAQ知识库

## 退换货政策
1. 自签收之日起7天内，商品未使用且包装完好，可申请无理由退换货。
2. 数码产品（手机、电脑等）需在签收后48小时内确认外观完好，逾期不再受理外观问题退换。
3. 退换货需提供购买凭证（订单号或发票）。
4. 退货运费：质量问题由商家承担，非质量问题由买家承担。
5. 退款将在收到退货后3-5个工作日内原路返回。

## 配送政策
1. 全国包邮（港澳台及偏远地区除外）。
2. 下单后24小时内发货，节假日顺延。
3. 默认使用顺丰速运，配送时效1-3天。
4. 订单满99元免运费，不满99元收取10元运费。
5. 可通过订单详情页查看物流追踪信息。

## 支付方式
1. 支持微信支付、支付宝、银联卡支付。
2. 支持分期付款：3期、6期、12期（部分商品）。
3. 支付成功后订单状态自动更新为"已支付"。
4. 如遇支付失败，请检查银行卡余额或更换支付方式重试。

## 售后服务
1. 所有商品享受国家三包政策。
2. 手机、电脑等数码产品享受1年质保。
3. 质保期内非人为损坏免费维修。
4. 售后热线: 400-888-8888（工作日9:00-18:00）。
5. 在线客服工作时间: 每天8:00-22:00。

## 会员权益
1. 注册即享会员价商品。
2. 消费满1000元升级为银卡会员，享9.5折。
3. 消费满5000元升级为金卡会员，享9折。
4. 消费满10000元升级为钻石会员，享8.5折。
5. 会员生日当月享双倍积分。

## 常见问题
Q: 如何修改订单地址？
A: 订单未发货前可在订单详情页修改收货地址；已发货请联系客服协助处理。

Q: 如何取消订单？
A: 订单未发货前可直接取消；已发货需拒收后申请退款。

Q: 发票如何开具？
A: 下单时可选择开具电子发票或纸质发票，电子发票将在确认收货后发送至邮箱。

Q: 商品降价了可以补差价吗？
A: 签收7天内如发现商品降价，可联系客服申请补差价。

Q: 团购订单如何退款？
A: 团购订单退款需联系客服，提供团购订单号进行处理。
"""
        os.makedirs(self.knowledge_dir, exist_ok=True)
        file_path = os.path.join(self.knowledge_dir, "faq_knowledge.txt")
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(faq_content)

    def _load_default_documents(self) -> list[Document]:
        """加载默认文档"""
        faq_content = """# 电商客服FAQ知识库

## 退换货政策
1. 自签收之日起7天内，商品未使用且包装完好，可申请无理由退换货。
2. 数码产品（手机、电脑等）需在签收后48小时内确认外观完好，逾期不再受理外观问题退换。
3. 退换货需提供购买凭证（订单号或发票）。
4. 退货运费：质量问题由商家承担，非质量问题由买家承担。
5. 退款将在收到退货后3-5个工作日内原路返回。

## 配送政策
1. 全国包邮（港澳台及偏远地区除外）。
2. 下单后24小时内发货，节假日顺延。
3. 默认使用顺丰速运，配送时效1-3天。
4. 订单满99元免运费，不满99元收取10元运费。
5. 可通过订单详情页查看物流追踪信息。

## 支付方式
1. 支持微信支付、支付宝、银联卡支付。
2. 支持分期付款：3期、6期、12期（部分商品）。
3. 支付成功后订单状态自动更新为"已支付"。
4. 如遇支付失败，请检查银行卡余额或更换支付方式重试。

## 售后服务
1. 所有商品享受国家三包政策。
2. 手机、电脑等数码产品享受1年质保。
3. 质保期内非人为损坏免费维修。
4. 售后热线: 400-888-8888（工作日9:00-18:00）。
5. 在线客服工作时间: 每天8:00-22:00。

## 会员权益
1. 注册即享会员价商品。
2. 消费满1000元升级为银卡会员，享9.5折。
3. 消费满5000元升级为金卡会员，享9折。
4. 消费满10000元升级为钻石会员，享8.5折。
5. 会员生日当月享双倍积分。

## 常见问题
Q: 如何修改订单地址？
A: 订单未发货前可在订单详情页修改收货地址；已发货请联系客服协助处理。

Q: 如何取消订单？
A: 订单未发货前可直接取消；已发货需拒收后申请退款。

Q: 发票如何开具？
A: 下单时可选择开具电子发票或纸质发票，电子发票将在确认收货后发送至邮箱。

Q: 商品降价了可以补差价吗？
A: 签收7天内如发现商品降价，可联系客服申请补差价。

Q: 团购订单如何退款？
A: 团购订单退款需联系客服，提供团购订单号进行处理。
"""
        return [Document(page_content=faq_content, metadata={"source": "faq_knowledge.txt"})]