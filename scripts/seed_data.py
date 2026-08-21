"""
种子数据填充脚本 - 为 MySQL 数据库添加模拟订单测试数据
使用方法: python seed_data.py
前提: MySQL 服务已启动，且已执行 migrations/001_init.sql 建表
"""
import asyncio
import sys
import os
from datetime import datetime, timedelta, date
from decimal import Decimal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.database.connection import init_db, close_db, get_db
from app.database.models import (
    ProductModel, OrderModel, RefundModel, TrackingLogModel,
    TrackingHistoryModel, ChatSessionModel,
)


# ==========================================
# 模拟商品数据（服饰类）
# ==========================================
MOCK_PRODUCTS = [
    {"product_id": "PRD-021", "product_name": "美式复古水洗牛仔夹克", "category": "外套", "price": 499.00,
     "description": "重水洗工艺复古做旧，宽松落肩版型，春秋必备潮流单品", "size": "S/M/L/XL/2XL", "color": "牛仔蓝/黑色", "stock": 200},
    {"product_id": "PRD-022", "product_name": "莫代尔垂感打底衫", "category": "上衣", "price": 89.00,
     "description": "莫代尔混纺面料，柔软顺滑，修身显瘦，基础百搭", "size": "S/M/L/XL", "color": "白色/黑色/燕麦色", "stock": 500},
    {"product_id": "PRD-023", "product_name": "灯芯绒A字半身裙", "category": "裙装", "price": 259.00,
     "description": "复古灯芯绒面料，高腰A字版型，秋冬温暖质感", "size": "S/M/L/XL", "color": "咖啡色/黑色", "stock": 180},
    {"product_id": "PRD-024", "product_name": "户外防风冲锋衣", "category": "外套", "price": 599.00,
     "description": "三层复合面料防风防水，可拆卸内胆，一衣三穿", "size": "M/L/XL/2XL/3XL", "color": "藏青色/军绿色/黑色", "stock": 250},
    {"product_id": "PRD-025", "product_name": "真丝印花衬衫女", "category": "上衣", "price": 399.00,
     "description": "16姆米桑蚕丝，数码印花，V领飘带设计，优雅通勤", "size": "S/M/L/XL", "color": "水墨印花/碎花", "stock": 160},
    {"product_id": "PRD-026", "product_name": "羊皮尖头猫跟鞋", "category": "鞋靴", "price": 499.00,
     "description": "头层羊皮，尖头细跟5cm，优雅OL通勤鞋", "size": "35/36/37/38/39", "color": "黑色/裸色/酒红色", "stock": 200},
    {"product_id": "PRD-027", "product_name": "雪纺波点连衣裙", "category": "裙装", "price": 269.00,
     "description": "轻盈雪纺面料，经典波点印花，收腰显瘦，法式浪漫", "size": "S/M/L/XL", "color": "黑白波点/蓝白波点", "stock": 220},
    {"product_id": "PRD-028", "product_name": "冰氧吧凉感运动裤", "category": "裤装", "price": 189.00,
     "description": "冰氧吧科技面料，一触即凉，宽松束脚，运动休闲", "size": "M/L/XL/2XL/3XL", "color": "黑色/深灰色", "stock": 350},
    {"product_id": "PRD-029", "product_name": "马海毛混纺毛衣", "category": "上衣", "price": 369.00,
     "description": "含马海毛柔软蓬松，微宽松版型，慵懒法式风", "size": "S/M/L/XL", "color": "杏色/雾霾蓝/焦糖色", "stock": 180},
    {"product_id": "PRD-030", "product_name": "复古玛丽珍皮鞋", "category": "鞋靴", "price": 369.00,
     "description": "牛皮鞋面，搭扣绑带设计，复古学院风，百搭单品", "size": "35/36/37/38/39/40", "color": "黑色/酒红色", "stock": 240},
    {"product_id": "PRD-031", "product_name": "双面呢羊毛贝雷帽", "category": "配饰", "price": 129.00,
     "description": "100%羊毛双面呢，法式贝雷帽型，秋冬点睛配饰", "size": "均码（可调节）", "color": "驼色/黑色/红色", "stock": 400},
    {"product_id": "PRD-032", "product_name": "直筒九分烟管裤", "category": "裤装", "price": 279.00,
     "description": "高腰直筒剪裁，烟管裤型修饰腿型，通勤必备", "size": "S/M/L/XL", "color": "黑色/灰色/卡其色", "stock": 280},
    {"product_id": "PRD-033", "product_name": "刺绣亚麻开衫", "category": "外套", "price": 359.00,
     "description": "天然亚麻面料，手工刺绣点缀，宽松透气，度假风", "size": "S/M/L/XL", "color": "白色/浅蓝色", "stock": 150},
    {"product_id": "PRD-034", "product_name": "缎面吊带连衣裙", "category": "裙装", "price": 329.00,
     "description": "醋酸缎面光泽感，细吊带修身，优雅晚宴裙", "size": "S/M/L/XL", "color": "黑色/香槟色/墨绿色", "stock": 190},
    {"product_id": "PRD-035", "product_name": "真皮双肩背包", "category": "配饰", "price": 699.00,
     "description": "头层牛皮，大容量通勤双肩包，简约百搭", "size": "均码", "color": "黑色/棕色", "stock": 120},
    {"product_id": "PRD-036", "product_name": "冰丝防晒袖套", "category": "配饰", "price": 39.00,
     "description": "UPF50+冰丝面料，清凉防晒，弹性贴合不勒手", "size": "均码", "color": "白色/黑色/浅灰色", "stock": 800},
    {"product_id": "PRD-037", "product_name": "弹力修身牛仔裤男", "category": "裤装", "price": 299.00,
     "description": "弹力棉质牛仔，修身不紧绷，经典五袋款", "size": "29/30/31/32/33/34/36", "color": "深蓝色/中蓝色", "stock": 300},
    {"product_id": "PRD-038", "product_name": "运动风衣夹克", "category": "外套", "price": 349.00,
     "description": "轻薄防风面料，连帽设计，运动出行两不误", "size": "M/L/XL/2XL", "color": "黑色/白色/宝蓝色", "stock": 220},
    {"product_id": "PRD-039", "product_name": "桑蚕丝方巾礼盒", "category": "配饰", "price": 159.00,
     "description": "100%桑蚕丝，国风印花，精美礼盒装，送礼首选", "size": "88×88cm", "color": "国风印花多色", "stock": 300},
    {"product_id": "PRD-040", "product_name": "厚底切尔西短靴", "category": "鞋靴", "price": 599.00,
     "description": "牛皮鞋面，松紧带侧边，4cm厚底增高，春秋必备", "size": "35/36/37/38/39/40", "color": "黑色/棕色", "stock": 180},
]

