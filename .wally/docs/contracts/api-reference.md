---
kind: api-contract
scope: inbound-api
status: draft
origin: generated
source_paths: [server/main.py, server/models.py, web/app.js, web/index.html]
symbols: [app, list_agents, create_agent, get_agent, update_agent, delete_agent, get_agent_health, get_all_health, send_command, get_stats, root, styles, script]
upstream: [INDEX.md]
downstream: [integrations/topology-and-mapping.md, contracts/error-codes.md]
---

# 入向接口契约全集（Inbound API Reference）

本仓对外暴露 **12 个 FastAPI 路由**（9 个业务 API + 3 个静态资源），全部定义于 `server/main.py`，无 APIRouter 分组、无版本前缀、无中间件、无鉴权依赖、无全局异常处理器。接口总数未超过 20，单页完整展开。

## 1. 公共协议、鉴权与响应包络规范

| 维度 | 精确实现规则 | 源码锚点 |
|---|---|---|
| 认证凭据提取 | **无认证**：未注册任何依赖、中间件或 Header 提取；`api_key` 只作为普通业务字段存储与回显 | `server/main.py:68-73`、`server/main.py:78-216` |
| 租户/资源归属校验 | **无归属校验**：任何调用方均可读取、修改、删除任意 `agent_id` | `server/main.py:90-113` |
| 标准成功与错误包络 | Pydantic `response_model` 直接序列化模型；错误仅两类：显式 `HTTPException(status_code=404, detail="Agent not found")`（`server/main.py:95`、`104`、`112`、`123`、`140`）与 Pydantic 自动 422；命令接口业务失败仍以 HTTP 200 返回 `CommandResponse.status="error"` | `server/main.py:78-196` |
| 服务监听 | `uvicorn.run(app, host="0.0.0.0", port=8080)` 硬编码；`config.yaml` 的 `server.host`/`server.port` **未被读取** | `server/main.py:221-223`、`config.yaml:1-4` |
| 前端调用基线 | `API_BASE = '/api'`；`fetchAgents`/`fetchStats` 每 10 秒轮询一次 | `web/app.js:3`、`web/app.js:262-265` |

---

## 2. 全量入向接口路由总表（Master Inbound Inventory）

| 分组 | 协议 / 方法 | 精确路径 | 鉴权级别 | 执行模式 | Handler 符号与源码锚点 | 下游调用链落点 |
|---|---|---|---|---|---|---|
| Agent | `GET` | `/api/agents` | 无 | 同步 | `list_agents`（`server/main.py:78-81`） | `AgentRegistry.list` |
| Agent | `POST` | `/api/agents` | 无 | 同步 | `create_agent`（`server/main.py:84-87`） | `AgentRegistry.register` → `_save_config` |
| Agent | `GET` | `/api/agents/{agent_id}` | 无 | 同步 | `get_agent`（`server/main.py:90-96`） | `AgentRegistry.get` |
| Agent | `PUT` | `/api/agents/{agent_id}` | 无 | 同步 | `update_agent`（`server/main.py:99-105`） | `AgentRegistry.update` → `_save_config` |
| Agent | `DELETE` | `/api/agents/{agent_id}` | 无 | 同步 | `delete_agent`（`server/main.py:108-113`） | `AgentRegistry.delete` → `_save_config` |
| Health | `GET` | `/api/agents/{agent_id}/health` | 无 | 同步（内部 await 下游探活） | `get_agent_health`（`server/main.py:118-124`） | `HealthMonitor.get_health` → `check_agent` → `GET {agent.url}/health` |
| Health | `GET` | `/api/health` | 无 | 同步（并发扇出） | `get_all_health`（`server/main.py:127-130`） | `HealthMonitor.check_all` → `asyncio.gather` |
| Command | `POST` | `/api/agents/{agent_id}/command` | 无 | 同步阻塞等待下游 | `send_command`（`server/main.py:135-180`） | `POST {agent.url}/execute` |
| Stats | `GET` | `/api/stats` | 无 | 同步 | `get_stats`（`server/main.py:185-196`） | `AgentRegistry.get_stats` |
| Web | `GET` | `/` | 无 | 同步文件返回 | `root`（`server/main.py:201-204`） | `web/index.html` |
| Web | `GET` | `/style.css` | 无 | 同步文件返回 | `styles`（`server/main.py:207-210`） | `web/style.css`（**文件不存在于仓库**） |
| Web | `GET` | `/app.js` | 无 | 同步文件返回 | `script`（`server/main.py:213-216`） | `web/app.js` |

