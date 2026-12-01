---
kind: workflow
scope: business-index
status: draft
origin: generated
source_paths: [server/main.py, server/monitor.py, agent/client.py, server/registry.py]
symbols: [create_agent, send_command, check_all, register, send_heartbeat, _monitor_loop]
upstream: [INDEX.md, overview/business-architecture.md]
downstream: [business/domain-models/index.md, contracts/api-reference.md]
---

# 业务能力与核心流程总清单

本仓是单业务域系统：围绕「Agent 注册档案 → 周期探活 → 命令下发」形成三条端到端流程。全部流程共享同一 `AgentRegistry` 实例与同一组 Pydantic 模型，无工作流引擎、无状态机框架、无持久化任务队列。

## 1. 全量业务流程路由总表（Complete Workflow Inventory）

| 流程 ID | 业务域 | 流程名称 | 触发入口（`路径:行号`） | 串联模块与外部下游链 | 变更的核心实体/状态 | 专页路径 |
|---|---|---|---|---|---|---|
| `WF-01` | Agent 生命周期 | 注册与心跳闭环 | `POST /api/agents`（`server/main.py:84`）+ CLI `--name`（`agent/client.py:144`） | `web/app.js:25` / `AgentClient.register` → `AgentRegistry.register` → `_save_config` → `_heartbeat_loop` | `Agent`（新建，`status=UNKNOWN`） | [WF-01](wf-agent-registration.md) |
| `WF-02` | 可观测性 | 健康巡检状态机 | `GET /api/health`（`server/main.py:127`）、`GET /api/agents/{id}/health`（`server/main.py:118`）、守护协程 `server/monitor.py:80` | `HealthMonitor.check_all` → `httpx GET {agent.url}/health` → `AgentRegistry.update_status` | `Agent.status` / `last_heartbeat` / `health_check_count`（仅内存） | [WF-02](wf-health-monitoring.md) |
| `WF-03` | 命令通道 | 命令下发同步链 | `POST /api/agents/{id}/command`（`server/main.py:135`） | `AgentRegistry.get` → `httpx POST {agent.url}/execute` → `CommandResponse` | 无持久化变更；`AgentStatus` 不变 | [WF-03](wf-command-dispatch.md) |

## 2. 业务域 ↔ 接口组 ↔ 错误码 ↔ 配置键交叉速查

| 业务域 | 入向接口前缀 | 调用的外部下游封装 | 专属错误码 / 降级标识前缀 | 核心控制配置键 |
|---|---|---|---|---|
| Agent 生命周期 | `/api/agents`（5 个 CRUD 端点，见 [接口全集](../contracts/api-reference.md)） | [manager-api](../integrations/downstream/manager-api.md) | `Agent not found`(404)、`Registration failed`、`Failed to register, will retry...`（见 [错误码字典](../contracts/error-codes.md)） | `agents[]`、`--server`、`--name`（见 [配置手册](../contracts/configuration.md)） |
| 可观测性 | `/api/health`、`/api/agents/{id}/health`、`/api/stats` | [agent-executor](../integrations/downstream/agent-executor.md) | `Connection timeout`、`Connection failed`、`Agent is disabled`、`Monitor error` | `monitoring.interval_seconds`、`monitoring.timeout_seconds` |
| 命令通道 | `/api/agents/{id}/command` | [agent-executor](../integrations/downstream/agent-executor.md) | `Command execution timeout`、`HTTP {code}`、`str(e)` | `CommandRequest.timeout`、`async_execute`（未生效） |

## 3. 演进活跃度说明

仓库仅 2 次提交：初始实现 `0dc70d8`（2026-04-12，仅修过一次 import 路径）与 SOP 初始化 `044550f`（2026-12-01，未触及业务源码）；注册表 `AgentRegistry`（`server/registry.py:14`）自初始实现后未再改动。近 180 天无业务提交信号，因此三条流程均标注为 `🏛️ 稳定基石`（低频改动、无 fix/revert 热点），不存在 `🔥 持续迭代` 或 `⚠️ 高危脆性热点` 方法级信号；`busy` 状态与 `execute_command` 等存量未挂载代码见 [高危雷区与历史陷阱](../operations/pitfalls-and-adr.md)。

## 4. 共变耦合与修改清单（Agent Co-Change Playbook）

1. 任一流程改字段：先核对 [术语映射表](../overview/glossary.md) → 再改 [领域模型](../business/domain-models/index.md) → 再改 [入向契约](../contracts/api-reference.md) 与 [下游契约](../integrations/downstream/agent-executor.md)。
2. 任一流程改错误语义：同步 [错误码字典](../contracts/error-codes.md) 与 [排障 Runbook](../operations/runbook-and-observability.md)。
3. 本仓无自动化测试：流程改动后按 [构建启动与单测验证手册](../operations/dev-and-test.md) 手工逐端点冒烟。

核心数据模型见 [领域与数据模型总览](domain-models/index.md)；主干调用链见 [主干调用链全景](../overview/callchain-panorama.md)。