# ==========================================
# 模拟订单数据（服饰类）
# ==========================================
MOCK_ORDERS = [
    # ---- USR-001 张三 (8条) ----
    {"order_id": "ORD-006", "user_id": "USR-001", "product_id": "PRD-021", "amount": 499.00, "status": "delivered", "payment_status": "paid", "payment_method": "支付宝", "tracking_number": "SF20240816001", "carrier": "顺丰速运", "address": "北京市朝阳区xxx路100号"},
    {"order_id": "ORD-007", "user_id": "USR-001", "product_id": "PRD-022", "amount": 89.00, "status": "shipped", "payment_status": "paid", "payment_method": "微信支付", "tracking_number": "JD20240816002", "carrier": "京东物流", "address": "北京市朝阳区xxx路100号"},
    {"order_id": "ORD-008", "user_id": "USR-001", "product_id": "PRD-024", "amount": 599.00, "status": "paid", "payment_status": "paid", "payment_method": "微信支付", "tracking_number": None, "carrier": None, "address": "北京市朝阳区xxx路100号"},
    {"order_id": "ORD-009", "user_id": "USR-001", "product_id": "PRD-029", "amount": 369.00, "status": "pending", "payment_status": "unpaid", "payment_method": None, "tracking_number": None, "carrier": None, "address": "北京市朝阳区xxx路100号"},
    {"order_id": "ORD-010", "user_id": "USR-001", "product_id": "PRD-026", "amount": 499.00, "status": "delivered", "payment_status": "paid", "payment_method": "支付宝", "tracking_number": "YT20240810001", "carrier": "圆通速递", "address": "北京市朝阳区xxx路100号"},
    {"order_id": "ORD-011", "user_id": "USR-001", "product_id": "PRD-032", "amount": 279.00, "status": "shipped", "payment_status": "paid", "payment_method": "微信支付", "tracking_number": "SF20240815001", "carrier": "顺丰速运", "address": "北京市朝阳区xxx路100号"},
    {"order_id": "ORD-012", "user_id": "USR-001", "product_id": "PRD-031", "amount": 129.00, "status": "cancelled", "payment_status": "refunded", "payment_method": "支付宝", "tracking_number": None, "carrier": None, "address": "北京市朝阳区xxx路100号"},
    {"order_id": "ORD-013", "user_id": "USR-001", "product_id": "PRD-035", "amount": 699.00, "status": "paid", "payment_status": "paid", "payment_method": "微信支付", "tracking_number": None, "carrier": None, "address": "北京市朝阳区xxx路100号"},

    # ---- USR-002 李四 (7条) ----
    {"order_id": "ORD-014", "user_id": "USR-002", "product_id": "PRD-025", "amount": 399.00, "status": "delivered", "payment_status": "paid", "payment_method": "支付宝", "tracking_number": "SF20240812001", "carrier": "顺丰速运", "address": "上海市浦东新区xxx路200号"},
    {"order_id": "ORD-015", "user_id": "USR-002", "product_id": "PRD-028", "amount": 189.00, "status": "shipped", "payment_status": "paid", "payment_method": "微信支付", "tracking_number": "ZT20240816001", "carrier": "中通快递", "address": "上海市浦东新区xxx路200号"},
    {"order_id": "ORD-016", "user_id": "USR-002", "product_id": "PRD-027", "amount": 269.00, "status": "delivered", "payment_status": "paid", "payment_method": "支付宝", "tracking_number": "SF20240805001", "carrier": "顺丰速运", "address": "上海市浦东新区xxx路200号"},
    {"order_id": "ORD-017", "user_id": "USR-002", "product_id": "PRD-033", "amount": 359.00, "status": "pending", "payment_status": "unpaid", "payment_method": None, "tracking_number": None, "carrier": None, "address": "上海市浦东新区xxx路200号"},
    {"order_id": "ORD-018", "user_id": "USR-002", "product_id": "PRD-030", "amount": 369.00, "status": "delivered", "payment_status": "paid", "payment_method": "微信支付", "tracking_number": "YD20240801001", "carrier": "韵达快递", "address": "上海市浦东新区xxx路200号"},
    {"order_id": "ORD-019", "user_id": "USR-002", "product_id": "PRD-036", "amount": 39.00, "status": "shipped", "payment_status": "paid", "payment_method": "支付宝", "tracking_number": "ST20240816001", "carrier": "申通快递", "address": "上海市浦东新区xxx路200号"},
    {"order_id": "ORD-020", "user_id": "USR-002", "product_id": "PRD-038", "amount": 349.00, "status": "paid", "payment_status": "paid", "payment_method": "微信支付", "tracking_number": None, "carrier": None, "address": "上海市浦东新区xxx路200号"},

    # ---- USR-003 王五 (6条) ----
    {"order_id": "ORD-021", "user_id": "USR-003", "product_id": "PRD-034", "amount": 329.00, "status": "delivered", "payment_status": "paid", "payment_method": "支付宝", "tracking_number": "SF20240808001", "carrier": "顺丰速运", "address": "广州市天河区xxx路300号"},
    {"order_id": "ORD-022", "user_id": "USR-003", "product_id": "PRD-037", "amount": 299.00, "status": "shipped", "payment_status": "paid", "payment_method": "微信支付", "tracking_number": "JD20240815001", "carrier": "京东物流", "address": "广州市天河区xxx路300号"},
    {"order_id": "ORD-023", "user_id": "USR-003", "product_id": "PRD-040", "amount": 599.00, "status": "paid", "payment_status": "paid", "payment_method": "支付宝", "tracking_number": None, "carrier": None, "address": "广州市天河区xxx路300号"},
    {"order_id": "ORD-024", "user_id": "USR-003", "product_id": "PRD-023", "amount": 259.00, "status": "delivered", "payment_status": "paid", "payment_method": "微信支付", "tracking_number": "SF20240803001", "carrier": "顺丰速运", "address": "广州市天河区xxx路300号"},
    {"order_id": "ORD-025", "user_id": "USR-003", "product_id": "PRD-039", "amount": 159.00, "status": "pending", "payment_status": "unpaid", "payment_method": None, "tracking_number": None, "carrier": None, "address": "广州市天河区xxx路300号"},
    {"order_id": "ORD-026", "user_id": "USR-003", "product_id": "PRD-037", "amount": 299.00, "status": "cancelled", "payment_status": "refunded", "payment_method": "支付宝", "tracking_number": None, "carrier": None, "address": "广州市天河区xxx路300号"},
]

