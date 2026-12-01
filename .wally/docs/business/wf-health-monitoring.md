---
kind: workflow
scope: WF-02
status: draft
origin: generated
source_paths: [server/monitor.py, server/main.py, server/registry.py, server/models.py, config.yaml]
symbols: [HealthMonitor, check_agent, check_all, get_health, _monitor_loop, update_status, get_stats, _disabled_agent]
upstream: [business/index.md, contracts/api-reference.md]
downstream: [integrations/downstream/agent-executor.md, business/domain-models/runtime-dtos.md]
---

# `WF-02 · 健康巡检状态机`

三条触发源共用同一判定逻辑：守护协程周期轮询（`server/monitor.py:80-88`）、`GET /api/health` 全量探活、`GET /api/agents/{id}/health` 单体探活。业务目标是把外部 Agent 的可达性翻译成 `AgentStatus` 五态之一，并把结果暴露给前端统计卡。

## 1. 符号级端到端执行调用树（End-to-End Symbolic Call Tree）

```text
Trigger A: server/main.py:60 monitor.start() [lifespan]
Trigger B: GET /api/health -> server/main.py:128 get_all_health
Trigger C: GET /api/agents/{id}/health -> server/main.py:121 get_agent_health
  └─ server/monitor.py:61 check_all() [A/B]
  │    ├─ server/monitor.py:64 for agent in registry.list():
  │    │    ├─ [if agent.enabled] server/monitor.py:66 check_agent(agent)
  │    │    └─ [else] server/monitor.py:68 create_task(_disabled_agent) -> OFFLINE
  │    └─ server/monitor.py:70 asyncio.gather(*tasks) -> List[HealthStatus]
  └─ server/monitor.py:102 get_health(agent_id) [C]
       ├─ server/monitor.py:104 registry.get(id) -> None => 返回 None => handler 抛 404
       └─ server/monitor.py:107 check_agent(agent)

check_agent (server/monitor.py:22):
  ├─ server/monitor.py:24 start_time = utcnow
  ├─ server/monitor.py:27 AsyncClient(timeout=self.timeout)
  ├─ server/monitor.py:29 GET {agent.url}/health
  │    ├─ [status==200] server/monitor.py:32 ONLINE, error=None
  │    ├─ [status!=200] server/monitor.py:35 ERROR, error="HTTP {code}"
  │    ├─ [TimeoutException] server/monitor.py:39 OFFLINE, error="Connection timeout"
  │    ├─ [ConnectError] server/monitor.py:42 OFFLINE, error="Connection failed"
  │    └─ [other Exception] server/monitor.py:45 ERROR, error=str(e)
  ├─ server/monitor.py:48 response_time = (utcnow-start)*1000
  ├─ server/monitor.py:51 registry.update_status(agent.id, status, error) [仅内存]
  └─ server/monitor.py:53-59 HealthStatus 构造
```

## 2. 分阶段业务规则与分支判定表（Exact Code Rules & Thresholds）

| 阶段 | 负责函数（`路径:行号`） | 精确布尔条件 / 校验规则 / 阈值常量 | 命中分支行为 | 状态或数据副作用 |
|---|---|---|---|---|
| 启用判定 | `HealthMonitor.check_all`（`server/monitor.py:64-68`） | `agent.enabled == True` | true → 真实 HTTP 探活；false → `_disabled_agent` 直接返回 OFFLINE | 禁用 Agent 的 `health_check_count` 不增加 |
| 成功判定 | `check_agent`（`server/monitor.py:31`） | `response.status_code == 200` | ONLINE，`error=None` | 更新内存状态 + 计数 |
| 业务失败判定 | `check_agent`（`server/monitor.py:34-36`） | `status_code != 200` | ERROR，`error="HTTP {code}"` | 同上 |
| 超时判定 | `check_agent`（`server/monitor.py:38-40`） | `httpx.TimeoutException` | OFFLINE，`error="Connection timeout"` | 同上 |
| 连接判定 | `check_agent`（`server/monitor.py:41-43`） | `httpx.ConnectError` | OFFLINE，`error="Connection failed"` | 同上 |
| 兜底异常 | `check_agent`（`server/monitor.py:44-46`） | 其他 `Exception` | ERROR，`error=str(e)` | 同上 |
| 响应耗时 | `check_agent`（`server/monitor.py:48`） | `(datetime.utcnow() - start_time).total_seconds() * 1000` | 浮点毫秒，禁用分支不计算 | 写入 `HealthStatus.response_time_ms` |
| 轮询间隔 | `_monitor_loop`（`server/monitor.py:88`） | `asyncio.sleep(self.interval)`，`interval` 来自 `monitoring.interval_seconds`（`config.yaml:20`，默认 30） | 每轮结束后休眠 | 无 |
| 状态不落盘 | `update_status`（`server/registry.py:108-115`） | 函数内**不调用** `_save_config` | 状态/计数/心跳时间仅内存 | 重启复位 |

