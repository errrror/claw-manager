---
kind: component
scope: async-health-worker
status: draft
origin: generated
source_paths: [server/monitor.py, server/main.py, agent/client.py, config.yaml]
symbols: [HealthMonitor, check_agent, check_all, _monitor_loop, start, stop, _disabled_agent, AgentClient, _heartbeat_loop, send_heartbeat]
upstream: [architecture/api-service.md, overview/system-architecture.md]
downstream: [integrations/downstream/agent-executor.md, integrations/downstream/manager-api.md]
---

# `async-health-worker`（健康巡检与心跳后台组件）

两条独立的后台协程链：服务端 `HealthMonitor` 以 `asyncio.Task` 周期轮询全部 Agent（`server/monitor.py:80-88`）；被管端 `AgentClient` 以另一条 `asyncio.Task` 周期触发服务端探活路由（`agent/client.py:113-121`）。二者均为纯内存态，进程重启即丢失任务句柄与计数。

## 1. 后台任务类型全集（Job Registry）

| 任务标识（Kind） | 触发源 | 间隔 / 超时阈值（配置键） | 执行主函数（`路径:行号`） | 最终状态/产物落点 |
|---|---|---|---|---|
| 服务端周期巡检 | `HealthMonitor.start`（`server/monitor.py:90-94`）在 `lifespan` 中调用（`server/main.py:60`） | 间隔 `monitoring.interval_seconds`（默认 30s，`config.yaml:20`）；单次超时 `monitoring.timeout_seconds`（默认 10s，`config.yaml:21`） | `_monitor_loop` → `check_all`（`server/monitor.py:80-88`、`61-70`） | `AgentRegistry.agents` 内存状态（`server/registry.py:19`） |
| 按需全量探活 | `GET /api/health`（`server/main.py:127-130`） | 同上超时 | `check_all`（`server/monitor.py:61-70`） | 同上 + `HealthStatus` 列表响应 |
| 按需单体探活 | `GET /api/agents/{id}/health`（`server/main.py:118-124`）、心跳调用 | 同上超时 | `get_health` → `check_agent`（`server/monitor.py:102-107`、`22-59`） | 同上 |
| 被管端心跳上报 | `AgentClient.start`（`agent/client.py:123-132`） | `--interval` 默认 30s（`agent/client.py:147`）；HTTP 固定 10s（`agent/client.py:82`） | `_heartbeat_loop` → `send_heartbeat`（`agent/client.py:113-121`、`76-85`） | 服务端探活状态（间接） |

## 2. 执行流与并发控制调用树

```text
server/main.py:60 monitor.start()
  └─ server/monitor.py:94 asyncio.create_task(_monitor_loop)
       └─ server/monitor.py:82 while self._running:
            ├─ server/monitor.py:84 await check_all()
            │    ├─ server/monitor.py:64 for agent in registry.list():
            │    │    ├─ [if enabled] server/monitor.py:66 check_agent(agent) -> GET {url}/health
            │    │    │    ├─ server/monitor.py:51 registry.update_status(...) 写内存
            │    │    │    └─ server/monitor.py:53 HealthStatus
            │    │    └─ [else] server/monitor.py:68 create_task(_disabled_agent) -> OFFLINE
            │    └─ server/monitor.py:70 asyncio.gather(*tasks) 并发汇聚
            ├─ server/monitor.py:85 except Exception -> print("Monitor error: ...")
            └─ server/monitor.py:88 await asyncio.sleep(self.interval)

agent/client.py:159 await client.start()
  └─ agent/client.py:128 await register() -> 失败仅打印
  └─ agent/client.py:132 asyncio.create_task(_heartbeat_loop)
       └─ agent/client.py:115 while self._running:
            ├─ agent/client.py:117 await send_heartbeat() -> GET /api/agents/{id}/health
            └─ agent/client.py:121 await asyncio.sleep(self.heartbeat_interval)
```

- **互斥与去重**：无锁、无任务去重。`HealthMonitor.start` 用 `_running` 布尔量防重复启动（`server/monitor.py:92-94`）；`stop` 仅置 `False` 并 `cancel()` 任务（`server/monitor.py:96-100`），不等待任务实际退出。
- **并发上限**：`check_all` 对每个启用 Agent 无限制并发（`asyncio.gather`，`server/monitor.py:70`），Agent 数量大时会同时打出等量 HTTP 请求。

## 3. 任务状态机与阶段契约

巡检任务没有显式阶段枚举，只有运行标志与 HTTP 判定状态两层。

```mermaid
stateDiagram-v2
    [*] --> stopped
    stopped --> running: HealthMonitor.start()
    running --> stopped: HealthMonitor.stop() / lifespan 关闭
    running --> probing: check_all() 扇出
    probing --> online: HTTP 200
    probing --> offline: timeout / connect error / disabled
    probing --> error: 非 200 / 其他异常
    online --> probing: 下一轮 interval
    offline --> probing: 下一轮 interval
    error --> probing: 下一轮 interval
```

| 状态存储与轮询机制 | 代码实现细节 | 源码锚点 |
|---|---|---|
| 守护任务句柄 | `self._task: Optional[asyncio.Task]` + `self._running` 布尔量 | `server/monitor.py:19-20`、`server/monitor.py:90-100` |
| Agent 状态与计数 | 内存字典 `AgentRegistry.agents`，`update_status` 改写 `status`/`last_heartbeat`/`error_message` 并自增 `health_check_count` | `server/registry.py:108-115` |
| 增量日志协议 | **无**：`AgentClient` 没有任务日志读取接口；异常仅 `print` 到 stdout | `agent/client.py:85`、`agent/client.py:99`、`server/monitor.py:86` |
| 进程重启影响 | 服务端任务内存态重启即清空；`health_check_count` 与 `last_heartbeat` 不落盘（`server/registry.py:44-55`），重启后归零 | `server/registry.py:44-55`、`server/monitor.py:19-20` |

## 4. 共变耦合与修改清单（Agent Co-Change Playbook）

- **修改巡检间隔/超时**：改 `config.yaml:20-21` → 确认 `lifespan` 读取点（`server/main.py:57-58`）→ 更新 [配置手册](../contracts/configuration.md)；运行中改文件需重启，无热加载。
- **修改判定规则**：改 `check_agent` 的状态分支（`server/monitor.py:31-46`）→ 同步 `AgentStatus` 枚举（`server/models.py:11-17`）→ 前端 `getStatusText`（`web/app.js:136-145`）→ [错误码字典](../contracts/error-codes.md) 的翻译矩阵。
- **修改心跳周期**：改 `agent/client.py:147` 默认值或 `--interval` 传参 → 同步 [manager-api 下游契约](../integrations/downstream/manager-api.md)。
- **单测隔离铁律**：本仓无测试目录；新增测试若要启动服务端，需避免 `lifespan` 自动拉起守护协程，否则后台任务会竞争临时 `config.yaml`（当前无环境变量开关可关闭巡检，`config.yaml:19` 的 `monitoring.enabled` 未被读取）。
- **必查陷阱**：`monitoring.enabled=false` 不会停止巡检（`server/main.py:54-60` 无该判断），只能改代码或停进程。

主干链路时序见 [主干调用链全景](../overview/callchain-panorama.md)，下游请求字典见 [agent-executor 契约](../integrations/downstream/agent-executor.md)。