# ==========================================
# 模拟退款数据
# ==========================================
MOCK_REFUNDS = [
    {"refund_id": "REF-002", "order_id": "ORD-012", "user_id": "USR-001", "amount": 129.00, "reason": "款式不喜欢，申请退货", "status": "completed"},
    {"refund_id": "REF-003", "order_id": "ORD-026", "user_id": "USR-003", "amount": 299.00, "reason": "尺码偏大，换货改为退款", "status": "completed"},
    {"refund_id": "REF-004", "order_id": "ORD-009", "user_id": "USR-001", "amount": 369.00, "reason": "颜色与图片不符", "status": "pending"},
    {"refund_id": "REF-005", "order_id": "ORD-017", "user_id": "USR-002", "amount": 359.00, "reason": "面料与预期不符", "status": "processing"},
    {"refund_id": "REF-006", "order_id": "ORD-003", "user_id": "USR-002", "amount": 259.00, "reason": "暂时不需要了", "status": "approved"},
]

# ==========================================
# 模拟物流数据
# ==========================================
MOCK_TRACKING = [
    {"order_id": "ORD-006", "tracking_number": "SF20240816001", "carrier": "顺丰速运", "status": "已签收", "location": "北京市朝阳区xxx路100号", "estimated_delivery": date(2026, 8, 12)},
    {"order_id": "ORD-007", "tracking_number": "JD20240816002", "carrier": "京东物流", "status": "运输中", "location": "北京分拣中心", "estimated_delivery": date(2026, 8, 18)},
    {"order_id": "ORD-010", "tracking_number": "YT20240810001", "carrier": "圆通速递", "status": "已签收", "location": "北京市朝阳区xxx路100号", "estimated_delivery": date(2026, 8, 8)},
    {"order_id": "ORD-011", "tracking_number": "SF20240815001", "carrier": "顺丰速运", "status": "运输中", "location": "广州中转中心", "estimated_delivery": date(2026, 8, 17)},
    {"order_id": "ORD-014", "tracking_number": "SF20240812001", "carrier": "顺丰速运", "status": "已签收", "location": "上海市浦东新区xxx路200号", "estimated_delivery": date(2026, 8, 13)},
    {"order_id": "ORD-015", "tracking_number": "ZT20240816001", "carrier": "中通快递", "status": "运输中", "location": "上海分拣中心", "estimated_delivery": date(2026, 8, 19)},
    {"order_id": "ORD-016", "tracking_number": "SF20240805001", "carrier": "顺丰速运", "status": "已签收", "location": "上海市浦东新区xxx路200号", "estimated_delivery": date(2026, 8, 7)},
    {"order_id": "ORD-018", "tracking_number": "YD20240801001", "carrier": "韵达快递", "status": "已签收", "location": "上海市浦东新区xxx路200号", "estimated_delivery": date(2026, 8, 3)},
    {"order_id": "ORD-019", "tracking_number": "ST20240816001", "carrier": "申通快递", "status": "运输中", "location": "杭州中转中心", "estimated_delivery": date(2026, 8, 18)},
    {"order_id": "ORD-021", "tracking_number": "SF20240808001", "carrier": "顺丰速运", "status": "已签收", "location": "广州市天河区xxx路300号", "estimated_delivery": date(2026, 8, 10)},
    {"order_id": "ORD-022", "tracking_number": "JD20240815001", "carrier": "京东物流", "status": "运输中", "location": "广州分拣中心", "estimated_delivery": date(2026, 8, 17)},
    {"order_id": "ORD-024", "tracking_number": "SF20240803001", "carrier": "顺丰速运", "status": "已签收", "location": "广州市天河区xxx路300号", "estimated_delivery": date(2026, 8, 5)},
]