---

## 3. 逐接口入参/出参精确契约（Endpoint Schemas）

### `GET /api/agents` — 列出全部 Agent

- **入口与编排链**：`server/main.py:78` (`list_agents`) → `AgentRegistry.list`（`server/registry.py:81-83`）。
- **入参**：无。
- **出参（200）**：`List[Agent]`，字段字典见 [Agent 实体字段字典](../business/domain-models/agent.md)；`api_key` 明文包含在内。
- **错误分支**：无显式异常；注册表为空时返回 `[]`。

### `POST /api/agents` — 注册 Agent

- **入口与编排链**：`server/main.py:84` (`create_agent`) → `AgentRegistry.register`（`server/registry.py:61-75`）→ `_save_config`（`server/registry.py:41-59`）。
- **入参字典 / Schema**（body，模型 `AgentCreate` 继承 `AgentBase`）：

| 位置 | 字段名 | 类型 | 必填 | 默认值 / 校验约束 | 含义与透传去向 |
|---|---|---|---|---|---|
| `body` | `name` | `str` | 是 | 无长度校验 | 写入 `Agent.name` |
| `body` | `type` | `AgentType` | 否 | `"openclaw"`，枚举四值 | 写入 `Agent.type`，落盘时转 `.value` |
| `body` | `url` | `str` | 是 | 无 URL 格式校验 | 写入 `Agent.url`，后续用于拼接下游地址 |
| `body` | `api_key` | `str` | 否 | `""` | 明文写入 `Agent.api_key` |
| `body` | `enabled` | `bool` | 否 | `true` | 决定巡检是否发真实请求 |
| `body` | `metadata` | `dict` | 否 | `{}` | 任意键值，原样落盘 |

- **出参（200）**：`Agent`，`id` 为 `uuid4()[:8]`，`status` 固定 `UNKNOWN`（`server/registry.py:63-72`）。
- **错误分支**：`422`（Pydantic 校验失败）｜无 404/409，**同名或同 URL 可重复注册**，旧记录不覆盖。

### `GET /api/agents/{agent_id}` — 查询单个 Agent

- **入口与编排链**：`server/main.py:90` (`get_agent`) → `AgentRegistry.get`（`server/registry.py:77-79`）。
- **入参**：`path.agent_id`（`str`，必填，无格式校验）。
- **出参（200）**：`Agent`。
- **错误分支**：未命中 → `404 {"detail": "Agent not found"}`（`server/main.py:95`）。

### `PUT /api/agents/{agent_id}` — 更新 Agent

- **入口与编排链**：`server/main.py:99` (`update_agent`) → `AgentRegistry.update`（`server/registry.py:85-98`）→ `_save_config`。
- **入参**：`path.agent_id`（`str`）；body 为 `AgentUpdate`，六个字段全部 `Optional`，仅显式传入键生效（`model_dump(exclude_unset=True)`，`server/registry.py:91-94`）：`name`、`type`、`url`、`api_key`、`enabled`、`metadata`，定义见 `server/models.py:43-50`。
- **出参（200）**：更新后的 `Agent`，`updated_at` 刷新为 `utcnow`（`server/registry.py:96`）。
- **错误分支**：未命中 → `404`（`server/main.py:104`）。**注意**：`metadata` 是整体替换而非合并，客户端 `report_status` 调用会抹掉系统信息。

### `DELETE /api/agents/{agent_id}` — 删除 Agent

- **入口与编排链**：`server/main.py:108` (`delete_agent`) → `AgentRegistry.delete`（`server/registry.py:100-106`）→ `_save_config`。
- **入参**：`path.agent_id`（`str`）。
- **出参（200）**：`{"message": "Agent deleted"}`（**无 response_model**，返回裸 dict，`server/main.py:113`）。
- **错误分支**：未命中 → `404`（`server/main.py:112`）。

### `GET /api/agents/{agent_id}/health` — 单 Agent 探活

