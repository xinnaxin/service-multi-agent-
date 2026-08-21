/* ========== 全局状态 ========== */
const API_BASE = 'http://localhost:8000';
const STATE = { role: '', sessionId: '', userId: '', currentPage: '', chatMessages: [] };

/* ========== 会话持久化 ========== */
function getSavedSessionId() {
    const key = 'service_agent_session_id';
    let sid = localStorage.getItem(key);
    if (!sid) {
        sid = 'SESS-' + Date.now().toString(36).toUpperCase();
        localStorage.setItem(key, sid);
    }
    return sid;
}
function saveSessionId(sid) {
    localStorage.setItem('service_agent_session_id', sid);
}

/* ========== 工具函数 ========== */
function $(id) { return document.getElementById(id); }
function $$(sel) { return document.querySelectorAll(sel); }
function toast(msg, type = 'info') {
    const c = $('toastContainer');
    const el = document.createElement('div');
    el.className = `toast toast-${type}`; el.textContent = msg;
    c.appendChild(el);
    setTimeout(() => { el.style.opacity = '0'; el.style.transition = 'opacity .3s'; setTimeout(() => el.remove(), 300); }, 3000);
}
async function api(method, path, body = null) {
    const opts = { method, headers: { 'Content-Type': 'application/json' } };
    if (body) opts.body = JSON.stringify(body);
    const res = await fetch(`${API_BASE}${path}`, opts);
    if (!res.ok) { const err = await res.text(); throw new Error(err); }
    return res.json();
}
function formatDate(d) { return d ? new Date(d).toLocaleString('zh-CN') : '-'; }
// 订单/退款/支付状态中文映射
const STATUS_CN_MAP = {
    // 订单状态
    pending: '待付款', paid: '已付款', shipped: '已发货',
    delivered: '已送达', completed: '已完成', cancelled: '已取消',
    processing: '处理中',
    // 支付状态
    unpaid: '未支付', refunded: '已退款', failed: '支付失败',
    // 退款状态
    approved: '已通过', rejected: '已拒绝', pending_approval: '待审核',
};

function statusBadge(status) {
    const styleMap = {
        // 订单
        pending:'warning', paid:'info', shipped:'info', delivered:'success',
        completed:'success', cancelled:'danger', processing:'info',
        // 支付
        unpaid:'warning', refunded:'info', failed:'danger',
        // 退款
        approved:'success', rejected:'danger', pending_approval:'warning',
    };
    const label = STATUS_CN_MAP[status] || status;
    return `<span class="badge badge-${styleMap[status]||'info'}">${label}</span>`;
}

/* ========== 登录 ========== */
function switchRole(role) {
    STATE.role = role;
    $$('#roleTabs .role-tab').forEach(t => t.classList.remove('active'));
    document.querySelector(`[data-role="${role}"]`).classList.add('active');
    $('adminCodeGroup').style.display = role === 'admin' ? 'block' : 'none';
}

async function doLogin() {
    const role = STATE.role;
    const userId = $('loginUserId').value.trim() || 'USR-001';
    const password = $('loginPassword').value;
    const adminCode = $('adminCode').value;

    if (!password) {
        toast('请输入登录密码', 'error');
        return;
    }
    if (role === 'admin' && !adminCode) {
        toast('请输入管理口令', 'error');
        return;
    }

    // 调用后端认证 API（后端统一返回 session_id）
    let loginResult;
    try {
        loginResult = await api('POST', '/auth/login', {
            user_id: userId,
            password: role === 'admin' ? adminCode : password,
            role: role,
        });
        if (!loginResult.success) {
            toast(role === 'admin' ? '口令错误或非管理员账号' : '用户编号或密码错误', 'error');
            return;
        }
        toast(`欢迎光临，${loginResult.username}！`, 'success');
    } catch (e) {
        toast('认证失败，请确保后端服务已启动', 'error');
        return;
    }

    STATE.sessionId = loginResult.session_id || getSavedSessionId();
    STATE.userId = loginResult.user_id || userId;
    STATE.role = loginResult.role || role;
    saveSessionId(STATE.sessionId);

    $('loginPage').style.display = 'none';
    $('appLayout').style.display = 'flex';

    if (STATE.role === 'admin') {
        $('sidebarAvatar').className = 'avatar avatar-admin';
        $('sidebarAvatar').textContent = '管';
        $('sidebarName').textContent = loginResult.username || '系统管理员';
        $('sidebarRole').textContent = '管理员';
        renderAdminNav();
        switchPage('admin-dashboard');
    } else {
        $('sidebarAvatar').className = 'avatar avatar-user';
        $('sidebarAvatar').textContent = '客';
        $('sidebarName').textContent = loginResult.username || `用户 ${userId}`;
        $('sidebarRole').textContent = '普通用户';
        renderUserNav();
        switchPage('user-chat');
    }
}

function doLogout() {
    // 先保存 userId，再清除 STATE
    STATE.role = ''; STATE.sessionId = ''; STATE.userId = ''; STATE.chatMessages = [];
    // 清除会话ID缓存
    localStorage.removeItem('service_agent_session_id');
    $('appLayout').style.display = 'none';
    $('loginPage').style.display = 'flex';
    $('loginUserId').value = '';
    $('loginPassword').value = '';
    $('adminCode').value = '';
    $('pageContent').innerHTML = '';
}

/* ========== 导航 ========== */
function renderUserNav() {
    $('sidebarNav').innerHTML = `
        <div class="nav-section">用户功能</div>
        <button class="nav-item active" data-page="user-chat" onclick="switchPage('user-chat')"><span class="icon">💬</span> 智能对话</button>
        <button class="nav-item" data-page="user-products" onclick="switchPage('user-products')"><span class="icon">🛍</span> 商品浏览</button>
        <button class="nav-item" data-page="user-orders" onclick="switchPage('user-orders')"><span class="icon">📦</span> 订单查询</button>
        <button class="nav-item" data-page="user-refund" onclick="switchPage('user-refund')"><span class="icon">↩</span> 退款申请</button>
        <button class="nav-item" data-page="user-faq" onclick="switchPage('user-faq')"><span class="icon">📖</span> 常见问题</button>
    `;
}
function renderAdminNav() {
    $('sidebarNav').innerHTML = `
        <div class="nav-section">管理功能</div>
        <button class="nav-item active" data-page="admin-dashboard" onclick="switchPage('admin-dashboard')"><span class="icon">📊</span> 系统概览</button>
        <button class="nav-item" data-page="admin-hitl" onclick="switchPage('admin-hitl')">
            <span class="icon" style="position:relative;">⏳<span id="hitlBadgeNav" style="display:none;position:absolute;top:-4px;right:-4px;background:var(--danger);color:var(--accent-text);border-radius:var(--radius-full);font-size:10px;padding:1px 5px;min-width:14px;text-align:center;">0</span></span>
            人工审核
        </button>
        <button class="nav-item" data-page="admin-memory" onclick="switchPage('admin-memory')"><span class="icon">🧠</span> 用户画像</button>
        <button class="nav-item" data-page="admin-products" onclick="switchPage('admin-products')"><span class="icon">🛍</span> 商品管理</button>
        <button class="nav-item" data-page="admin-rag" onclick="switchPage('admin-rag')"><span class="icon">📚</span> 知识库</button>
        <button class="nav-item" data-page="admin-sessions" onclick="switchPage('admin-sessions')"><span class="icon">📋</span> 会话记录</button>
        <button class="nav-item" data-page="admin-health" onclick="switchPage('admin-health')"><span class="icon">❤</span> 服务监控</button>
    `;
    // 登录后刷新一次待审数量
    refreshHitlBadge().catch(()=>{});
}

