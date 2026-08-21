-- ============================================
-- 智能电商客服系统 - MySQL 数据库迁移脚本
-- ============================================

CREATE DATABASE IF NOT EXISTS service_agent
    DEFAULT CHARACTER SET utf8mb4
    DEFAULT COLLATE utf8mb4_unicode_ci;

USE service_agent;

SET NAMES utf8mb4;

-- ============================================
-- 1. 用户表
-- ============================================
CREATE TABLE IF NOT EXISTS users (
    id          BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id     VARCHAR(32)  NOT NULL UNIQUE COMMENT '用户ID（业务唯一标识）',
    username    VARCHAR(64)  NOT NULL COMMENT '用户名',
    email       VARCHAR(128) DEFAULT NULL COMMENT '邮箱',
    phone       VARCHAR(20)  DEFAULT NULL COMMENT '手机号',
    role        ENUM('user', 'admin') NOT NULL DEFAULT 'user' COMMENT '角色',
    password    VARCHAR(256) DEFAULT NULL COMMENT '密码哈希（管理员必填）',
    is_active   TINYINT(1)   NOT NULL DEFAULT 1 COMMENT '是否激活',
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    updated_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    INDEX idx_user_id (user_id),
    INDEX idx_role (role)
) ENGINE=InnoDB COMMENT='用户/管理员表';

-- ============================================
-- 2. 商品表
-- ============================================
CREATE TABLE IF NOT EXISTS products (
    id           BIGINT AUTO_INCREMENT PRIMARY KEY,
    product_id   VARCHAR(32)  NOT NULL UNIQUE COMMENT '商品ID（业务唯一标识）',
    product_name VARCHAR(256) NOT NULL COMMENT '商品名称',
    category     VARCHAR(64)  NOT NULL COMMENT '商品分类',
    price        DECIMAL(10,2) NOT NULL COMMENT '售价',
    description  TEXT         DEFAULT NULL COMMENT '商品描述',
    size         VARCHAR(64)  DEFAULT NULL COMMENT '尺码规格',
    color        VARCHAR(128) DEFAULT NULL COMMENT '颜色',
    stock        INT          NOT NULL DEFAULT 0 COMMENT '库存数量',
    image_url    VARCHAR(512) DEFAULT NULL COMMENT '商品图片URL',
    is_active    TINYINT(1)   NOT NULL DEFAULT 1 COMMENT '是否上架',
    created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    updated_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    INDEX idx_product_id (product_id),
    INDEX idx_category (category),
    INDEX idx_is_active (is_active)
) ENGINE=InnoDB COMMENT='商品表';

-- ============================================
-- 3. 订单表
-- ============================================
CREATE TABLE IF NOT EXISTS orders (
    id              BIGINT AUTO_INCREMENT PRIMARY KEY,
    order_id        VARCHAR(32)  NOT NULL UNIQUE COMMENT '订单号',
    user_id         VARCHAR(32)  NOT NULL COMMENT '用户ID',
    product_id      VARCHAR(32)  NOT NULL COMMENT '商品ID',
    amount          DECIMAL(10,2) NOT NULL COMMENT '金额',
    status          VARCHAR(20)  NOT NULL DEFAULT 'pending' COMMENT '订单状态: pending/paid/shipped/delivered/cancelled',
    payment_status  VARCHAR(20)  NOT NULL DEFAULT 'unpaid' COMMENT '支付状态: unpaid/paid/refunded',
    payment_method  VARCHAR(32)  DEFAULT NULL COMMENT '支付方式',
    tracking_number VARCHAR(64)  DEFAULT NULL COMMENT '物流单号',
    carrier         VARCHAR(32)  DEFAULT NULL COMMENT '快递公司',
    address         VARCHAR(512) DEFAULT NULL COMMENT '收货地址',
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    updated_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    INDEX idx_order_id (order_id),
    INDEX idx_user_id (user_id),
    INDEX idx_product_id (product_id),
    INDEX idx_status (status),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES products(product_id) ON DELETE RESTRICT
) ENGINE=InnoDB COMMENT='订单表';

