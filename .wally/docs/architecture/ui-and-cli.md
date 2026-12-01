---
kind: component
scope: web-and-agent-cli
status: draft
origin: generated
source_paths: [web/index.html, web/app.js, agent/client.py, server/main.py]
symbols: [fetchAgents, renderAgents, updateStats, sendCommand, init, main, AgentClient, showAddModal, showCommandModal]
upstream: [INDEX.md]
downstream: [contracts/api-reference.md, integrations/downstream/manager-api.md]
---

# `web-and-agent-cli`（前端视图 / CLI 交互组件）

两类交互入口：无构建步骤的原生 HTML/JS 单页（`web/index.html` + `web/app.js`），和被管端 `python -m agent.client` 风格的 argparse CLI（`agent/client.py:141-170`）。前者通过 `fetch('/api/...')` 调用管理端，后者通过 `httpx` 调用同一组 API。

## 1. 路由视图 / 子命令分发表

| Hash 路由 / URL / CLI 命令 | 挂载容器或入口函数 | 源码锚点（`路径:行号`） | 核心交互闭环 | 历史兼容/未挂载备注 |
|---|---|---|---|---|
| `GET /` | `root` → `web/index.html` | `server/main.py:201-204` | 统计卡 + Agent 卡片网格 + 两个模态框 | — |
| `GET /style.css` | `styles` → `web/style.css` | `server/main.py:207-210`、`web/index.html:7` | 样式加载 | **目标文件不在仓库**，请求将 500 |
| `GET /app.js` | `script` → `web/app.js` | `server/main.py:213-216`、`web/index.html:119` | 脚本加载 | — |
| `python agent/client.py --name ...` | `main` → `AgentClient.start` | `agent/client.py:141-170`、`agent/client.py:123-132` | 注册 → 心跳循环 → `KeyboardInterrupt` 停止 | `--name` 必填；`--server` 默认 `http://localhost:8080` |
| `AgentClient.report_status` | 无入口挂载 | `agent/client.py:87-99` | 设计上用于状态回写 | **未挂载**：CLI 不调用，也无 HTTP 路由暴露 |
| `AgentClient.execute_command` | 无入口挂载 | `agent/client.py:101-111` | 设计上作为 `/execute` 处理函数 | **未挂载且为模拟响应**：返回 `Executed: ...`，无真实执行逻辑、无 HTTP Server |

## 2. 状态容器与动作委托机制

- **模块核心状态变量**：`API_BASE`（`web/app.js:3`）、`agents`（`web/app.js:4`）、`stats`（`web/app.js:5`）；CLI 侧为 `AgentClient.agent_id`、`_running`、`_task`（`agent/client.py:32-34`）。
- **事件绑定与动作表**：无 `data-act` 委托；前端直接 `document.getElementById(...).addEventListener('submit', ...)` 绑定两个表单（`web/app.js:206-233`、`web/app.js:235-253`），卡片按钮通过内联 `onclick` 调用全局函数（`web/app.js:127-130`）。
- **跨模块跳转通信协议**：无 hash 路由、无跨页跳转；CLI 通过 `WallyOpenChatLaunch` 之类的注入机制不存在，唯一跨进程通信是 HTTP。

## 3. 动作 → 后端 API 绑定矩阵

| UI 动作 / CLI 子命令 | 处理函数（`路径:行号`） | 调用的后端接口 | 异步反馈机制 |
|---|---|---|---|
| 加载列表 | `fetchAgents`（`web/app.js:9-15`） | `GET /api/agents` | 10 秒轮询刷新（`web/app.js:262-265`） |
| 加载统计 | `fetchStats`（`web/app.js:17-23`） | `GET /api/stats` | 同上 |
| 添加 Agent | `createAgent`（`web/app.js:25-37`） | `POST /api/agents` | `response.ok` 判定后重拉列表与统计 |
| 编辑 Agent | `updateAgent`（`web/app.js:39-50`） | `PUT /api/agents/{id}` | 成功后重拉列表 |
| 删除 Agent | `deleteAgent`（`web/app.js:52-62`） | `DELETE /api/agents/{id}` | `confirm` 确认后重拉列表与统计 |
| 发送命令 | `sendCommand`（`web/app.js:64-74`） | `POST /api/agents/{id}/command` | 表单提交后把 `JSON.stringify(result)` 写入 `pre#commandOutput`（`web/app.js:245-252`）；只看 `response.ok`，**业务失败仍显示** |
| 健康检查 | `checkHealth`（`web/app.js:76-82`） | `GET /api/agents/{id}/health` | `alert` 展示 `status`/`response_time_ms`/`error`（`web/app.js:190-197`） |
| CLI 注册 | `AgentClient.register`（`agent/client.py:36-63`） | `POST /api/agents` | 解析 `data['id']` 写入 `self.agent_id`；失败仅打印 |
| CLI 心跳 | `AgentClient.send_heartbeat`（`agent/client.py:76-85`） | `GET /api/agents/{id}/health` | 无响应解析，`--interval` 周期发送 |

## 4. 状态枚举展示映射

| 后端字面量 | 前端文案 | 展示位置 |
|---|---|---|
| `online` / `offline` / `busy` / `error` / `unknown` | 在线 / 离线 / 忙碌 / 错误 / 未知 | `getStatusText`（`web/app.js:136-145`），状态徽章 class 直接用后端值（`web/app.js:117`） |
| `AgentType` 四值 | OpenClaw / Claude Code / Claw Code / Custom | 下拉选项 `web/index.html:66-71` |

## 5. 共变耦合与修改清单（Agent Co-Change Playbook）

1. 在 DOM 壳层新增挂载点或按钮：`web/index.html:39-42` 的 `.actions` 区或 `:58-89` 的 `agentForm`。
2. 在脚本注册处理函数并对接 API：`web/app.js` 的 API Functions 区（`:9-82`）与 Event Handlers 区（`:206-253`）。
3. **静态缓存破坏提醒**：`web/index.html:7` 与 `:119` 直接引用 `/style.css`、`/app.js`，无 `?v=` 版本号；修改静态资源后需强制刷新浏览器缓存。同时 `/style.css` 文件缺失，应补文件而非仅改引用。
4. 修改 CLI 参数：同步 `agent/client.py:142-147` 的 argparse 定义与 [配置手册](../contracts/configuration.md) 的客户端参数表。
5. **业务失败判定**：命令接口业务失败仍返回 HTTP 200（`server/main.py:151-180`），前端 `response.ok` 恒真；新增调用方必须解析 `status` 字段。

端点全集见 [入向接口契约全集](../contracts/api-reference.md)，CLI 出向字典见 [manager-api 下游契约](../integrations/downstream/manager-api.md)。