function switchPage(page) {
    STATE.currentPage = page;
    $$('#sidebarNav .nav-item').forEach(i => i.classList.remove('active'));
    const navItem = document.querySelector(`[data-page="${page}"]`);
    if (navItem) navItem.classList.add('active');

    const pages = {
        'user-chat': { title: '智能对话', breadcrumb: '首页 / 智能对话', render: renderChatPage },
        'user-products': { title: '商品浏览', breadcrumb: '首页 / 商品浏览', render: renderProductsPage },
        'user-orders': { title: '订单查询', breadcrumb: '首页 / 订单查询', render: renderOrdersPage },
        'user-refund': { title: '退款申请', breadcrumb: '首页 / 退款申请', render: renderRefundPage },
        'user-faq': { title: '常见问题', breadcrumb: '首页 / 常见问题', render: renderFAQPage },
        'admin-dashboard': { title: '系统概览', breadcrumb: '管理 / 系统概览', render: renderAdminDashboard },
        'admin-hitl': { title: '人工审核 (HITL)', breadcrumb: '管理 / 人工审核', render: renderHITLPage },
        'admin-memory': { title: '用户画像 (三层记忆)', breadcrumb: '管理 / 用户画像', render: renderMemoryPage },
        'admin-products': { title: '商品管理', breadcrumb: '管理 / 商品管理', render: renderAdminProductsPage },
        'admin-rag': { title: '知识库管理', breadcrumb: '管理 / 知识库管理', render: renderRAGPage },
        'admin-sessions': { title: '会话管理', breadcrumb: '管理 / 会话管理', render: renderSessionsPage },
        'admin-health': { title: '服务监控', breadcrumb: '管理 / 服务监控', render: renderHealthPage },
    };
    const p = pages[page];
    if (p) {
        $('pageTitle').textContent = p.title;
        $('breadcrumb').textContent = p.breadcrumb;
        p.render();
    }
}

/* ========== 用户：智能对话 ========== */
async function renderChatPage() {
    $('pageContent').innerHTML = `
        <div class="card" style="height:calc(100vh - 108px);display:flex;flex-direction:column;">
            <div class="card-header">
                <h3>智能对话</h3>
                <span class="msg-intent">DeepSeek V4 Flash</span>
            </div>
            <div class="chat-messages" id="chatMessages" style="flex:1;"></div>
            <div class="chat-input-area">
                <textarea id="chatInput" placeholder="请输入您的问题..." rows="1" onkeydown="if(event.key==='Enter'&&!event.shiftKey){event.preventDefault();sendMessage();}"></textarea>
                <button class="btn-send" onclick="sendMessage()" id="sendBtn">➤</button>
            </div>
        </div>
    `;

    // 加载用户历史对话（持久化，跨会话保存）
    if (STATE.chatMessages.length > 0) {
        // 如果内存中有消息，直接恢复（切屏场景）
        const saved = STATE.chatMessages.slice();
        STATE.chatMessages = [];
        saved.forEach(m => addChatMsg(m.role, m.intent, m.content, false));
    } else if (STATE.userId) {
        // 从后端加载用户历史对话（传递 user_id 获取持久化历史）
        try {
            const data = await api('GET', `/session/${STATE.sessionId}?user_id=${encodeURIComponent(STATE.userId)}&include_user_history=true`);
            if (data.messages && data.messages.length > 0) {
                data.messages.forEach(m => {
                    const role = m.role === 'user' ? 'user' : 'assistant';
                    addChatMsg(role, role === 'assistant' ? 'history' : '', m.content, false);
                });
                const totalCount = data.user_history_count || data.messages.length;
                toast(`已恢复 ${data.messages.length} 条历史对话`, 'info');
                console.log('用户历史加载成功：', { loaded: data.messages.length, total: totalCount });
            } else {
                console.log('用户历史为空，等待首次对话');
            }
        } catch (e) {
            console.warn('加载历史对话失败：', e.message);
        }
    }
}

let isSending = false;
async function sendMessage() {
    const input = $('chatInput');
    const msg = input.value.trim();
    if (!msg || isSending) return;
    input.value = '';
    isSending = true;
    $('sendBtn').disabled = true;

    addChatMsg('user', '', msg);
    addChatMsg('assistant', '...', '正在思考...');

    try {
        const data = await api('POST', '/chat', {
            session_id: STATE.sessionId,
            user_id: STATE.userId,
            message: msg,
        });
        document.querySelector('#chatMessages .chat-msg:last-child').remove();
        STATE.chatMessages.pop();
        // 若回复中包含"人工审核"或"pending_approval"，标记 HITL 状态
        const intentTag = /人工审核|pending_approval|等待人工/.test(data.response)
            ? 'HITL待审'
            : data.intent;
        addChatMsg('assistant', intentTag, data.response);
    } catch (e) {
        document.querySelector('#chatMessages .chat-msg:last-child').remove();
        STATE.chatMessages.pop();
        addChatMsg('assistant', 'error', '抱歉，服务暂时不可用，请稍后重试。');
    }
    isSending = false;
    $('sendBtn').disabled = false;
    input.focus();
}

function addChatMsg(role, intent, content, fromHistory = false) {
    const div = document.createElement('div');
    div.className = `chat-msg ${role}`;
    const avatar = role === 'user' ? '客' : '灵';
    const hitlBadge = intent === 'HITL待审'
        ? '<div class="msg-intent" style="background:var(--warning);color:var(--accent-text);">⏳ 人工审核中 (HITL)</div>'
        : (intent && role === 'assistant' ? `<div class="msg-intent">${intentMap(intent)}</div>` : '');
    div.innerHTML = `
        <div class="msg-avatar">${avatar}</div>
        <div>
            ${hitlBadge}
            <div class="msg-bubble">${escapeHtml(content)}</div>
            <div class="msg-meta">${new Date().toLocaleTimeString()}</div>
        </div>
    `;
    $('chatMessages').appendChild(div);
    $('chatMessages').scrollTop = $('chatMessages').scrollHeight;
    if (!fromHistory) {
        STATE.chatMessages.push({ role, intent, content });
    }
}

function intentMap(i) {
    const m = {
        faq: '常见问题', order: '订单查询', refund: '退款处理', human: '人工客服',
        error: '异常', guard_blocked: '安全拦截', 'HITL待审': '人工审核',
    };
    return m[i] || i;
}
function escapeHtml(s) { return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/\n/g,'<br>'); }

/* ========== 用户：订单查询 ========== */
function renderOrdersPage() {
    $('pageContent').innerHTML = `
        <div class="card">
            <div class="card-header"><h3>订单查询</h3></div>
            <div class="card-body">
                <div class="form-row">
                    <div class="form-group">
                        <label>订单编号</label>
                        <input type="text" id="orderIdInput" placeholder="例: ORD-001">
                    </div>
                    <div class="form-group" style="display:flex;align-items:flex-end;gap:8px;">
                        <button class="btn btn-primary" onclick="searchOrder()" style="height:38px;">查询订单</button>
                        <button class="btn btn-outline" onclick="searchUserOrders()" style="height:38px;">我的全部订单</button>
                    </div>
                </div>
            </div>
        </div>
        <div class="card">
            <div class="card-header"><h3>查询结果</h3></div>
            <div class="card-body" id="orderResult">
                <p style="color:var(--text-muted);text-align:center;padding:20px;">请输入订单编号查询，或点击「我的全部订单」</p>
            </div>
        </div>
    `;
}

