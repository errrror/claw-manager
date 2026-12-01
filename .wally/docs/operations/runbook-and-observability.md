---
kind: operations
scope: runbook-and-observability
status: draft
origin: generated
source_paths: [server/main.py, server/monitor.py, server/registry.py, agent/client.py, web/app.js, config.yaml]
symbols: [get_stats, get_all_health, check_agent, _monitor_loop, register, update_status]
upstream: [contracts/error-codes.md]
downstream: []
---

# 可观测性信号与故障定位决策树（Agent Runbook）

本仓无日志框架、无审计表、无指标埋点：诊断信号只有三个 HTTP 端点、`config.yaml` 文件与 stdout 的 `print`。所有状态在内存中，进程重启即失去历史。

## 1. 诊断信号读取入口表

| 信号类别 | 接口 / 磁盘文件位置 | 核心诊断字段 | 源码锚点（`路径:行号`） |
|---|---|---|---|
| 系统统计 | `GET /api/stats` | `total_agents`、`online_agents`、`offline_agents`、`error_agents`、`busy_agents`（恒 0）、`uptime_seconds` | `server/main.py:185-196`、`server/registry.py:117-129` |
| 全量探活 | `GET /api/health` | `agent_id`、`status`、`response_time_ms`、`error`、`timestamp` | `server/main.py:127-130`、`server/monitor.py:61-70` |
| 单体探活 | `GET /api/agents/{id}/health` | 同上（单个对象） | `server/main.py:118-124`、`server/monitor.py:102-107` |
| Agent 档案与计数 | `GET /api/agents` | `id`、`name`、`url`、`enabled`、`status`、`health_check_count`、`error_message`、`last_heartbeat`、`api_key` | `server/main.py:78-81`、`server/models.py:53-61` |
| 持久化配置 | `config.yaml` | `agents[]`、`monitoring.*` | `config.yaml:1-24` |
| stdout 日志 | 服务端控制台 | `Monitor error: ...`（`server/monitor.py:86`） | `server/monitor.py:85-86` |
| stdout 日志 | 被管端控制台 | `Registered as agent:`、`Registration failed:`、`Registration error:`、`Failed to register, will retry...`、`Heartbeat error:` | `agent/client.py:55`、`58`、`62`、`129`、`85` |

## 2. 症状 → 根因定位与修复决策树

### 症状 A：统计卡显示在线数为 0，但 Agent 已注册

1. 查 `GET /api/agents` 确认记录存在、`enabled=true`（`server/main.py:78-81`、`config.yaml:13`）。
2. 查 `GET /api/health`：若 `error="Connection timeout"` → 下游 `/health` 超过 `monitoring.timeout_seconds`（`config.yaml:21`）；若 `error` 以 `HTTP ` 开头 → 下游返回非 200；若 `error="Agent is disabled"` → `enabled=false`（`server/monitor.py:72-78`）。
3. 查 `Agent.url` 是否可达：`url` 由注册入参写入且无格式校验（`server/models.py:32`）；CLI 注册恒上报 `http://localhost:3000`（`agent/client.py:45`），与被管端实际监听地址无关。
4. 注意 `status` 只在内存态（`server/registry.py:108-115` 不写盘），服务端重启后必为 `UNKNOWN`，需等下一个巡检周期。

### 症状 B：命令接口返回 200 但前端显示失败

1. 检查响应体 `status` 字段而非仅 `response.ok`：`success|error|timeout`（`server/main.py:153-179`）。前端 `web/app.js:70-73` 只看 `ok`，会把 `status="error"` 当成成功。
2. `status="timeout"` → 调大 `CommandRequest.timeout`（默认 60，`server/models.py:76`；前端上限 300，`web/index.html:105`）。
3. `error="HTTP {code}"` → 外部 Agent `/execute` 拒绝，查下游服务。
4. `error=str(e)` → 常见为 `response.json()` 解析失败（下游返回非 JSON，`server/main.py:152`）。

### 症状 C：被管端 CLI 启动后没有心跳

1. 看控制台是否输出 `Registered as agent:`（`agent/client.py:55`）；若无，注册失败。
2. `Registration failed: 422` → 检查 `--name` 是否提供、`--type` 是否为四值枚举之一（`agent/client.py:144-145`、`server/models.py:20-25`）。
3. `Failed to register, will retry...`（`agent/client.py:129`）→ **文案误导：实际不重试**，`agent_id` 为空导致 `send_heartbeat` 直接返回（`agent/client.py:78-79`）。
4. `Heartbeat error:` → 管理端不可达或 `--server` 错误（默认 `http://localhost:8080`，`agent/client.py:143`）。

### 症状 D：`config.yaml` 改动后行为未变

1. `server.host`/`server.port`/`server.debug`/`logging.level` 配置了但**无读取点**（`config.yaml:2-4,24`）；监听地址由 `server/main.py:223` 硬编码。
2. `monitoring.enabled=false` 不生效，`lifespan` 无条件启动巡检（`server/main.py:54-60`）。
3. `monitoring.interval_seconds`/`timeout_seconds` 只在启动时读取（`server/main.py:57-58`），改后需重启。
4. 运行期 `status`/`health_check_count` 从不写入 `config.yaml`（`server/registry.py:44-55`），不要据此判断探活是否发生。

### 症状 E：页面样式缺失或脚本未更新

1. `web/index.html:7` 引用 `/style.css`，但仓库中无 `web/style.css` 文件，路由 `server/main.py:207-210` 会尝试返回不存在的文件。
2. `web/index.html:119` 引用 `/app.js` 无版本号参数，浏览器可能缓存旧脚本，需强制刷新。

## 3. 高频症状速查表

| 症状 | 第一诊断接口 | 最常见根因 | 首选修复动作 |
|---|---|---|---|
| 在线数为 0 | `GET /api/health` | `Agent.url` 不可达或 `enabled=false` | 核对 `config.yaml:11,13` 与下游服务 |
| 命令 200 但显示失败 | 响应体 `status` | 前端只看 `response.ok` | 读取 `status`/`error`（`web/app.js:70-73`） |
| CLI 无心跳 | 客户端 stdout | 注册失败导致 `agent_id` 为空 | 检查 `--name`/`--server`（`agent/client.py:143-144`） |
| 改配置无效果 | `config.yaml` | 键未读取或需重启 | 参见症状 D 与 [配置手册](../contracts/configuration.md) |
| 页面无样式 | `GET /style.css` | `web/style.css` 缺失 | 补文件（`web/index.html:7`） |

## 4. 共变耦合与修改清单（Agent Co-Change Playbook）

1. 新增诊断信号：改对应 handler 或 `check_agent` → 同步本页第 1 节与 [入向接口契约全集](../contracts/api-reference.md)。
2. 修改错误字符串：同步 [错误码字典](../contracts/error-codes.md) 与本页决策树；前端展示映射见 `web/app.js:136-145`。
3. 引入日志框架：当前全靠 `print`（`server/monitor.py:86`、`agent/client.py:55/58/62/85/99/129`），`config.yaml:24` 的 `logging.level` 无实现，新增日志需补齐配置读取。
4. **无历史数据**：状态只在内存，排障时必须在故障发生当下采集 `GET /api/health` 与 `GET /api/stats`，事后无法回溯。

构建验证入口见 [构建启动与单测验证手册](dev-and-test.md)；错误全表见 [错误码字典](../contracts/error-codes.md)。
