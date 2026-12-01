---
kind: downstream-contract
scope: agent-executor
status: draft
origin: generated
source_paths: [server/main.py, server/monitor.py, server/models.py, config.yaml, agent/client.py]
symbols: [check_agent, send_command, HealthMonitor, HealthStatus, CommandResponse, AgentStatus]
upstream: [integrations/index.md, integrations/topology-and-mapping.md]
downstream: []
---

# 下游出向接口契约：`agent-executor`（被管 Agent 服务）

`agent-executor` 指注册档案中 `agent.url` 指向的被管节点 HTTP 服务（示例配置为 `http://localhost:3000`，`config.yaml:11`）。本仓只有**出向调用封装**，其 `/health` 与 `/execute` 的真实服务端实现是外部黑盒；唯一相关存根是未挂载的 `AgentClient.execute_command`（`agent/client.py:101-111`）。

## 1. 封装定位与连接契约

| 契约项 | 精确值 / 规则 | 源码锚点 |
|---|---|---|
| 本仓业务封装文件 | `server/monitor.py`（探活封装）与 `server/main.py`（命令封装） | `server/monitor.py:22-59`、`server/main.py:135-180` |
| 底层传输基类 | `httpx.AsyncClient`，无自定义 BaseAdapter；每次调用新建客户端并在 `async with` 中关闭 | `server/monitor.py:27`、`server/main.py:145` |
| 端点模板 | `GET {agent.url}/health`、`POST {agent.url}/execute` | `server/monitor.py:29`、`server/main.py:146-149` |
| 超时配置键 | 探活取 `monitoring.timeout_seconds`（默认 `10`）；命令取请求体 `timeout`（默认 `60`），**不读取** `config.yaml` 的 `server` 段 | `server/main.py:54-59`、`server/models.py:76` |
| 公共请求信封 | 探活无请求体、无自定义 Header、无签名；命令仅 `json` 内含 `command` 字符串键。**`Agent.api_key` 从未附加到任何出向请求头**（`server/models.py:33`） | `server/monitor.py:27-29`、`server/main.py:145-149` |
| 下游成功判定条件 | 探活 `response.status_code == 200`；命令 `response.status_code == 200` | `server/monitor.py:31`、`server/main.py:151` |
| 连接地址来源 | `Agent.url`，由 `AgentRegistry.register` 接收前端入参或由 `config.yaml` 的 `agents[].url` 载入，无协议白名单校验 | `server/registry.py:33`、`server/models.py:32` |

---

## 2. 本仓上游调用方反查表（Who Calls This Wrapper）

| 本仓封装方法 | 上游调用模块与函数 | 所属业务流 / 接口 | 调用点锚点 |
|---|---|---|---|
| `HealthMonitor.check_agent` | `GET /api/health` → `get_all_health`；`GET /api/agents/{id}/health` → `get_agent_health`；守护协程 `_monitor_loop` | [健康巡检状态机](../../business/wf-health-monitoring.md) | `server/main.py:130`、`server/main.py:121`、`server/monitor.py:84` |
| `send_command` | `POST /api/agents/{id}/command` → `send_command` | [命令下发同步链](../../business/wf-command-dispatch.md) | `server/main.py:135-180` |

---

## 3. 封装方法总清单

| 序号 | 封装函数签名 | 下游目标 | 读写类型 | 幂等 / 重试 / 超时 | 定义锚点 |
|---|---|---|---|---|---|
| 1 | `check_agent(agent: Agent) -> HealthStatus` | `GET {agent.url}/health` | 读 | 无重试；超时 `monitoring.timeout_seconds`（默认 10s） | `server/monitor.py:22-59` |
| 2 | `send_command(agent_id: str, command: CommandRequest) -> CommandResponse` | `POST {agent.url}/execute` | 写 | 无重试；超时取 `command.timeout`（默认 60s）；`async_execute` 被忽略 | `server/main.py:135-180` |

---

## 4. 逐方法请求字典与响应解包契约（Full Dict Schemas）

### 4.1 `check_agent` → `GET {agent.url}/health`（`server/monitor.py:22-59`）

#### A. 发往下游的组装字典表（Outbound Payload Dict）

| 下游字典键路径 | 类型 | 必填条件 | 默认值 / 固定值 | 值来源与转换逻辑 | 组装行号 |
|---|---|---|---|---|---|
| `url` 路径前缀 | `str` | 必填 | `Agent.url` | 由注册入参或 `config.yaml` 载入，**未做 `rstrip('/')` 归一**，末尾斜杠会产生 `//health` | `server/monitor.py:29` |
| 请求体 | — | 不适用 | 无 | `client.get` 不传 `json`/`params`/`headers` | `server/monitor.py:29` |
| 客户端超时 | `float \| int` | 必填 | `self.timeout` | `HealthMonitor.__init__` 接收 `monitoring.timeout_seconds`，缺省 10 | `server/monitor.py:27`、`server/main.py:57-58` |

#### B. 下游返回字典与解包规则表（Response Unpacking）

