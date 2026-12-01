---
kind: panorama
scope: callchain-panorama
status: draft
origin: generated
source_paths: [server/main.py, server/monitor.py, server/registry.py, agent/client.py, web/app.js]
symbols: [create_agent, send_command, get_all_health, _monitor_loop, check_agent, register, update_status]
upstream: [INDEX.md]
downstream: [integrations/topology-and-mapping.md, contracts/error-codes.md]
---

# 主干调用链全景

提炼贯穿全仓的三条主干链：同步注册写盘链（CC-01）、定时/按需探活链（CC-02）、命令透传链（CC-03）。三条链共享同一 `AgentRegistry` 实例；跨进程桥接只有 `httpx` 一项。

## 1. 主干链路索引

| 链路 ID | 链路名称 | 模式 | 起点符号（`路径:行号`） | 终点落点（存储 / 下游 / 产物） | 对应业务页 |
|---|---|---|---|---|---|
| `CC-01` | 注册写盘链 | 同步请求 | `create_agent`（`server/main.py:84`） | `config.yaml` 整文件覆盖 | [WF-01](../business/wf-agent-registration.md) |
| `CC-02` | 健康探活链 | 守护协程 + 同步请求 | `_monitor_loop`（`server/monitor.py:80`）、`get_all_health`（`server/main.py:127`） | `AgentRegistry.agents` 内存状态 | [WF-02](../business/wf-health-monitoring.md) |
| `CC-03` | 命令透传链 | 同步请求 | `send_command`（`server/main.py:135`） | 外部 Agent `/execute` + `CommandResponse` | [WF-03](../business/wf-command-dispatch.md) |

---

## 2. 符号级条件调用树（Hop-by-Hop Symbolic Traces）

### `CC-01`：注册写盘链

```text
POST /api/agents -> server/main.py:84 create_agent(agent_data: AgentCreate)
  ├─ [schema guard] server/models.py:28-40 AgentCreate: name/url 必填 -> 非法 422
  ├─ server/registry.py:61 register(agent_data)
  │    ├─ server/registry.py:64 id = str(uuid4())[:8]
  │    ├─ server/registry.py:63-72 Agent(status=UNKNOWN)
  │    ├─ server/registry.py:73 self.agents[id] = agent
  │    └─ server/registry.py:74 _save_config()
  │         ├─ server/registry.py:44-55 构造 agents[] 列表（type -> .value）
  │         └─ server/registry.py:58-59 open(config.yaml,'w') + yaml.dump 整文件覆盖
  └─ [return] 200 Agent

CLI 变体：agent/client.py:128 register() -> POST /api/agents
  └─ agent/client.py:54 self.agent_id = response.json()['id']（无 KeyError 保护）
```

### `CC-02`：健康探活链

```text
Trigger: server/main.py:60 monitor.start() / GET /api/health / GET /api/agents/{id}/health
  └─ server/monitor.py:80 _monitor_loop()
       └─ server/monitor.py:84 check_all()
            ├─ server/monitor.py:64 for agent in registry.list()
            │    ├─ [if enabled] server/monitor.py:66 check_agent(agent)
            │    │    ├─ server/monitor.py:29 GET {agent.url}/health (timeout=10s)
            │    │    ├─ [200] server/monitor.py:32 ONLINE
            │    │    ├─ [非200] server/monitor.py:35 ERROR, error="HTTP {code}"
            │    │    ├─ [TimeoutException] server/monitor.py:39 OFFLINE
            │    │    ├─ [ConnectError] server/monitor.py:42 OFFLINE
            │    │    ├─ [other] server/monitor.py:45 ERROR
            │    │    ├─ server/monitor.py:51 registry.update_status(id, status, error)
            │    │    │    └─ server/registry.py:112-115 写 status/last_heartbeat/error_message + 计数+1（不写盘）
            │    │    └─ server/monitor.py:53-59 HealthStatus
            │    └─ [else] server/monitor.py:68 create_task(_disabled_agent) -> OFFLINE
            └─ server/monitor.py:70 gather -> List[HealthStatus]
       └─ server/monitor.py:88 sleep(interval=30)
```

### `CC-03`：命令透传链

```text
POST /api/agents/{id}/command -> server/main.py:135 send_command(agent_id, command)
  ├─ server/main.py:138 registry.get(agent_id)
  │    └─ [not found] server/main.py:140 raise HTTPException(404)
  ├─ server/main.py:142 command_id = uuid4()[:8]
  ├─ server/main.py:145 AsyncClient(timeout=command.timeout)
  ├─ server/main.py:146-149 POST {agent.url}/execute json={"command": command.command}
  │    ├─ [200] server/main.py:152 result = response.json() -> 153-158 success
  │    ├─ [非200] server/main.py:160-165 error + "HTTP {code}"
  │    ├─ [TimeoutException] server/main.py:167-173 status="timeout"
  │    └─ [other] server/main.py:174-180 status="error" + str(e)
  └─ [return] HTTP 200 CommandResponse（所有分支）
```

---

## 3. 跨线程 / 队列 / 子进程 / 协议桥接表（Static-Jump Bridges）

静态搜索在任务投递与守护循环处会断链；下表显式连接投递点与消费入口：

| 投递方符号（`路径:行号`） | 桥接机制（Thread / Queue / Subprocess / 动态路由表） | 实际接收执行入口（`路径:行号`） | 载荷结构 |
|---|---|---|---|
| `server/main.py:60 monitor.start()` | `asyncio.create_task` | `server/monitor.py:80 _monitor_loop()` | 无载荷，读取 `self.interval`/`self.timeout` |
| `server/monitor.py:68 create_task(_disabled_agent)` | `asyncio.create_task` | `server/monitor.py:72 _disabled_agent(agent_id)` | `agent_id`（`str`） |
| `agent/client.py:132 create_task(_heartbeat_loop)` | `asyncio.create_task` | `agent/client.py:113 _heartbeat_loop()` | 无载荷，读取 `self.agent_id` |
| `agent/client.py:83 GET /api/agents/{id}/health` | HTTP 协议桥接 | `server/main.py:118 get_agent_health` → `server/monitor.py:102 get_health` | 路径参数 `agent_id` |
| `server/main.py:146 POST {agent.url}/execute` | HTTP 协议桥接 | 外部 Agent 服务（**本仓未包含服务端实现**；存根 `agent/client.py:101-111` 未挂载） | `{"command": str}` |

---

## 4. 共变耦合与修改清单（Agent Co-Change Playbook）

1. 改动任一链路的入口：同步 `server/main.py` 路由 → `server/models.py` Schema → [入向接口契约全集](../contracts/api-reference.md) → 前端 `web/app.js`。
2. 改动守护协程调度：同步 `config.yaml:20-21`、`server/main.py:57-58`、[配置手册](../contracts/configuration.md)；无热加载。
3. 改动跨进程 HTTP 字典：同步 [字段映射矩阵](../integrations/topology-and-mapping.md) 与两篇下游契约页。
4. **桥接陷阱**：`agent/client.py:101-111` 的 `execute_command` 看似 `CC-03` 的接收端，但没有任何 HTTP Server 挂载它，修改它不会影响命令链实际行为（详见 [高危雷区与历史陷阱](../operations/pitfalls-and-adr.md)）。

错误传播规则见 [错误码字典](../contracts/error-codes.md)；系统分层见 [系统技术架构](system-architecture.md)。