# 物流历史节点
MOCK_TRACKING_HISTORY = [
    # ORD-006 (已签收)
    {"tracking_number": "SF20240816001", "status": "已签收，签收人: 本人", "location": "北京", "event_time": datetime(2026, 8, 12, 14, 30)},
    {"tracking_number": "SF20240816001", "status": "派送中，快递员: 张师傅 138xxxx", "location": "北京", "event_time": datetime(2026, 8, 12, 8, 0)},
    {"tracking_number": "SF20240816001", "status": "到达北京分拣中心", "location": "北京", "event_time": datetime(2026, 8, 12, 3, 0)},
    {"tracking_number": "SF20240816001", "status": "离开深圳集散中心", "location": "深圳", "event_time": datetime(2026, 8, 11, 18, 0)},
    {"tracking_number": "SF20240816001", "status": "已揽件", "location": "深圳", "event_time": datetime(2026, 8, 11, 10, 0)},
    # ORD-007 (运输中)
    {"tracking_number": "JD20240816002", "status": "到达北京分拣中心", "location": "北京", "event_time": datetime(2026, 8, 16, 6, 0)},
    {"tracking_number": "JD20240816002", "status": "离开上海集散中心", "location": "上海", "event_time": datetime(2026, 8, 15, 22, 0)},
    {"tracking_number": "JD20240816002", "status": "已揽件", "location": "上海", "event_time": datetime(2026, 8, 15, 14, 0)},
    # ORD-014 (已签收)
    {"tracking_number": "SF20240812001", "status": "已签收，签收人: 前台代收", "location": "上海", "event_time": datetime(2026, 8, 13, 16, 0)},
    {"tracking_number": "SF20240812001", "status": "派送中", "location": "上海", "event_time": datetime(2026, 8, 13, 9, 0)},
    {"tracking_number": "SF20240812001", "status": "到达上海分拣中心", "location": "上海", "event_time": datetime(2026, 8, 13, 5, 0)},
    {"tracking_number": "SF20240812001", "status": "已揽件", "location": "杭州", "event_time": datetime(2026, 8, 12, 11, 0)},
    # ORD-021 (已签收)
    {"tracking_number": "SF20240808001", "status": "已签收", "location": "广州", "event_time": datetime(2026, 8, 10, 18, 0)},
    {"tracking_number": "SF20240808001", "status": "派送中", "location": "广州", "event_time": datetime(2026, 8, 10, 10, 0)},
    {"tracking_number": "SF20240808001", "status": "到达广州分拣中心", "location": "广州", "event_time": datetime(2026, 8, 10, 4, 0)},
    {"tracking_number": "SF20240808001", "status": "已揽件", "location": "北京", "event_time": datetime(2026, 8, 8, 15, 0)},
    # ORD-022 (运输中)
    {"tracking_number": "JD20240815001", "status": "到达广州分拣中心", "location": "广州", "event_time": datetime(2026, 8, 16, 7, 0)},
    {"tracking_number": "JD20240815001", "status": "离开武汉集散中心", "location": "武汉", "event_time": datetime(2026, 8, 15, 23, 0)},
    {"tracking_number": "JD20240815001", "status": "已揽件", "location": "武汉", "event_time": datetime(2026, 8, 15, 16, 0)},
]

