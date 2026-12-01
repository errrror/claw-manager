---
kind: integration
scope: integrations-overview
status: draft
origin: generated
source_paths: [server/main.py, server/monitor.py, agent/client.py, server/registry.py]
symbols: [send_command, check_agent, register, send_heartbeat, report_status, AgentRegistry]
upstream: [INDEX.md, overview/system-architecture.md]
downstream: [integrations/topology-and-mapping.md, integrations/downstream/agent-executor.md]
---

# 上下游集成与调用拓扑总览

本仓有两个独立部署进程：管理端 FastAPI 服务与被管端 `AgentClient`。二者互为上下游：管理端出向调用 Agent 的 `/health`、`/execute`；客户端出向调用管理端的注册、探活触发与状态回写接口。全部出向均基于 `httpx.AsyncClient`，无统一 BaseAdapter。

## 1. 上下游调用拓扑图（Inbound ↔ Internal ↔ Outbound）

```mermaid
graph LR
    subgraph inbound ["上游触发源"]
        UI["web/app.js 原生前端"]
        CLI["agent/client.py CLI"]
        Timer["HealthMonitor 守护协程"]
    end
    subgraph internal ["本仓编排与业务封装层"]
        API["server/main.py FastAPI"]
        Reg["server/registry.py AgentRegistry"]
        Mon["server/monitor.py HealthMonitor"]
    end
    subgraph outbound ["外部下游系统"]
        Exec["agent-executor /health 与 /execute"]
        Mgr["manager-api /api/agents 与 /health"]
    end

    UI --> API
    CLI --> Mgr
    Timer --> Mon
    API --> Reg
    API --> Mon
    Mon --> Exec
    API --> Exec
    Reg --> Mgr
```

## 2. 仓内组件「上游有谁 ↔ 下游调谁」双向速查表

| 本仓组件 / 模块 | 源码路径 | 直接上游调用方（`路径:行号`） | 调用的仓内下游模块 | 调用的外部下游封装 | 组件架构页 |
|---|---|---|---|---|---|
| FastAPI 路由层 | `server/main.py` | `web/app.js:9-82`、`agent/client.py:41,83,95`、任意 HTTP 客户端 | `AgentRegistry`、`HealthMonitor` | [agent-executor](downstream/agent-executor.md) | [API 服务](../architecture/api-service.md) |
| 注册表与持久化 | `server/registry.py` | `server/main.py:81,87,93,102,111,138,188`、`server/monitor.py:51,104` | `server/models.py` | 无（文件 YAML 写入） | [数据与底座](../architecture/data-and-adapter.md) |
| 健康巡检协程 | `server/monitor.py` | `server/main.py:60,121,130`、`server/monitor.py:84` | `AgentRegistry`、`server/models.py` | [agent-executor](downstream/agent-executor.md) | [异步 Worker](../architecture/async-job-worker.md) |
| 被管端 CLI | `agent/client.py` | `agent/client.py:169` 入口 | 无 | [manager-api](downstream/manager-api.md) | [前端与 CLI](../architecture/ui-and-cli.md) |

## 3. 外部下游依赖系统全量清单（Downstream Registry）

| 下游系统名 | 承担业务职责 | 协议与成功码判定 | 底层传输基类（`路径:行号`） | 本仓业务封装文件（组装参数层） | 封装方法数 | 超时 / 重试配置 | 出向字典契约专页 |
|---|---|---|---|---|---|---|---|
| `agent-executor` | 被管节点健康探活与命令执行 | HTTP JSON；`status_code == 200` 为成功 | `httpx.AsyncClient`（`server/monitor.py:27`、`server/main.py:145`） | `server/monitor.py`（`check_agent`）、`server/main.py`（`send_command`） | 2 | 探活 10s（`config.yaml:21`）、命令 60s（`server/models.py:76`）；均无重试 | [agent-executor](downstream/agent-executor.md) |
| `manager-api` | Agent 注册、探活触发、状态回写 | HTTP JSON；仅 `register` 检查 200，其余忽略响应 | `httpx.AsyncClient`（`agent/client.py:39,82,93`） | `agent/client.py`（`register`、`send_heartbeat`、`report_status`） | 3（2 个已挂载） | 三处均硬编码 10s；无重试 | [manager-api](downstream/manager-api.md) |

- **传输底座与业务封装的区分**：`httpx.AsyncClient` 只负责收发；真正组装请求字典的是 `check_agent`（无请求体）、`send_command`（`json={"command": ...}`，`server/main.py:148`）、`register`（六键字典 + 六键 metadata，`agent/client.py:42-49`）、`report_status`（`metadata.status/message`，`agent/client.py:96`）。**严禁只看传输底座而漏掉这些业务字典层**。
- **无外部网络依赖的边界**：本仓无数据库、无 MQ、无 RPC、无 SDK 集成；`psutil`/`platform` 为本地系统信息采集，不产生网络调用。

## 4. 字段映射与共变入口

- 入向 DTO → 出向字典的逐字段变形见 [上下游参数组装与字段映射矩阵](topology-and-mapping.md)。
- 下游错误码翻译见 [错误码字典](../contracts/error-codes.md) 第 3 节。
- 跨仓依赖矩阵：单仓模式，无 `repo_deps`；外部黑盒边界见 [认知边界声明](../operations/boundary.md)。

仓内模块依赖边见 [模块依赖矩阵](../architecture/module-dep-matrix.md)。