## 3. 实体状态机与合法迁移约束

```mermaid
stateDiagram-v2
    [*] --> unknown: 注册或配置载入
    unknown --> online: HTTP 200
    unknown --> error: 非 200 / 其他异常
    unknown --> offline: timeout / connect error / disabled
    online --> online: 持续 200
    online --> error: 非 200
    online --> offline: timeout / connect error
    error --> online: 恢复 200
    error --> offline: timeout / connect error
    offline --> online: 恢复 200
    offline --> error: 非 200
```

- **不可违反的业务不变量**：状态只能由 `HealthMonitor.check_agent` / `_disabled_agent` 产生并经 `AgentRegistry.update_status` 落地（`server/monitor.py:51`、`server/registry.py:108-115`）；`AgentStatus.BUSY`（`server/models.py:15`）在本流程中无任何写入路径，统计恒 0。

## 4. 幂等、并发互斥与异常补偿回滚表

| 边界 / 故障场景 | 源码检测条件（`路径:行号`） | 保护/回滚/降级动作 |
|---|---|---|
| 同一 Agent 被多触发源并发探活 | 无锁、无去重（`server/monitor.py:61-107`） | 无保护：守护循环与 HTTP 请求可能同时 `check_agent`，`health_check_count` 被多次累加 |
| 下游非 JSON 响应 | 探活不解包响应体（`server/monitor.py:29-36`） | 天然免疫：只看状态码 |
| 单个 Agent 探活抛未捕获异常 | `check_all` 依赖 `check_agent` 内部已捕获全部异常（`server/monitor.py:38-46`） | 若 `_disabled_agent` 异常，`gather` 整体失败并上抛 500；守护循环由 `server/monitor.py:85` 捕获并 `print` |
| 进程重启 | 状态内存态（`server/registry.py:44-55` 不写出运行期字段） | 全部 Agent 复位 `UNKNOWN`、计数归零；无恢复机制 |
| `monitoring.enabled=false` | 无读取（`server/main.py:54-60`） | 配置项无效，巡检仍启动；需停进程才能关闭 |
| 探活超时过短 | `monitoring.timeout_seconds`（`config.yaml:21`） | 误判 OFFLINE；需重启服务生效 |

## 5. 共变耦合与修改清单（Agent Co-Change Playbook）

1. 修改状态判定：改 `check_agent`（`server/monitor.py:31-46`）→ 同步 `AgentStatus` 枚举（`server/models.py:11-17`）、前端 `getStatusText`（`web/app.js:136-145`）、[错误码字典](../contracts/error-codes.md) 翻译矩阵。
2. 修改调度周期：改 `config.yaml:20-21` → 核对 `lifespan` 一次性读取（`server/main.py:57-58`）→ 更新 [配置手册](../contracts/configuration.md)；无热加载。
3. 修改响应 DTO：改 `HealthStatus`（`server/models.py:64-70`）→ 两个构造点（`server/monitor.py:53-59`、`74-78`）→ 前端弹窗（`web/app.js:193`）。
4. 必跑验证：启动后 `GET /api/health` 与 `GET /api/stats` 对照，手工停掉一个 Agent 观察 `OFFLINE` 迁移；本仓无自动化测试，命令见 [构建启动与单测验证手册](../operations/dev-and-test.md)。

流程总表见 [业务能力与核心流程总清单](index.md)；DTO 字段见 [运行期 DTO 字段字典](domain-models/runtime-dtos.md)。