# ==========================================
# 模拟会话数据
# ==========================================
MOCK_SESSIONS = [
    {"session_id": "SESS-AA001", "user_id": "USR-001", "role": "user", "content": "我的订单ORD-001到哪里了？", "intent": "order"},
    {"session_id": "SESS-AA001", "user_id": "USR-001", "role": "assistant", "content": "您的订单ORD-001（纯棉简约圆领T恤）正在运输中，当前位于上海分拣中心，预计8月18日送达。", "intent": "order", "agent": "order"},
    {"session_id": "SESS-AA002", "user_id": "USR-002", "role": "user", "content": "我想退货男士商务休闲衬衫", "intent": "refund"},
    {"session_id": "SESS-AA002", "user_id": "USR-002", "role": "assistant", "content": "好的，您的订单ORD-003（男士商务休闲衬衫）目前状态为待支付，需要先完成支付后才能申请退款。或者您可以选择直接取消订单。", "intent": "refund", "agent": "refund"},
    {"session_id": "SESS-AA003", "user_id": "USR-003", "role": "user", "content": "退换货政策是什么？", "intent": "faq"},
    {"session_id": "SESS-AA003", "user_id": "USR-003", "role": "assistant", "content": "自签收之日起7天内，服装未穿着、未洗涤且吊牌完好，可申请无理由退换货。贴身衣物（内衣、袜子等）拆封后不支持退换。退货运费：质量问题由商家承担，非质量问题由买家承担。", "intent": "faq", "agent": "faq"},
    {"session_id": "SESS-AA004", "user_id": "USR-001", "role": "user", "content": "帮我查一下我的所有订单", "intent": "order"},
    {"session_id": "SESS-AA004", "user_id": "USR-001", "role": "assistant", "content": "您共有8笔订单：已发货2笔、已签收2笔、待支付1笔、已取消1笔、待发货2笔。需要我帮您查看具体哪一笔订单的详情吗？", "intent": "order", "agent": "order"},
]