async function searchOrder() {
    const oid = $('orderIdInput').value.trim();
    if (!oid) { toast('请输入订单编号', 'error'); return; }
    try {
        const order = await api('GET', `/order/${oid}`);
        $('orderResult').innerHTML = renderOrderDetail(order, true);
    } catch (e) {
        $('orderResult').innerHTML = `<p style="color:var(--danger);text-align:center;padding:20px;">订单 ${oid} 不存在</p>`;
    }
}

async function searchUserOrders() {
    try {
        const data = await api('GET', `/orders/user/${STATE.userId}`);
        if (data.count === 0) {
            $('orderResult').innerHTML = '<p style="text-align:center;padding:20px;color:var(--text-muted);">暂无订单记录</p>';
            return;
        }
        let html = '<div class="table-wrap"><table><thead><tr><th>订单编号</th><th>商品</th><th>金额</th><th>状态</th><th>时间</th><th>操作</th></tr></thead><tbody>';
        data.orders.forEach(o => {
            html += `<tr>
                <td><strong>${o.order_id}</strong></td>
                <td>${o.product_name}</td>
                <td>¥${o.amount}</td>
                <td>${statusBadge(o.status)}</td>
                <td>${formatDate(o.created_at)}</td>
                <td><button class="btn btn-outline btn-sm" onclick="viewOrderDetail('${o.order_id}')">详情</button></td>
            </tr>`;
        });
        html += '</tbody></table></div>';
        $('orderResult').innerHTML = html;
    } catch (e) { toast('查询失败', 'error'); }
}

async function viewOrderDetail(oid) {
    try {
        const order = await api('GET', `/order/${oid}`);
        let trackingHtml = '';
        try {
            const tracking = await api('GET', `/order/${oid}/tracking`);
            trackingHtml = `
                <div class="card" style="margin-top:12px;"><div class="card-header"><h3>物流信息</h3></div><div class="card-body">
                    <p>快递公司: ${tracking.carrier} | 运单号: ${tracking.tracking_number}</p>
                    <p>物流状态: ${tracking.status} | 当前位置: ${tracking.current_location}</p>
                    <p>预计送达: ${tracking.estimated_delivery}</p>
                    ${tracking.history.map(h => `<p style="font-size:.8rem;color:var(--text-muted);">${h.time} ${h.status}</p>`).join('')}
                </div></div>`;
        } catch (e) {}
        $('orderResult').innerHTML = renderOrderDetail(order, false) + trackingHtml;
    } catch (e) { toast('查询失败', 'error'); }
}

function renderOrderDetail(o, showBack) {
    return `
        <div style="display:flex;align-items:center;gap:12px;margin-bottom:12px;">
            ${showBack ? '' : '<button class="btn btn-outline btn-sm" onclick="searchUserOrders()">← 返回列表</button>'}
            <h3 style="font-size:1rem;">订单 ${o.order_id}</h3>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;font-size:.85rem;">
            <div><strong>商品:</strong> ${o.product_name}</div>
            <div><strong>金额:</strong> ¥${o.amount}</div>
            <div><strong>状态:</strong> ${statusBadge(o.status)}</div>
            <div><strong>支付:</strong> ${statusBadge(o.payment_status)}</div>
            <div><strong>下单时间:</strong> ${formatDate(o.created_at)}</div>
            <div><strong>物流单号:</strong> ${o.tracking_number || '暂无'}</div>
        </div>`;
}

/* ========== 用户：退款申请 ========== */
function renderRefundPage() {
    $('pageContent').innerHTML = `
        <div class="card">
            <div class="card-header"><h3>退款申请</h3></div>
            <div class="card-body">
                <div class="form-group"><label>订单编号</label><input type="text" id="refundOrderId" placeholder="例: ORD-001"></div>
                <div class="form-group"><label>退款原因</label><textarea id="refundReason" placeholder="请描述退款原因..."></textarea></div>
                <button class="btn btn-primary" onclick="submitRefund()">提交退款申请</button>
            </div>
        </div>
        <div class="card">
            <div class="card-header"><h3>退款查询</h3></div>
            <div class="card-body">
                <div class="form-row">
                    <div class="form-group"><label>退款单号</label><input type="text" id="refundIdInput" placeholder="例: REF-001"></div>
                    <div class="form-group" style="display:flex;align-items:flex-end;">
                        <button class="btn btn-outline" onclick="searchRefund()" style="height:38px;">查询退款</button>
                        <button class="btn btn-outline" onclick="searchMyRefunds()" style="height:38px;margin-left:8px;">我的退款记录</button>
                    </div>
                </div>
            </div>
        </div>
        <div id="refundResult"></div>
    `;
}

async function submitRefund() {
    const oid = $('refundOrderId').value.trim();
    const reason = $('refundReason').value.trim();
    if (!oid || !reason) { toast('请填写完整信息', 'error'); return; }
    try {
        const data = await api('POST', '/refund', { order_id: oid, reason, user_id: STATE.userId });
        $('refundResult').innerHTML = `
            <div class="card" style="border-left:3px solid var(--success);">
                <div class="card-body">
                    <h3 style="color:var(--success);">退款申请已提交</h3>
                    <p>退款单号: <strong>${data.refund_id}</strong></p>
                    <p>金额: ¥${data.amount} | 状态: ${statusBadge(data.status)}</p>
                </div>
            </div>`;
        toast('退款申请提交成功', 'success');
    } catch (e) { toast('退款申请失败: ' + e.message, 'error'); }
}

async function searchRefund() {
    const rid = $('refundIdInput').value.trim();
    if (!rid) { toast('请输入退款单号', 'error'); return; }
    try {
        const r = await api('GET', `/refund/${rid}`);
        $('refundResult').innerHTML = `
            <div class="card"><div class="card-header"><h3>退款详情</h3></div><div class="card-body">
                <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;font-size:.85rem;">
                    <div><strong>退款单号:</strong> ${r.refund_id}</div>
                    <div><strong>订单编号:</strong> ${r.order_id}</div>
                    <div><strong>金额:</strong> ¥${r.amount}</div>
                    <div><strong>状态:</strong> ${statusBadge(r.status)}</div>
                    <div><strong>原因:</strong> ${r.reason}</div>
                    <div><strong>时间:</strong> ${formatDate(r.created_at)}</div>
                </div>
            </div></div>`;
    } catch (e) { toast('退款单不存在', 'error'); }
}