- **入口与编排链**：`server/main.py:118` (`get_agent_health`) → `HealthMonitor.get_health`（`server/monitor.py:102-107`）→ `check_agent`（`server/monitor.py:22-59`）→ `GET {agent.url}/health`。
- **入参**：`path.agent_id`（`str`）。
- **出参（200）**：`HealthStatus`，字段见 [运行期 DTO 字段字典](../business/domain-models/runtime-dtos.md)。
- **副作用**：调用 `AgentRegistry.update_status`（`server/monitor.py:51`），改写内存状态并累加 `health_check_count`，**不写盘**。
- **错误分支**：Agent 不存在 → `404`（`server/main.py:123`）；下游网络异常被 `check_agent` 捕获并转成 `OFFLINE`/`ERROR`，不产生 HTTP 错误。

### `GET /api/health` — 全量探活

- **入口与编排链**：`server/main.py:127` (`get_all_health`) → `HealthMonitor.check_all`（`server/monitor.py:61-70`）→ `asyncio.gather` 并发调用 `check_agent` 或 `_disabled_agent`。
- **入参**：无。
- **出参（200）**：`List[HealthStatus]`；禁用 Agent 返回 `status=OFFLINE`、`error="Agent is disabled"`、`response_time_ms=None`（`server/monitor.py:72-78`）。
- **错误分支**：单个 Agent 异常被内部捕获，不中断 gather；无显式 HTTP 错误。

### `POST /api/agents/{agent_id}/command` — 下发命令

- **入口与编排链**：`server/main.py:135` (`send_command`) → `AgentRegistry.get` → `httpx.AsyncClient.post({agent.url}/execute, json={"command": ...})`。
- **入参**：

| 位置 | 字段名 | 类型 | 必填 | 默认值 / 校验约束 | 含义与透传去向 |
|---|---|---|---|---|---|
| `path` | `agent_id` | `str` | 是 | 无格式校验 | 查注册表定位 `url` |
| `body` | `command` | `str` | 是 | 无长度限制 | 原样发往下游 `/execute` |
| `body` | `timeout` | `int` | 否 | `60` | `httpx.AsyncClient` 超时秒数 |
| `body` | `async_execute` | `bool` | 否 | `false` | **未被读取**，执行恒为同步 |

- **出参（200）**：`CommandResponse`；`status` 取 `success|error|timeout`，`result` 为下游 JSON 原样透传。
- **错误分支**：Agent 不存在 → `404`（`server/main.py:140`）。下游非 200、超时、解析失败均**不抛 HTTP 异常**，以 200 + `status` 字段表达（`server/main.py:151-180`）。

### `GET /api/stats` — 系统统计

- **入口与编排链**：`server/main.py:185` (`get_stats`) → `AgentRegistry.get_stats`（`server/registry.py:117-129`）。
- **入参**：无。
- **出参（200）**：`SystemStats`；`busy_agents` 恒为 0（无写入点）；`uptime_seconds` 自模块导入起算（`server/main.py:31`）。
- **错误分支**：无。

### `GET /` / `GET /style.css` / `GET /app.js` — 静态资源

- **入口**：`server/main.py:201`、`server/main.py:207`、`server/main.py:213`，均以 `FileResponse` 直接返回 `web/` 下文件。
- **入参 / 出参**：无参数；200 返回文件正文，缺失时 FastAPI 抛 500（**`web/style.css` 在仓库中不存在**，入口 `web/index.html:7` 引用它）。
- **错误分支**：无自定义错误映射。

---

## 4. 共变耦合与修改清单（Agent Co-Change Playbook）

1. 新增端点：`server/main.py` 注册路由 → 在 `server/models.py` 定义请求/响应模型 → 同步本页总表与逐接口 Schema → 前端 `web/app.js` 增加 fetch 封装 → 按 [构建启动与单测验证手册](../operations/dev-and-test.md) 冒烟。
2. 修改 `Agent` 入参字段：同步 `web/app.js:210-219` 提交体与 `web/index.html:58-89` 表单。
3. 增加鉴权：当前全端点裸奔（`server/main.py:68-73`），引入依赖须逐一评估 12 个路由及 `web/app.js` 的无凭证 fetch。
4. 错误语义：业务失败用 200 + `status` 字段表达，调用方不可只看 `response.ok`（`web/app.js:70-73`）；调整前先读 [错误码字典](error-codes.md)。

字段映射规则见 [上下游参数组装与字段映射矩阵](../integrations/topology-and-mapping.md)，错误全表见 [错误码、异常传播与降级标识字典](error-codes.md)。