async def seed_data():
    """填充种子数据到 MySQL"""
    print("=" * 60)
    print("开始填充模拟订单测试数据到 MySQL...")
    print("=" * 60)

    await init_db()
    session = await get_db()

    try:
        # ---- 插入商品 ----
        print(f"\n🏷️ 插入 {len(MOCK_PRODUCTS)} 款服饰商品...")
        inserted_products = 0
        for data in MOCK_PRODUCTS:
            from sqlalchemy import select
            existing = await session.execute(
                select(ProductModel).where(ProductModel.product_id == data["product_id"])
            )
            if existing.scalar_one_or_none():
                print(f"  ⏭ 跳过已存在: {data['product_id']} - {data['product_name']}")
                continue
            product = ProductModel(**data)
            session.add(product)
            inserted_products += 1
            print(f"  ✅ {data['product_id']} | {data['category']} | {data['product_name']} | ¥{data['price']}")
        await session.flush()
        print(f"  共插入 {inserted_products} 款新商品")

        # ---- 插入订单 ----
        print(f"\n📦 插入 {len(MOCK_ORDERS)} 条订单...")
        inserted_orders = 0
        for data in MOCK_ORDERS:
            from sqlalchemy import select
            existing = await session.execute(
                select(OrderModel).where(OrderModel.order_id == data["order_id"])
            )
            if existing.scalar_one_or_none():
                print(f"  ⏭ 跳过已存在: {data['order_id']} - {data['product_id']}")
                continue
            order = OrderModel(**data)
            session.add(order)
            inserted_orders += 1
            print(f"  ✅ {data['order_id']} | {data['user_id']} | {data['product_id']} | ¥{data['amount']} | {data['status']}")
        await session.flush()
        print(f"  共插入 {inserted_orders} 条新订单")

        # ---- 插入退款 ----
        print(f"\n↩️ 插入 {len(MOCK_REFUNDS)} 条退款...")
        inserted_refunds = 0
        for data in MOCK_REFUNDS:
            from sqlalchemy import select
            existing = await session.execute(
                select(RefundModel).where(RefundModel.refund_id == data["refund_id"])
            )
            if existing.scalar_one_or_none():
                print(f"  ⏭ 跳过已存在: {data['refund_id']}")
                continue
            refund = RefundModel(**data)
            session.add(refund)
            inserted_refunds += 1
            print(f"  ✅ {data['refund_id']} | {data['order_id']} | ¥{data['amount']} | {data['status']}")
        await session.flush()
        print(f"  共插入 {inserted_refunds} 条新退款")

        # ---- 插入物流 ----
        print(f"\n🚚 插入 {len(MOCK_TRACKING)} 条物流记录...")
        inserted_tracking = 0
        for data in MOCK_TRACKING:
            from sqlalchemy import select
            existing = await session.execute(
                select(TrackingLogModel).where(TrackingLogModel.order_id == data["order_id"])
            )
            if existing.scalar_one_or_none():
                print(f"  ⏭ 跳过已存在: {data['order_id']}")
                continue
            tracking = TrackingLogModel(**data)
            session.add(tracking)
            inserted_tracking += 1
            print(f"  ✅ {data['order_id']} | {data['tracking_number']} | {data['carrier']} | {data['status']}")
        await session.flush()
        print(f"  共插入 {inserted_tracking} 条新物流记录")

        # ---- 插入物流历史 ----
        print(f"\n📋 插入 {len(MOCK_TRACKING_HISTORY)} 条物流历史节点...")
        inserted_history = 0
        for data in MOCK_TRACKING_HISTORY:
            from sqlalchemy import select, and_
            existing = await session.execute(
                select(TrackingHistoryModel).where(
                    and_(
                        TrackingHistoryModel.tracking_number == data["tracking_number"],
                        TrackingHistoryModel.event_time == data["event_time"],
                    )
                )
            )
            if existing.scalar_one_or_none():
                continue
            history = TrackingHistoryModel(**data)
            session.add(history)
            inserted_history += 1
        await session.flush()
        print(f"  共插入 {inserted_history} 条新物流历史节点")

        # ---- 插入会话记录 ----
        print(f"\n💬 插入 {len(MOCK_SESSIONS)} 条会话记录...")
        inserted_sessions = 0
        for data in MOCK_SESSIONS:
            session_obj = ChatSessionModel(**data)
            session.add(session_obj)
            inserted_sessions += 1
        await session.flush()
        print(f"  共插入 {inserted_sessions} 条新会话记录")

        await session.commit()
        print("\n" + "=" * 60)
        print("✅ 种子数据填充完成！")
        print(f"   商品: {inserted_products} | 订单: {inserted_orders} | 退款: {inserted_refunds}")
        print(f"   物流: {inserted_tracking} | 物流历史: {inserted_history} | 会话: {inserted_sessions}")
        print("=" * 60)

    except Exception as e:
        await session.rollback()
        print(f"\n❌ 数据填充失败: {e}")
        raise
    finally:
        await session.close()
        await close_db()