async function searchMyRefunds() {
    try {
        const data = await api('GET', `/refunds/user/${STATE.userId}`);
        if (data.count === 0) { $('refundResult').innerHTML = '<p style="text-align:center;padding:20px;color:var(--text-muted);">暂无退款记录</p>'; return; }
        let html = '<div class="card"><div class="card-header"><h3>我的退款记录</h3></div><div class="table-wrap"><table><thead><tr><th>退款单号</th><th>订单编号</th><th>金额</th><th>状态</th><th>原因</th><th>时间</th></tr></thead><tbody>';
        data.refunds.forEach(r => {
            html += `<tr><td><strong>${r.refund_id}</strong></td><td>${r.order_id}</td><td>¥${r.amount}</td><td>${statusBadge(r.status)}</td><td>${r.reason}</td><td>${formatDate(r.created_at)}</td></tr>`;
        });
        html += '</tbody></table></div></div>';
        $('refundResult').innerHTML = html;
    } catch (e) { toast('查询失败', 'error'); }
}

/* ========== 用户：商品浏览 ========== */
let currentCategory = '';

async function renderProductsPage() {
    $('pageContent').innerHTML = `
        <div class="card">
            <div class="card-header"><h3>在售商品</h3></div>
            <div class="card-body">
                <div class="form-row">
                    <div class="form-group" style="flex:1;">
                        <label>商品分类</label>
                        <select id="productCategoryFilter" onchange="filterProducts()">
                            <option value="">全部商品</option>
                        </select>
                    </div>
                    <div class="form-group" style="flex:2;">
                        <label>关键词搜索</label>
                        <input type="text" id="productKeyword" placeholder="搜索商品名称..." onkeyup="if(event.key==='Enter')filterProducts()">
                    </div>
                    <div class="form-group" style="display:flex;align-items:flex-end;">
                        <button class="btn btn-primary" onclick="filterProducts()" style="height:38px;">搜索</button>
                    </div>
                </div>
            </div>
        </div>
        <div id="productsResult" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:16px;">
            <p style="color:var(--text-muted);text-align:center;grid-column:1/-1;padding:40px;">加载中...</p>
        </div>
    `;
    // 加载分类列表
    try {
        const cats = await api('GET', '/products/categories');
        const sel = $('productCategoryFilter');
        cats.forEach(c => { sel.innerHTML += `<option value="${c}">${c}</option>`; });
    } catch (e) { /* ignore */ }
    // 加载商品
    await loadProducts();
}

async function loadProducts() {
    try {
        const cat = currentCategory || '';
        const kw = ($('productKeyword')?.value || '').trim();
        const params = new URLSearchParams();
        if (cat) params.set('category', cat);
        if (kw) params.set('keyword', kw);
        const products = await api('GET', `/products?${params}`);
        renderProductCards(products);
    } catch (e) {
        $('productsResult').innerHTML = '<p style="color:var(--danger);text-align:center;grid-column:1/-1;padding:40px;">加载失败，请检查后端服务</p>';
    }
}

function filterProducts() {
    currentCategory = $('productCategoryFilter').value;
    loadProducts();
}

function renderProductCards(products) {
    if (products.length === 0) {
        $('productsResult').innerHTML = '<p style="color:var(--text-muted);text-align:center;grid-column:1/-1;padding:40px;">暂无商品</p>';
        return;
    }
    let html = '';
    products.forEach(p => {
        const stockClass = p.stock > 50 ? 'var(--success)' : p.stock > 0 ? 'var(--warning)' : 'var(--danger)';
        const stockText = p.stock > 0 ? `库存 ${p.stock} 件` : '已售罄';
        html += `
            <div class="card product-card" style="cursor:pointer;" onclick="openProductDetail('${p.product_id}')">
                <div class="product-category-tag">${p.category}</div>
                <h4 style="margin:12px 0 6px;font-size:1.05rem;">${p.product_name}</h4>
                <p style="font-size:.8rem;color:var(--text-muted);margin-bottom:8px;line-height:1.5;">${p.description.substring(0, 60)}${p.description.length > 60 ? '...' : ''}</p>
                <div style="display:flex;justify-content:space-between;align-items:center;">
                    <span style="font-size:1.3rem;font-weight:700;color:var(--danger);">¥${p.price}</span>
                    <span style="font-size:.75rem;color:${stockClass};">${stockText}</span>
                </div>
                <div style="margin-top:8px;font-size:.7rem;color:var(--text-muted);">
                    <span>尺码: ${p.size} | 颜色: ${p.color}</span>
                </div>
            </div>
        `;
    });
    $('productsResult').innerHTML = html;
}

async function openProductDetail(productId) {
    try {
        const p = await api('GET', `/product/${productId}`);
        const stockClass = p.stock > 50 ? 'var(--success)' : p.stock > 0 ? 'var(--warning)' : 'var(--danger)';
        $('pageContent').insertAdjacentHTML('afterbegin', `
            <div class="modal-overlay" id="productModal" onclick="if(event.target===this)closeProductModal()">
                <div class="modal-content" style="max-width:480px;">
                    <div class="card-header" style="display:flex;justify-content:space-between;align-items:center;">
                        <h3>${p.product_name}</h3>
                        <button onclick="closeProductModal()" style="background:none;border:none;font-size:1.5rem;cursor:pointer;color:var(--text-muted);">&times;</button>
                    </div>
                    <div class="card-body">
                        <div class="product-category-tag" style="display:inline-block;margin-bottom:12px;">${p.category}</div>
                        <div style="font-size:1.8rem;font-weight:700;color:var(--danger);margin-bottom:12px;">¥${p.price}</div>
                        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:16px;font-size:.85rem;">
                            <div><strong>商品编号:</strong> ${p.product_id}</div>
                            <div><strong>库存:</strong> <span style="color:${stockClass};">${p.stock} 件</span></div>
                            <div><strong>尺码:</strong> ${p.size}</div>
                            <div><strong>颜色:</strong> ${p.color}</div>
                        </div>
                        <div style="padding:12px;background:var(--bg-muted);border-radius:var(--radius-sm);font-size:.85rem;line-height:1.6;">
                            <strong>商品描述:</strong><br>${p.description}
                        </div>
                    </div>
                </div>
            </div>
        `);
    } catch (e) { toast('获取商品详情失败', 'error'); }
}

function closeProductModal() {
    const modal = $('productModal');
    if (modal) modal.remove();
}

/* ========== 管理员：商品管理 ========== */
async function renderAdminProductsPage() {
    $('pageContent').innerHTML = `
        <div class="card">
            <div class="card-header"><h3>商品管理</h3></div>
            <div class="card-body">
                <div class="form-row">
                    <div class="form-group" style="flex:1;">
                        <label>商品分类</label>
                        <select id="adminProductCatFilter" onchange="loadAdminProducts()">
                            <option value="">全部商品</option>
                        </select>
                    </div>
                    <div class="form-group" style="flex:2;">
                        <label>关键词搜索</label>
                        <input type="text" id="adminProductKeyword" placeholder="搜索商品名称..." onkeyup="if(event.key==='Enter')loadAdminProducts()">
                    </div>
                    <div class="form-group" style="display:flex;align-items:flex-end;">
                        <button class="btn btn-primary" onclick="loadAdminProducts()" style="height:38px;">搜索</button>
                    </div>
                </div>
            </div>
        </div>
        <div class="card">
            <div class="card-header">
                <h3>商品列表</h3>
                <span id="adminProdCount" style="font-size:.85rem;color:var(--text-muted);"></span>
            </div>
            <div class="card-body" id="adminProductsTable">
                <p style="color:var(--text-muted);text-align:center;padding:40px;">加载中...</p>
            </div>
        </div>
    `;
    try {
        const cats = await api('GET', '/products/categories');
        const sel = $('adminProductCatFilter');
        cats.forEach(c => { sel.innerHTML += `<option value="${c}">${c}</option>`; });
    } catch (e) { /* ignore */ }
    await loadAdminProducts();
}