-- ============================================
-- 4. 退款表
-- ============================================
CREATE TABLE IF NOT EXISTS refunds (
    id          BIGINT AUTO_INCREMENT PRIMARY KEY,
    refund_id   VARCHAR(32)  NOT NULL UNIQUE COMMENT '退款单号',
    order_id    VARCHAR(32)  NOT NULL COMMENT '关联订单号',
    user_id     VARCHAR(32)  NOT NULL COMMENT '用户ID',
    amount      DECIMAL(10,2) NOT NULL COMMENT '退款金额',
    reason      VARCHAR(512) NOT NULL COMMENT '退款原因',
    status      VARCHAR(20)  NOT NULL DEFAULT 'pending' COMMENT '退款状态: pending/processing/approved/rejected/completed',
    remarks     VARCHAR(512) DEFAULT NULL COMMENT '审核备注',
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    updated_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    INDEX idx_refund_id (refund_id),
    INDEX idx_order_id (order_id),
    INDEX idx_user_id (user_id),
    INDEX idx_status (status),
    FOREIGN KEY (order_id) REFERENCES orders(order_id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB COMMENT='退款表';

-- ============================================
-- 5. 会话记录表
-- ============================================
CREATE TABLE IF NOT EXISTS chat_sessions (
    id          BIGINT AUTO_INCREMENT PRIMARY KEY,
    session_id  VARCHAR(64)  NOT NULL COMMENT '会话ID',
    user_id     VARCHAR(32)  NOT NULL COMMENT '用户ID',
    role        VARCHAR(16)  NOT NULL COMMENT '角色: user/assistant',
    content     TEXT         NOT NULL COMMENT '消息内容',
    intent      VARCHAR(32)  DEFAULT NULL COMMENT '意图分类',
    agent       VARCHAR(32)  DEFAULT NULL COMMENT '处理Agent',
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    INDEX idx_session_id (session_id),
    INDEX idx_user_id (user_id),
    INDEX idx_created_at (created_at),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB COMMENT='会话记录表';

-- ============================================
-- 6. 物流追踪表
-- ============================================
CREATE TABLE IF NOT EXISTS tracking_logs (
    id              BIGINT AUTO_INCREMENT PRIMARY KEY,
    order_id        VARCHAR(32)  NOT NULL COMMENT '订单号',
    tracking_number VARCHAR(64)  NOT NULL COMMENT '运单号',
    carrier         VARCHAR(32)  NOT NULL COMMENT '快递公司',
    status          VARCHAR(64)  NOT NULL COMMENT '物流状态',
    location        VARCHAR(256) DEFAULT NULL COMMENT '当前位置',
    estimated_delivery DATE      DEFAULT NULL COMMENT '预计送达',
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    INDEX idx_order_id (order_id),
    FOREIGN KEY (order_id) REFERENCES orders(order_id) ON DELETE CASCADE
) ENGINE=InnoDB COMMENT='物流追踪表';

-- ============================================
-- 7. 物流历史节点表
-- ============================================
CREATE TABLE IF NOT EXISTS tracking_history (
    id              BIGINT AUTO_INCREMENT PRIMARY KEY,
    tracking_number VARCHAR(64) NOT NULL COMMENT '运单号',
    status          VARCHAR(128) NOT NULL COMMENT '节点状态',
    location        VARCHAR(256) DEFAULT NULL COMMENT '节点位置',
    event_time      DATETIME     NOT NULL COMMENT '事件时间',
    INDEX idx_tracking_number (tracking_number)
) ENGINE=InnoDB COMMENT='物流历史节点表';

-- ============================================
-- 预置数据
-- ============================================

-- 用户
INSERT INTO users (user_id, username, email, phone, role, password) VALUES
('USR-001', '张三', 'zhangsan@example.com', '13800001001', 'user', NULL),
('USR-002', '李四', 'lisi@example.com', '13800001002', 'user', NULL),
('USR-003', '王五', 'wangwu@example.com', '13800001003', 'user', NULL),
('admin', '系统管理员', 'admin@example.com', NULL, 'admin', 'admin888');

-- 商品（服饰类）
INSERT INTO products (product_id, product_name, category, price, description, size, color, stock) VALUES
('PRD-001', '纯棉简约圆领T恤', '上衣', 129.00, '100%新疆长绒棉，亲肤透气，不易变形', 'S/M/L/XL/2XL/3XL', '白色/黑色/灰色', 500),
('PRD-002', '冰丝阔腿裤女夏季', '裤装', 199.00, '高腰垂感冰丝面料，凉爽透气，宽松显瘦', 'S/M/L/XL', '黑色/卡其色', 320),
('PRD-003', '法式复古碎花连衣裙', '裙装', 299.00, 'V领收腰A字版型，轻盈雪纺面料，浪漫碎花印花', 'S/M/L/XL', '蓝底碎花', 200),
('PRD-004', '轻奢羊毛混纺大衣', '外套', 899.00, '含70%澳洲美利奴羊毛，双面呢手工缝制，经典翻领', 'S/M/L/XL', '驼色/黑色', 150),
('PRD-005', '经典款帆布鞋', '鞋靴', 169.00, '硫化橡胶底防滑耐磨，加厚鞋垫舒适不累脚', '35-44', '白色/黑色', 600),
('PRD-006', '真丝方巾丝巾', '配饰', 89.00, '100%桑蚕丝，手工卷边，优雅百搭', '68×68cm', '多色可选', 400),
('PRD-007', '男士商务休闲衬衫', '上衣', 259.00, '免烫抗皱面料，修身版型，商务通勤两穿', 'S/M/L/XL/2XL/3XL', '白色/蓝色/灰色', 350),
('PRD-008', '高腰显瘦牛仔裤', '裤装', 239.00, '弹力棉质牛仔面料，提臀收腹，修饰腿型', '25/26/27/28/29/30/31/32', '深蓝色/浅蓝色', 280),
('PRD-009', '新中式盘扣旗袍裙', '裙装', 399.00, '改良旗袍立领盘扣，提花面料，东方韵味', 'S/M/L/XL', '墨绿色/酒红色', 180),
('PRD-010', '轻薄防晒皮肤衣', '外套', 179.00, 'UPF50+高效防晒，超轻可收纳，透气不闷热', 'S/M/L/XL', '白色/粉色/浅蓝色', 420),
('PRD-011', '厚底增高老爹鞋', '鞋靴', 329.00, '5cm隐形增高，网面透气鞋面，潮流百搭', '35/36/37/38/39/40', '白色/灰色/粉色', 300),
('PRD-012', '925银锁骨链', '配饰', 129.00, 'S925纯银材质，简约几何造型，不易氧化褪色', '均码', '银色', 500),
('PRD-013', '针织开衫薄款外套', '外套', 269.00, '精梳棉混纺纱线，柔软亲肤，春秋百搭外搭', 'S/M/L/XL', '米白色/浅灰色', 250),
('PRD-014', '运动速干POLO衫', '上衣', 189.00, '吸湿排汗科技面料，弹力修身，运动休闲两穿', 'M/L/XL/2XL/3XL', '黑色/白色/深蓝色', 380),
('PRD-015', '百褶A字半身裙', '裙装', 219.00, '高腰松紧设计，灵动百褶，优雅显气质', 'S/M/L/XL', '黑色/卡其色', 220),
('PRD-016', '真皮乐福鞋女', '鞋靴', 459.00, '头层牛皮鞋面，羊皮内里，马衔扣装饰', '35/36/37/38/39', '黑色/棕色', 260),
('PRD-017', '羊绒围巾冬季', '配饰', 199.00, '100%山羊绒，手感软糯，保暖轻盈', '200×70cm', '灰色/驼色/红色', 350),
('PRD-018', '加绒卫衣连帽', '上衣', 229.00, '内里加厚摇粒绒，宽松落肩版型，保暖有型', 'M/L/XL/2XL/3XL', '黑色/灰色/墨绿色', 400),
('PRD-019', '阔腿西装裤', '裤装', 289.00, 'TR混纺面料垂坠有型，直筒阔腿版型，通勤利器', 'S/M/L/XL', '黑色/灰色', 300),
('PRD-020', '汉服元素改良衬衫', '上衣', 349.00, '交领系带设计，棉麻混纺面料，新中式国风', 'S/M/L/XL', '白色/浅蓝色', 200);

-- 订单
INSERT INTO orders (order_id, user_id, product_id, amount, status, payment_status, payment_method, tracking_number, carrier, address) VALUES
('ORD-001', 'USR-001', 'PRD-001', 129.00, 'shipped', 'paid', '微信支付', 'SF1234567890', '顺丰速运', '北京市朝阳区xxx路100号'),
('ORD-002', 'USR-001', 'PRD-004', 899.00, 'delivered', 'paid', '微信支付', 'SF0987654321', '顺丰速运', '北京市朝阳区xxx路100号'),
('ORD-003', 'USR-002', 'PRD-007', 259.00, 'pending', 'unpaid', NULL, NULL, NULL, '上海市浦东新区xxx路200号'),
('ORD-004', 'USR-001', 'PRD-016', 459.00, 'paid', 'paid', '支付宝', NULL, NULL, '北京市朝阳区xxx路100号'),
('ORD-005', 'USR-003', 'PRD-009', 399.00, 'cancelled', 'refunded', '微信支付', NULL, NULL, '广州市天河区xxx路300号');

-- 退款
INSERT INTO refunds (refund_id, order_id, user_id, amount, reason, status) VALUES
('REF-001', 'ORD-005', 'USR-003', 399.00, '尺码不合适，申请退货退款', 'completed');

-- 物流
INSERT INTO tracking_logs (order_id, tracking_number, carrier, status, location, estimated_delivery) VALUES
('ORD-001', 'SF1234567890', '顺丰速运', '运输中', '上海分拣中心', '2026-08-18'),
('ORD-002', 'SF0987654321', '顺丰速运', '已签收', '北京市朝阳区xxx路100号', '2026-08-10');

-- 物流历史
INSERT INTO tracking_history (tracking_number, status, location, event_time) VALUES
('SF1234567890', '到达上海分拣中心', '上海', '2026-08-16 08:00:00'),
('SF1234567890', '离开深圳集散中心', '深圳', '2026-08-15 20:00:00'),
('SF1234567890', '已揽件', '深圳', '2026-08-15 15:00:00'),
('SF0987654321', '已签收', '北京', '2026-08-10 16:30:00'),
('SF0987654321', '派送中', '北京', '2026-08-10 09:00:00'),
('SF0987654321', '到达北京分拣中心', '北京', '2026-08-09 22:00:00');