async def show_summary():
    """显示当前数据概览"""
    await init_db()
    session = await get_db()
    try:
        from sqlalchemy import select, func
        from app.database.models import UserModel

        user_count = (await session.execute(select(func.count()).select_from(UserModel))).scalar()
        product_count = (await session.execute(select(func.count()).select_from(ProductModel))).scalar()
        order_count = (await session.execute(select(func.count()).select_from(OrderModel))).scalar()
        refund_count = (await session.execute(select(func.count()).select_from(RefundModel))).scalar()
        tracking_count = (await session.execute(select(func.count()).select_from(TrackingLogModel))).scalar()
        session_count = (await session.execute(select(func.count()).select_from(ChatSessionModel))).scalar()

        print("\n📊 当前数据库概况:")
        print(f"   用户: {user_count} | 商品: {product_count} | 订单: {order_count}")
        print(f"   退款: {refund_count} | 物流: {tracking_count} | 会话: {session_count}")

        # 按分类统计商品
        cat_result = await session.execute(
            select(ProductModel.category, func.count())
            .group_by(ProductModel.category)
        )
        print("\n   商品分类统计:")
        for row in cat_result:
            print(f"     {row[0]}: {row[1]}款")

        # 按用户统计订单
        result = await session.execute(
            select(OrderModel.user_id, func.count(), func.sum(OrderModel.amount))
            .group_by(OrderModel.user_id)
        )
        print("\n   各用户订单统计:")
        for row in result:
            print(f"     {row[0]}: {row[1]}笔, 总额 ¥{float(row[2]):,.2f}")

    finally:
        await session.close()
        await close_db()


if __name__ == "__main__":
    asyncio.run(seed_data())
    asyncio.run(show_summary())