async function loadAdminProducts() {
    try {
        const cat = $('adminProductCatFilter').value;
        const kw = ($('adminProductKeyword')?.value || '').trim();
        const params = new URLSearchParams();
        if (cat) params.set('category', cat);
        if (kw) params.set('keyword', kw);
        const products = await api('GET', `/products?${params}`);
        $('adminProdCount').textContent = `共 ${products.length} 款商品`;
        if (products.length === 0) {
            $('adminProductsTable').innerHTML = '<p style="text-align:center;color:var(--text-muted);padding:20px;">暂无商品</p>';
            return;
        }
        let html = '<div class="table-wrap"><table><thead><tr><th>编号</th><th>名称</th><th>分类</th><th>价格</th><th>库存</th><th>尺码</th><th>颜色</th></tr></thead><tbody>';
        products.forEach(p => {
            html += `<tr>
                <td>${p.product_id}</td>
                <td><strong>${p.product_name}</strong></td>
                <td>${p.category}</td>
                <td style="color:var(--danger);">¥${p.price}</td>
                <td>${p.stock}</td>
                <td>${p.size}</td>
                <td>${p.color}</td>
            </tr>`;
        });
        html += '</tbody></table></div>';
        $('adminProductsTable').innerHTML = html;
    } catch (e) { toast('加载失败', 'error'); }
}

/* ========== 用户：常见问题 ========== */
const FAQ_DATA = [
    { q: '退换货政策', a: '自签收之日起7天内，商品未使用且包装完好，可申请无理由退换货。数码产品需在签收后48小时内确认外观。退货运费：质量问题由商家承担，非质量问题由买家承担。退款将在收到退货后3-5个工作日内原路返回。' },
    { q: '配送政策', a: '全国包邮（港澳台及偏远地区除外）。下单后24小时内发货，默认使用顺丰速运，配送时效1-3天。订单满99元免运费。' },
    { q: '支付方式', a: '支持微信支付、支付宝、银联卡支付。支持分期付款：3期、6期、12期。支付成功后订单状态自动更新为已付款。' },
    { q: '售后服务', a: '所有商品享受国家三包政策。手机、电脑等数码产品享受1年质保。售后热线: 400-888-8888（工作日9:00-18:00）。在线客服工作时间: 每天8:00-22:00。' },
    { q: '会员权益', a: '注册即享会员价。消费满1000元升级银卡(9.5折)，满5000元升级金卡(9折)，满10000元升级钻石会员(8.5折)。会员生日当月享双倍积分。' },
    { q: '发票开具', a: '下单时可选择开具电子发票或纸质发票，电子发票将在确认收货后发送至邮箱。' },
    { q: '修改订单地址', a: '订单未发货前可在订单详情页修改收货地址；已发货请联系客服协助处理。' },
    { q: '取消订单', a: '订单未发货前可直接取消；已发货需拒收后申请退款。' },
];

function renderFAQPage() {
    let html = '<div class="faq-grid">';
    FAQ_DATA.forEach((f, idx) => {
        html += `<div class="faq-card" onclick="quickAnswerFaq(${idx})"><h4>${f.q}</h4><p>${f.a}</p></div>`;
    });
    html += '</div>';
    $('pageContent').innerHTML = html;
}

// 点击常见问题卡片：直接展示预设答案（0ms 延迟，不调用后端 LLM）
function quickAnswerFaq(idx) {
    const faq = FAQ_DATA[idx];
    switchPage('user-chat');
    // 等待对话页渲染完成后展示问答
    requestAnimationFrame(() => {
        addChatMsg('user', '', faq.q);
        addChatMsg('assistant', 'faq', faq.a);
        // 异步记录到会话历史（不阻塞 UI）
        fetch(`${API_BASE}/chat`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                session_id: STATE.sessionId,
                user_id: STATE.userId,
                message: `__faq_cache__${faq.q}`,
            }),
        }).then(r => r.json()).then(data => {
            // 如果后端返回了更好的答案，替换展示
            if (data.response && data.response !== faq.a && !data.response.includes('抱歉')) {
                const msgs = document.querySelectorAll('#chatMessages .chat-msg.assistant');
                const last = msgs[msgs.length - 1];
                if (last) {
                    const bubble = last.querySelector('.msg-bubble');
                    if (bubble) bubble.textContent = data.response;
                }
            }
        }).catch(() => {});
    });
}

/* ========== 管理员：用户画像（三层记忆系统） ========== */
async function renderMemoryPage() {
    $('pageContent').innerHTML = `
        <div class="card">
            <div class="card-header">
                <h3>🧠 三层记忆系统 - 用户画像中心</h3>
                <p style="font-size:.85rem;color:var(--text-muted);margin:4px 0 0;">长期记忆(Redis+Milvus) | 工作记忆(进程内存) | 短期记忆(Redis对话历史)</p>
            </div>
            <div class="card-body">
                <!-- 查询区 -->
                <div class="form-row" style="margin-bottom:16px;">
                    <div class="form-group" style="flex:1;">
                        <label>用户编号</label>
                        <input type="text" id="memoryUserId" class="form-control" placeholder="输入用户编号，如 USR-001" value="${STATE.userId || 'USR-001'}" />
                    </div>
                    <div class="form-group" style="display:flex;align-items:flex-end;gap:8px;">
                        <button class="btn btn-primary" onclick="loadUserProfile()">🔍 查询画像</button>
                        <button class="btn btn-secondary" onclick="loadWorkingStats()">📊 工作记忆</button>
                    </div>
                </div>

                <!-- 用户画像展示 -->
                <div id="profileDisplay" style="margin-bottom:20px;">
                    <div class="empty-state">
                        <div class="empty-icon">🧠</div>
                        <div class="empty-text">输入用户编号查看画像信息</div>
                    </div>
                </div>

                <!-- 相似用户 -->
                <div id="similarUsers" style="display:none;margin-top:20px;"></div>
            </div>
        </div>
    `;
}

