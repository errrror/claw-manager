// Claw Manager - Web Frontend JavaScript

const API_BASE = '/api';
let agents = [];
let stats = {};

// ============ API Functions ============

async function fetchAgents() {
    const response = await fetch(`${API_BASE}/agents`);
    if (response.ok) {
        agents = await response.json();
        renderAgents();
    }
}

async function fetchStats() {
    const response = await fetch(`${API_BASE}/stats`);
    if (response.ok) {
        stats = await response.json();
        updateStats();
    }
}

async function createAgent(agentData) {
    const response = await fetch(`${API_BASE}/agents`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(agentData)
    });
    if (response.ok) {
        await fetchAgents();
        await fetchStats();
        return true;
    }
    return false;
}

async function updateAgent(id, agentData) {
    const response = await fetch(`${API_BASE}/agents/${id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(agentData)
    });
    if (response.ok) {
        await fetchAgents();
        return true;
    }
    return false;
}

async function deleteAgent(id) {
    if (!confirm('确定要删除这个 Agent 吗？')) return;
    
    const response = await fetch(`${API_BASE}/agents/${id}`, {
        method: 'DELETE'
    });
    if (response.ok) {
        await fetchAgents();
        await fetchStats();
    }
}

async function sendCommand(agentId, command, timeout) {
    const response = await fetch(`${API_BASE}/agents/${agentId}/command`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ command, timeout, async_execute: false })
    });
    if (response.ok) {
        return await response.json();
    }
    throw new Error('Command failed');
}

async function checkHealth(agentId) {
    const response = await fetch(`${API_BASE}/agents/${agentId}/health`);
    if (response.ok) {
        return await response.json();
    }
    return null;
}

// ============ UI Functions ============

function updateStats() {
    document.getElementById('totalAgents').textContent = stats.total_agents || 0;
    document.getElementById('onlineAgents').textContent = stats.online_agents || 0;
    document.getElementById('offlineAgents').textContent = stats.offline_agents || 0;
    document.getElementById('errorAgents').textContent = stats.error_agents || 0;
    document.getElementById('uptime').textContent = formatUptime(stats.uptime_seconds);
}

function formatUptime(seconds) {
    if (!seconds) return '0s';
    if (seconds < 60) return `${Math.floor(seconds)}s`;
    if (seconds < 3600) return `${Math.floor(seconds / 60)}m`;
    if (seconds < 86400) return `${Math.floor(seconds / 3600)}h`;
    return `${Math.floor(seconds / 86400)}d`;
}

function renderAgents() {
    const grid = document.getElementById('agentsGrid');
    const empty = document.getElementById('emptyState');
    
    if (agents.length === 0) {
        grid.innerHTML = '';
        empty.style.display = 'block';
        return;
    }
    
    empty.style.display = 'none';
    grid.innerHTML = agents.map(agent => `
        <div class="agent-card">
            <div class="agent-header">
                <span class="agent-name">${escapeHtml(agent.name)}</span>
                <span class="status-badge ${agent.status}">${getStatusText(agent.status)}</span>
            </div>
            <div class="agent-type">类型: ${escapeHtml(agent.type)}</div>
            <div class="agent-url">${escapeHtml(agent.url)}</div>
            <div class="agent-meta">
                <span>ID: ${escapeHtml(agent.id)}</span>
                <span>心跳: ${agent.health_check_count || 0}</span>
            </div>
            ${agent.metadata && agent.metadata.description ? `<div class="agent-desc">${escapeHtml(agent.metadata.description)}</div>` : ''}
            <div class="agent-actions">
                <button class="btn" onclick="checkAgentHealth('${agent.id}')">健康检查</button>
                <button class="btn" onclick="showCommandModal('${agent.id}')">发送命令</button>
                <button class="btn" onclick="editAgent('${agent.id}')">编辑</button>
                <button class="btn" onclick="deleteAgent('${agent.id}')">删除</button>
            </div>
        </div>
    `).join('');
}

function getStatusText(status) {
    const map = {
        'online': '在线',
        'offline': '离线',
        'busy': '忙碌',
        'error': '错误',
        'unknown': '未知'
    };
    return map[status] || status;
}

function escapeHtml(text) {
    if (!text) return '';
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function showAddModal() {
    document.getElementById('modalTitle').textContent = '添加 Agent';
    document.getElementById('agentId').value = '';
    document.getElementById('agentForm').reset();
    document.getElementById('agentModal').classList.add('active');
}

function editAgent(id) {
    const agent = agents.find(a => a.id === id);
    if (!agent) return;
    
    document.getElementById('modalTitle').textContent = '编辑 Agent';
    document.getElementById('agentId').value = agent.id;
    document.getElementById('agentName').value = agent.name;
    document.getElementById('agentType').value = agent.type;
    document.getElementById('agentUrl').value = agent.url;
    document.getElementById('agentApiKey').value = agent.api_key || '';
    document.getElementById('agentDescription').value = agent.metadata?.description || '';
    document.getElementById('agentModal').classList.add('active');
}

function closeModal() {
    document.getElementById('agentModal').classList.remove('active');
}

function showCommandModal(agentId) {
    document.getElementById('commandAgentId').value = agentId;
    document.getElementById('commandText').value = '';
    document.getElementById('commandResult').style.display = 'none';
    document.getElementById('commandModal').classList.add('active');
}

function closeCommandModal() {
    document.getElementById('commandModal').classList.remove('active');
}

async function checkAgentHealth(agentId) {
    const result = await checkHealth(agentId);
    if (result) {
        alert(`健康状态: ${result.status}\n响应时间: ${result.response_time_ms?.toFixed(0)}ms\n错误: ${result.error || '无'}`);
    } else {
        alert('健康检查失败');
    }
}

async function refreshAll() {
    await fetchAgents();
    await fetchStats();
}

// ============ Event Handlers ============

document.getElementById('agentForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    
    const id = document.getElementById('agentId').value;
    const agentData = {
        name: document.getElementById('agentName').value,
        type: document.getElementById('agentType').value,
        url: document.getElementById('agentUrl').value,
        api_key: document.getElementById('agentApiKey').value,
        enabled: true,
        metadata: {
            description: document.getElementById('agentDescription').value
        }
    };
    
    let success;
    if (id) {
        success = await updateAgent(id, agentData);
    } else {
        success = await createAgent(agentData);
    }
    
    if (success) {
        closeModal();
    } else {
        alert('操作失败');
    }
});

document.getElementById('commandForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    
    const agentId = document.getElementById('commandAgentId').value;
    const command = document.getElementById('commandText').value;
    const timeout = parseInt(document.getElementById('commandTimeout').value);
    
    const resultDiv = document.getElementById('commandResult');
    const output = document.getElementById('commandOutput');
    
    try {
        const result = await sendCommand(agentId, command, timeout);
        output.textContent = JSON.stringify(result, null, 2);
        resultDiv.style.display = 'block';
    } catch (err) {
        output.textContent = 'Error: ' + err.message;
        resultDiv.style.display = 'block';
    }
});

// ============ Initialization ============

async function init() {
    await fetchAgents();
    await fetchStats();
    
    // 定时刷新
    setInterval(async () => {
        await fetchAgents();
        await fetchStats();
    }, 10000);
}

init();
