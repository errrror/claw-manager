---
kind: panorama
scope: business-architecture
status: draft
origin: generated
source_paths: [server/main.py, server/monitor.py, server/registry.py, agent/client.py, web/app.js]
symbols: [create_agent, get_all_health, send_command, AgentClient, HealthMonitor]
upstream: [INDEX.md]
downstream: [business/index.md, business/domain-models/index.md]
---

# 业务架构全景

本仓面向两类角色：运维人员通过原生 Web 页面（轮询见 `web/app.js:262`）管理 Agent 档案、查看健康统计、下发命令；被管机器上的 `AgentClient` 进程通过 CLI 完成注册与心跳。端到端业务闭环只有一条主线：**注册档案 → 周期探活 → 命令下发**，全部在一个业务域内完成，无跨仓协作。

## 1. 角色触发源与业务域拓扑

```mermaid
graph LR
    subgraph triggers ["触发源 (Actors & Triggers)"]
        User["运维人员 / Web 前端"]
        Agent["被管端 AgentClient CLI"]
        Timer["HealthMonitor 守护协程"]
    end
    subgraph domains ["业务能力域"]
        D1["DOM-01 Agent 生命周期"]
        D2["DOM-02 可观测性"]
        D3["DOM-03 命令通道"]
    end
    subgraph comps ["支撑组件与下游"]
        C1["AgentRegistry 注册表"]
        C2["HealthMonitor 巡检"]
        C3["agent-executor 外部服务"]
    end

    User --> D1
    User --> D2
    User --> D3
    Agent --> D1
    Timer --> D2
    D1 --> C1
    D2 --> C2
    D2 --> C3
    D3 --> C3
```

## 2. 业务域边界与能力矩阵

| 业务域标识 | 业务域名称 | 核心业务职责 | 核心状态实体 | 归属代码模块 | 核心准入/配额约束 | 关联业务清单 |
|---|---|---|---|---|---|---|
| `DOM-01` | Agent 生命周期 | 注册、查询、更新、删除 Agent 档案并持久化 | `Agent`（`server/models.py:53-61`） | `server/main.py:78-113`、`server/registry.py`、`agent/client.py:36-63` | 无鉴权、无配额；`name`/`url` 必填；ID 不查重 | [业务总表](../business/index.md) |
| `DOM-02` | 可观测性 | 单/全量探活、状态判定、统计聚合 | `HealthStatus`、`SystemStats`（`server/models.py:64-70`、`90-97`） | `server/monitor.py`、`server/main.py:118-130,185-196` | `enabled=false` 跳过网络调用；超时 10s；无重试 | [业务总表](../business/index.md) |
| `DOM-03` | 命令通道 | 把字符串命令转发到 Agent 并包装响应 | `CommandRequest`/`CommandResponse`（`server/models.py:73-87`） | `server/main.py:135-180` | 无权限校验；超时默认 60s；`async_execute` 未生效 | [业务总表](../business/index.md) |

## 3. 全量业务流程主索引（`WF-*`）

| 流程 ID | 流程名称 | 演进活跃度 | 触发入口（路由 / 定时器 / 命令） | 串联组件与下游（按执行序） | 关键状态迁移 | 流程专页 |
|---|---|---|---|---|---|---|
| `WF-01` | Agent 注册与心跳闭环 | `🏛️ 稳定基石` | `POST /api/agents`（`server/main.py:84`）、CLI `--name`（`agent/client.py:144`） | `Web/CLI → FastAPI → AgentRegistry → config.yaml → 心跳循环` | 无 → `UNKNOWN` | [WF-01](../business/wf-agent-registration.md) |
| `WF-02` | 健康巡检状态机 | `🏛️ 稳定基石` | `GET /api/health`（`server/main.py:127`）、守护协程（`server/monitor.py:80`） | `HealthMonitor → agent-executor /health → AgentRegistry.update_status` | `UNKNOWN → ONLINE/OFFLINE/ERROR` | [WF-02](../business/wf-health-monitoring.md) |
| `WF-03` | 命令下发同步链 | `🏛️ 稳定基石` | `POST /api/agents/{id}/command`（`server/main.py:135`） | `Web → FastAPI → agent-executor /execute → CommandResponse` | 无状态变更 | [WF-03](../business/wf-command-dispatch.md) |

> 仓库仅 2 次提交且业务源码近 180 天零改动，故无 `🔥 持续迭代` 或 `⚠️ 高危热点` 流程；长期未挂载的存量代码见 [高危雷区与历史陷阱](../operations/pitfalls-and-adr.md)。

## 4. 全局业务不变量（不可破坏的业务红线）

每条附源码强制校验位置：

1. **状态归属不变量**：`Agent.status` 只能由 `HealthMonitor.check_agent`/`_disabled_agent` 产生并经 `AgentRegistry.update_status` 落地，前端与命令链无权改写（`server/monitor.py:51`、`server/registry.py:108-115`、`server/main.py:135-180`）。
2. **持久化边界不变量**：仅注册/更新/删除触发 `yaml.dump` 整文件覆盖；探活状态与计数绝不写盘（`server/registry.py:58-59`、`server/registry.py:108-115`）。
3. **资源存在性不变量**：所有带 `agent_id` 的端点必须先 `registry.get`/`delete` 判定，未命中统一 404（`server/main.py:93-95`、`102-104`、`111-112`、`122-123`、`138-140`）。
4. **下游成功判定不变量**：探活与命令均以 `status_code == 200` 为唯一成功条件，且业务失败以 200 响应体字段表达，不抛 HTTP 异常（`server/monitor.py:31`、`server/main.py:151-180`）。
5. **配置不变量**：`monitoring.interval_seconds`/`timeout_seconds` 在 `lifespan` 启动时一次性读取，运行中修改 `config.yaml` 不生效（`server/main.py:54-60`）。

流程与接口交叉速查见 [业务能力与核心流程总清单](../business/index.md)；领域术语映射见 [领域术语与代码符号精确映射表](glossary.md)。