async function loadUserProfile() {
    const userId = $('memoryUserId').value.trim();
    if (!userId) { toast('请输入用户编号', 'error'); return; }

    $('profileDisplay').innerHTML = '<div class="loading">加载中...</div>';
    try {
        const data = await api('GET', `/memory/profile/${userId}`);
        const p = data.profile || {};
        const ctx = data.profile_context || '(暂无画像摘要)';
        const milvus = data.milvus_connected;

        let prefsHtml = '';
        const prefs = p.category_preferences || {};
        if (Object.keys(prefs).length > 0) {
            const sorted = Object.entries(prefs).sort((a,b) => b[1]-a[1]);
            prefsHtml = sorted.map(([cat, cnt]) =>
                `<span class="badge badge-info" style="margin:2px;">${cat} (${cnt}次)</span>`
            ).join('');
        }

        const faqs = p.frequent_questions || [];

        $('profileDisplay').innerHTML = `
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;">
                <!-- 基础信息 -->
                <div class="card" style="box-shadow:none;border:1px solid var(--border);">
                    <div class="card-header"><h4>📋 基础信息</h4></div>
                    <div class="card-body" style="font-size:.9rem;">
                        <p><strong>用户编号:</strong> <code>${userId}</code></p>
                        <p><strong>会员等级:</strong> ${p.vip_level || '普通'}</p>
                        <p><strong>偏好分类:</strong> ${p.preferred_category || '未知'}</p>
                        <p><strong>累计交互:</strong> ${p.interaction_count || 0} 次</p>
                        <p><strong>退款次数:</strong> ${p.refund_count || 0} 次</p>
                        <p><strong>退款总额:</strong> ¥${(p.total_refund_amount || 0).toFixed(2)}</p>
                        <p><strong>最后活跃:</strong> ${p.last_active ? formatDate(new Date(p.last_active * 1000).toISOString()) : '-'}</p>
                    </div>
                </div>

                <!-- 偏好与常问 -->
                <div class="card" style="box-shadow:none;border:1px solid var(--border);">
                    <div class="card-header"><h4>🎯 偏好 & 常问</h4></div>
                    <div class="card-body" style="font-size:.9rem;">
                        <p><strong>偏好分类明细:</strong></p>
                        <div style="margin:4px 0 12px;">${prefsHtml || '<span style="color:var(--text-muted);">暂无</span>'}</div>
                        <p><strong>常问问题(近3条):</strong></p>
                        <ul style="margin:4px 0;padding-left:20px;">
                            ${faqs.slice(-3).map(q => `<li>${escapeHtml(q)}</li>`).join('') || '<li style="color:var(--text-muted);">暂无</li>'}
                        </ul>
                    </div>
                </div>
            </div>

            <!-- 画像上下文（注入到LLM的内容） -->
            <div class="card" style="box-shadow:none;border:1px solid var(--success-border);margin-top:16px;">
                <div class="card-header"><h4>💡 注入LLM的画像上下文</h4></div>
                <div class="card-body">
                    <code style="background:var(--bg-muted);padding:8px;display:block;border-radius:var(--radius-sm);font-size:.85rem;">${escapeHtml(ctx)}</code>
                </div>
            </div>

            <!-- Milvus 状态 -->
            <div style="margin-top:12px;text-align:right;">
                <span class="badge ${milvus ? 'badge-ok' : 'badge-warn'}">
                    Milvus: ${milvus ? '已连接 ✓' : '未连接（纯Redis模式）'}
                </span>
            </div>

            <!-- 操作按钮 -->
            <div style="margin-top:12px;display:flex;gap:8px;">
                <button class="btn btn-secondary" onclick="updateProfilePrompt('${userId}')">✏️ 更新画像</button>
                <button class="btn btn-secondary" onclick="loadSimilarUsers('${userId}')">👥 相似用户</button>
            </div>
        `;
    } catch (e) {
        $('profileDisplay').innerHTML = `
            <div class="empty-state">
                <div class="empty-icon">⚠️</div>
                <div class="empty-text">加载失败: ${escapeHtml(e.message)}</div>
            </div>`;
    }
}

async function updateProfilePrompt(userId) {
    const vip = prompt('会员等级 (如 gold/silver/普通):');
    if (vip === null) return;
    const cat = prompt('偏好分类 (如 数码/服饰/食品):');
    if (cat === null) return;
    const updates = {};
    if (vip) updates.vip_level = vip;
    if (cat) updates.preferred_category = cat;
    if (Object.keys(updates).length === 0) { toast('未输入任何更新', 'info'); return; }
    try {
        await api('PUT', `/memory/profile/${userId}`, updates);
        toast('画像更新成功', 'success');
        loadUserProfile();
    } catch (e) {
        toast(`更新失败: ${e.message}`, 'error');
    }
}

async function loadSimilarUsers(userId) {
    try {
        const data = await api('GET', `/memory/profile/${userId}/similar?top_k=5`);
        const users = data.similar_users || [];
        if (users.length === 0) {
            toast('暂无相似用户数据（需要更多用户画像）', 'info');
            return;
        }
        $('similarUsers').style.display = 'block';
        $('similarUsers').innerHTML = `
            <div class="card" style="box-shadow:none;border:1px solid var(--border);margin-top:16px;">
                <div class="card-header"><h4>👥 相似用户（协同过滤）</h4></div>
                <div class="card-body">
                    <table class="data-table">
                        <thead><tr><th>用户编号</th><th>相似度</th><th>会员等级</th><th>偏好分类</th></tr></thead>
                        <tbody>
                            ${users.map(u => `
                                <tr>
                                    <td><code>${u.user_id}</code></td>
                                    <td>${(u.score * 100).toFixed(1)}%</td>
                                    <td>${u.vip_level || '-'}</td>
                                    <td>${u.preferred_category || '-'}</td>
                                </tr>
                            `).join('')}
                        </tbody>
                    </table>
                </div>
            </div>
        `;
    } catch (e) {
        toast(`相似用户查询失败: ${e.message}`, 'error');
    }
}

async function loadWorkingStats() {
    try {
        const stats = await api('GET', '/memory/working/stats');
        $('profileDisplay').innerHTML = `
            <div class="card" style="box-shadow:none;border:1px solid var(--border);">
                <div class="card-header"><h4>⚡ 工作记忆统计（进程内存）</h4></div>
                <div class="card-body">
                    <div class="stats-grid">
                        <div class="stat-card"><div class="stat-icon icon-blue">📦</div><div class="stat-info"><h3>${stats.total_entries}</h3><p>总缓存条目</p></div></div>
                        <div class="stat-card"><div class="stat-icon icon-green">✅</div><div class="stat-info"><h3>${stats.active_entries}</h3><p>活跃条目</p></div></div>
                        <div class="stat-card"><div class="stat-icon icon-orange">⏰</div><div class="stat-info"><h3>${stats.expired_entries}</h3><p>已过期</p></div></div>
                        <div class="stat-card"><div class="stat-icon icon-purple">📊</div><div class="stat-info"><h3>${stats.max_size}</h3><p>最大容量</p></div></div>
                    </div>
                    <div style="margin-top:16px;text-align:center;">
                        <button class="btn btn-danger" onclick="clearWorkingMem()">🗑 清空工作记忆</button>
                    </div>
                </div>
            </div>
        `;
    } catch (e) {
        toast(`获取工作记忆统计失败: ${e.message}`, 'error');
    }
}

async function clearWorkingMem() {
    try {
        await api('POST', '/memory/working/clear');
        toast('工作记忆已清空', 'success');
        loadWorkingStats();
    } catch (e) {
        toast(`清空失败: ${e.message}`, 'error');
    }
}

/* ========== 管理员：HITL 人工审核 ========== */
async function refreshHitlBadge() {
    try {
        const data = await api('GET', '/hitl/refunds/pending?limit=1');
        const n = data.pending_count || 0;
        const el = $('hitlBadgeNav');
        if (el) {
            el.textContent = n;
            el.style.display = n > 0 ? 'inline-block' : 'none';
        }
    } catch (_) { /* ignore */ }
}