| 下游返回键路径 | 类型 | 本仓提取、判空兜底与转换规则 | 解包行号 |
|---|---|---|---|
| `response.status_code` | `int` | `== 200` → `AgentStatus.ONLINE`、`error=None`；`!= 200` → `AgentStatus.ERROR`、`error="HTTP " + str(code)` | `server/monitor.py:31-36` |
| `response.json()` | — | **完全不解包**：探活不读取响应体，仅看状态码 | `server/monitor.py:29-36` |

#### C. 下游错误码拦截与翻译

| 下游错误码 / 条件 | 下游语义 | 本仓转换后的异常 / 错误码 / 兜底返回值 | 代码行号 |
|---|---|---|---|
| `httpx.TimeoutException` | 连接或读取超时 | `AgentStatus.OFFLINE`，`error="Connection timeout"` | `server/monitor.py:38-40` |
| `httpx.ConnectError` | 连接失败 | `AgentStatus.OFFLINE`，`error="Connection failed"` | `server/monitor.py:41-43` |
| 其他 `Exception` | 未知异常 | `AgentStatus.ERROR`，`error=str(e)` | `server/monitor.py:44-46` |
| 非 200 状态码 | 下游不可用 | `AgentStatus.ERROR`，`error="HTTP {code}"` | `server/monitor.py:34-36` |

### 4.2 `send_command` → `POST {agent.url}/execute`（`server/main.py:135-180`）

#### A. 发往下游的组装字典表（Outbound Payload Dict）

```json
{
  "command": "字符串命令原文，来自 CommandRequest.command"
}
```

| 下游字典键路径 | 类型 | 必填条件 | 默认值 / 固定值 | 值来源与转换逻辑 | 组装行号 |
|---|---|---|---|---|---|
| `command` | `str` | 必填 | 无 | `command.command` 原样透传，无转义、无长度限制 | `server/main.py:148` |
| `url` 路径 | `str` | 必填 | `agent.url` | `registry.get(agent_id)` 命中的 `Agent.url` 直接拼接 | `server/main.py:138`、`server/main.py:147` |
| 客户端超时 | `int` | 必填 | `command.timeout` | Pydantic 默认 60，前端传 `parseInt(commandTimeout)`（`web/app.js:240`） | `server/main.py:145`、`server/models.py:76` |
| 请求头 | — | 无 | 无 | `httpx` 自动设置 `application/json`；不注入 `api_key`、不注入租户/请求 ID | `server/main.py:145-149` |

#### B. 下游返回字典与解包规则表（Response Unpacking）

| 下游返回键路径 | 类型 | 本仓提取、判空兜底与转换规则 | 解包行号 |
|---|---|---|---|
| `response.status_code` | `int` | `== 200` → `status="success"` 并解包 JSON；`!= 200` → `status="error"`、`error="HTTP {code}"`、`result` 不填 | `server/main.py:151-165` |
| `response.json()` 全量 | `Any` | 整体作为 `CommandResponse.result` 透传，**不提取任何子键、不做结构校验**；下游返回非 JSON 时 `json()` 抛异常落入通用 `except` | `server/main.py:152-157` |

#### C. 下游错误码拦截与翻译

| 下游错误码 / 条件 | 下游语义 | 本仓转换后的异常 / 错误码 / 兜底返回值 | 代码行号 |
|---|---|---|---|
| `httpx.TimeoutException` | 命令执行超时 | `status="timeout"`，`error="Command execution timeout"`，HTTP 仍返回 200 | `server/main.py:167-173` |
| `httpx.ConnectError` | 连接失败 | 落入通用 `Exception`，`status="error"`，`error=str(e)` | `server/main.py:174-180` |
| 非 200 状态码 | 下游拒绝 | `status="error"`，`error="HTTP {code}"` | `server/main.py:159-165` |
| `response.json()` 解析失败 | 非法 JSON | 落入通用 `Exception`，`status="error"`，`error=str(e)` | `server/main.py:174-180` |

---

## 5. 共变耦合与修改清单（Co-Change Playbook）

- **给 `/execute` 新增入参键**：改 `send_command` 的 `json` 字典（`server/main.py:148`）→ 同步 `CommandRequest` 模型（`server/models.py:73-77`）→ 前端提交体（`web/app.js:64-69`、`web/app.js:235-240`）→ 更新 [字段映射矩阵](../topology-and-mapping.md)。
- **启用鉴权透传**：需同时在 `check_agent`（`server/monitor.py:27-29`）与 `send_command`（`server/main.py:145-149`）注入 `api_key`，并确认外部 Agent 接受该 Header；当前两者均不使用密钥。
- **URL 归一**：`AgentClient.__init__` 对 `server_url` 做了 `rstrip('/')`（`agent/client.py:27`），但 `Agent.url` 没有；新增地址校验应落在 `AgentRegistry.register` 或 `Agent` 模型校验器。
- **特殊协议陷阱**：下游返回非 200 时命令接口仍以 HTTP 200 返回 `CommandResponse`，前端只用 `response.ok` 判断会误判成功，须读取响应体 `status` 字段（`web/app.js:70-73`）。

边界声明见 [认知边界与外部黑盒声明](../../operations/boundary.md)；错误码全表见 [错误码、异常传播与降级标识字典](../../contracts/error-codes.md)。