async function renderHITLPage() {
    $('pageContent').innerHTML = `
        <div class="card">
            <div class="card-header" style="display:flex;justify-content:space-between;align-items:center;">
                <div>
                    <h3>⏳ 人工审核中心 (Human-in-the-Loop)</h3>
                    <p style="font-size:.85rem;color:var(--text-muted);margin:4px 0 0;">超过阈值 ¥<span id="hitlThres">500</span> 的退款申请会自动暂停，等待人工确认</p>
                </div>
                <div style="display:flex;gap:8px;align-items:center;">
                    <span id="hitlPendingCount" class="badge badge-warn">加载中...</span>
                    <button class="btn btn-primary" onclick="renderHITLPage()">🔄 刷新</button>
                </div>
            </div>
            <div class="card-body">
                <div id="hitlTable" style="min-height:200px;"><div class="empty-state"><div class="empty-icon">⏳</div><div class="empty-text">正在加载待审列表...</div></div></div>
            </div>
        </div>
    `;
    try {
        const data = await api('GET', '/hitl/refunds/pending?limit=99');
        $('hitlThres').textContent = data.hitl_threshold || 500;
        const n = data.pending_count || 0;
        $('hitlPendingCount').textContent = n > 0 ? `${n} 笔待审` : '0 待审';
        $('hitlPendingCount').className = 'badge ' + (n > 0 ? 'badge-warn' : 'badge-ok');

        if (n === 0) {
            $('hitlTable').innerHTML = `
                <div class="empty-state">
                    <div class="empty-icon">✅</div>
                    <div class="empty-title">暂无待审退款</div>
                    <div class="empty-text">所有超过 ¥${data.hitl_threshold || 500} 的大额退款申请都会显示在这里</div>
                </div>`;
            return;
        }
        let rows = '';
        (data.approvals || []).forEach(r => {
            rows += `
            <tr>
                <td><code>${r.refund_id}</code></td>
                <td><code>${r.order_id}</code></td>
                <td>${r.user_id}</td>
                <td style="font-weight:600;color:var(--danger);">¥${Number(r.amount).toFixed(2)}</td>
                <td>${escapeHtml(r.reason || '-')}</td>
                <td>${formatDate(r.created_at)}</td>
                <td style="white-space:nowrap;">
                    <input class="form-control" id="remarks_${r.refund_id}" placeholder="备注（拒绝必填）" style="width:180px;display:inline-block;margin-right:6px;" />
                    <button class="btn btn-success" style="padding:6px 14px;margin-right:4px;" onclick="hitlApprove('${r.refund_id}', true)">✅ 通过</button>
                    <button class="btn btn-danger" style="padding:6px 14px;" onclick="hitlApprove('${r.refund_id}', false)">❌ 拒绝</button>
                </td>
            </tr>`;
        });
        $('hitlTable').innerHTML = `
            <table class="data-table">
                <thead><tr>
                    <th>退款单号</th><th>订单号</th><th>用户</th>
                    <th>退款金额</th><th>退款原因</th><th>申请时间</th><th>操作</th>
                </tr></thead>
                <tbody>${rows}</tbody>
            </table>
        `;
    } catch (e) {
        $('hitlTable').innerHTML = `
            <div class="empty-state">
                <div class="empty-icon">⚠️</div>
                <div class="empty-title">加载失败</div>
                <div class="empty-text">${escapeHtml(e.message || '请确保后端服务已启动')}</div>
            </div>`;
    }
}

async function hitlApprove(refund_id, approved) {
    const remarksEl = $(`remarks_${refund_id}`);
    const remarks = remarksEl ? remarksEl.value.trim() : '';
    if (!approved && !remarks) {
        toast('拒绝退款请填写备注原因', 'error');
        return;
    }
    try {
        const r = await api('POST', '/hitl/refunds/approve', { refund_id, approved, remarks });
        toast(r.message || (approved ? '已通过退款' : '已拒绝退款'), 'success');
        renderHITLPage();
        refreshHitlBadge();
    } catch (e) {
        toast(`操作失败: ${e.message}`, 'error');
    }
}

/* ========== 管理员：系统概览 ========== */
async function renderAdminDashboard() {
    $('pageContent').innerHTML = `
        <div class="stats-grid">
            <div class="stat-card"><div class="stat-icon icon-blue">📦</div><div class="stat-info"><h3 id="statOrders">-</h3><p>总订单数</p></div></div>
            <div class="stat-card"><div class="stat-icon icon-green">↩</div><div class="stat-info"><h3 id="statRefunds">-</h3><p>退款记录</p></div></div>
            <div class="stat-card"><div class="stat-icon icon-orange">📋</div><div class="stat-info"><h3 id="statSessions">-</h3><p>活跃会话</p></div></div>
            <div class="stat-card"><div class="stat-icon icon-purple">❤</div><div class="stat-info"><h3 id="statHealth">-</h3><p>服务状态</p></div></div>
        </div>
        <div class="card"><div class="card-header"><h3>系统信息</h3></div><div class="card-body" id="sysInfo" style="display:grid;grid-template-columns:1fr 1fr;gap:8px;font-size:.85rem;">
            <p>加载中...</p>
        </div></div>
    `;
    try {
        const health = await api('GET', '/health');
        $('statHealth').textContent = health.status === 'ok' ? '正常' : '异常';
        $('statHealth').style.color = health.status === 'ok' ? 'var(--success)' : 'var(--danger)';
        $('topbarStatus').innerHTML = health.status === 'ok' ? '● 在线' : '● 离线';
        $('topbarStatus').style.color = health.status === 'ok' ? 'var(--success)' : 'var(--danger)';
        $('sysInfo').innerHTML = `
            <div><strong>服务状态:</strong> ${health.status}</div><div><strong>版本:</strong> ${health.version}</div>
            <div><strong>LLM 模型:</strong> DeepSeek V4 Flash</div><div><strong>Embedding:</strong> 千问 text-embedding-v2</div>
            <div><strong>向量库:</strong> ChromaDB</div><div><strong>内存:</strong> Redis</div>
        `;
    } catch (e) {
        $('statHealth').textContent = '离线';
        $('statHealth').style.color = 'var(--danger)';
        $('topbarStatus').innerHTML = '● 离线';
        $('topbarStatus').style.color = 'var(--danger)';
    }
    try {
        const orders = await api('GET', '/orders/user/USR-001');
        $('statOrders').textContent = orders.count;
    } catch (e) { $('statOrders').textContent = 'N/A'; }
    try {
        const refunds = await api('GET', '/refunds/user/USR-003');
        $('statRefunds').textContent = refunds.count;
    } catch (e) { $('statRefunds').textContent = 'N/A'; }
    $('statSessions').textContent = '-';
}

/* ========== 管理员：知识库管理 ========== */
function renderRAGPage() {
    $('pageContent').innerHTML = `
        <div class="card">
            <div class="card-header"><h3>知识库文档管理</h3></div>
            <div class="card-body">
                <div class="form-group"><label>添加知识文档</label><textarea id="ragContent" placeholder="输入要添加到知识库的文档内容..." style="min-height:120px;"></textarea></div>
                <div class="form-group"><label>来源标识</label><input type="text" id="ragSource" placeholder="例: 产品手册v2.0"></div>
                <button class="btn btn-primary" onclick="addRAGDocument()">添加到知识库</button>
            </div>
        </div>
        <div class="card">
            <div class="card-header"><h3>知识库检索测试</h3></div>
            <div class="card-body">
                <div class="form-row">
                    <div class="form-group"><label>查询文本</label><input type="text" id="ragQuery" placeholder="例: 退换货政策"></div>
                    <div class="form-group" style="display:flex;align-items:flex-end;">
                        <button class="btn btn-outline" onclick="searchRAG()" style="height:38px;">检索</button>
                    </div>
                </div>
            </div>
        </div>
        <div id="ragResult"></div>
    `;
}

async function addRAGDocument() {
    const content = $('ragContent').value.trim();
    const source = $('ragSource').value.trim() || 'manual';
    if (!content) { toast('请输入文档内容', 'error'); return; }
    try {
        const params = new URLSearchParams({ content, source });
        const res = await fetch(`${API_BASE}/rag/documents?${params}`, { method: 'POST' });
        const data = await res.json();
        toast(`成功添加 ${data.chunk_count} 个文档片段`, 'success');
        $('ragContent').value = '';
    } catch (e) { toast('添加失败', 'error'); }
}

async function searchRAG() {
    const query = $('ragQuery').value.trim();
    if (!query) { toast('请输入查询文本', 'error'); return; }
    try {
        const data = await api('POST', '/rag/query', { query, top_k: 5 });
        let html = '<div class="card"><div class="card-header"><h3>检索结果</h3></div><div class="card-body">';
        if (data.documents.length === 0) {
            html += '<p style="text-align:center;color:var(--text-muted);">未找到相关文档</p>';
        } else {
            data.documents.forEach((doc, i) => {
                html += `<div style="padding:10px;margin-bottom:8px;background:var(--bg-muted);border-radius:var(--radius-sm);border-left:3px solid var(--danger);">
                    <div style="font-size:.75rem;color:var(--danger);margin-bottom:4px;">来源: ${doc.source || '未知'} | 相关度: #${i+1}</div>
                    <div style="font-size:.85rem;">${doc.content.substring(0, 300)}...</div>
                </div>`;
            });
        }
        html += '</div></div>';
        $('ragResult').innerHTML = html;
    } catch (e) { toast('检索失败: ' + e.message, 'error'); }
}

/* ========== 管理员：会话管理 ========== */
function renderSessionsPage() {
    $('pageContent').innerHTML = `
        <div class="card">
            <div class="card-header"><h3>会话管理</h3></div>
            <div class="card-body">
                <div class="form-row">
                    <div class="form-group"><label>会话ID</label><input type="text" id="sessionIdInput" placeholder="输入会话ID"></div>
                    <div class="form-group" style="display:flex;align-items:flex-end;gap:8px;">
                        <button class="btn btn-outline" onclick="viewSession()" style="height:38px;">查看会话</button>
                        <button class="btn btn-danger btn-sm" onclick="clearSession()" style="height:38px;">清除会话</button>
                    </div>
                </div>
            </div>
        </div>
        <div id="sessionResult"></div>
    `;
}

async function viewSession() {
    const sid = $('sessionIdInput').value.trim();
    if (!sid) { toast('请输入会话ID', 'error'); return; }
    try {
        const data = await api('GET', `/session/${sid}`);
        let html = `<div class="card"><div class="card-header"><h3>会话: ${sid}</h3><span>${data.message_count} 条消息</span></div><div class="card-body">`;
        if (data.messages.length === 0) {
            html += '<p style="text-align:center;color:var(--text-muted);">该会话无历史记录</p>';
        } else {
            data.messages.forEach(m => {
                const cls = m.role === 'user' ? 'var(--danger)' : 'var(--success)';
                html += `<div style="padding:8px;margin-bottom:6px;background:var(--bg-muted);border-radius:var(--radius-sm);border-left:3px solid ${cls};">
                    <span style="font-size:.75rem;font-weight:600;color:${cls};">${m.role === 'user' ? '用户' : '客服'}</span>
                    <span style="font-size:.7rem;color:var(--text-muted);margin-left:8px;">${formatDate(m.timestamp)}</span>
                    <div style="font-size:.85rem;margin-top:4px;">${m.content}</div>
                </div>`;
            });
        }
        html += '</div></div>';
        $('sessionResult').innerHTML = html;
    } catch (e) { toast('查询失败', 'error'); }
}

async function clearSession() {
    const sid = $('sessionIdInput').value.trim();
    if (!sid) { toast('请输入会话ID', 'error'); return; }
    if (!confirm(`确定清除会话 ${sid} 的所有记录？`)) return;
    try {
        await api('DELETE', `/session/${sid}`);
        toast('会话已清除', 'success');
        $('sessionResult').innerHTML = '';
    } catch (e) { toast('清除失败', 'error'); }
}

/* ========== 管理员：服务监控 ========== */
async function renderHealthPage() {
    $('pageContent').innerHTML = `
        <div class="card"><div class="card-header"><h3>服务健康状态</h3></div><div class="card-body" id="healthInfo" style="text-align:center;padding:40px;">
            <p style="color:var(--text-muted);">加载中...</p>
        </div></div>
        <div class="card">
            <div class="card-header"><h3>API 端点测试</h3></div>
            <div class="card-body" id="endpointTests">
                <p style="color:var(--text-muted);text-align:center;">点击下方按钮测试各端点</p>
            </div>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <button class="btn btn-outline btn-sm" onclick="testEndpoint('/health')">Health</button>
            <button class="btn btn-outline btn-sm" onclick="testEndpoint('/order/ORD-001')">Order</button>
            <button class="btn btn-outline btn-sm" onclick="testEndpoint('/orders/user/USR-001')">User Orders</button>
            <button class="btn btn-outline btn-sm" onclick="testEndpoint('/refund/REF-001')">Refund</button>
            <button class="btn btn-outline btn-sm" onclick="testEndpoint('/refunds/user/USR-003')">User Refunds</button>
        </div>
    `;
    try {
        const health = await api('GET', '/health');
        $('healthInfo').innerHTML = `
            <div style="font-size:3rem;color:${health.status==='ok'?'var(--success)':'var(--danger)'};margin-bottom:12px;">
                ${health.status==='ok'?'✅':'❌'}
            </div>
            <h3 style="color:${health.status==='ok'?'var(--success)':'var(--danger)'};">服务${health.status==='ok'?'正常运行':'异常'}</h3>
            <p style="font-size:.85rem;color:var(--text-muted);">版本: ${health.version}</p>
        `;
    } catch (e) {
        $('healthInfo').innerHTML = '<div style="font-size:3rem;">❌</div><h3 style="color:var(--danger);">服务不可用</h3>';
    }
}

async function testEndpoint(path) {
    try {
        const data = await api('GET', path);
        const tests = $('endpointTests');
        tests.innerHTML = `<div style="padding:8px;background:var(--success-bg);border-radius:var(--radius-sm);margin-bottom:6px;border:1px solid var(--success-border);">
            <strong style="color:var(--success);">GET ${path}</strong> → 200 OK
            <pre style="font-size:.75rem;margin-top:4px;overflow-x:auto;color:var(--text-tertiary);">${JSON.stringify(data, null, 2).substring(0, 500)}</pre>
        </div>` + tests.innerHTML;
    } catch (e) {
        $('endpointTests').innerHTML = `<div style="padding:8px;background:var(--danger-bg);border-radius:var(--radius-sm);margin-bottom:6px;border:1px solid var(--danger-border);">
            <strong style="color:var(--danger);">GET ${path}</strong> → ${e.message}
        </div>` + $('endpointTests').innerHTML;
    }
}

/* ========== 初始化 ========== */
document.addEventListener('DOMContentLoaded', () => {
    $('loginUserId').value = 'USR-001';
});