---
kind: workflow
scope: WF-01
status: draft
origin: generated
source_paths: [server/main.py, server/registry.py, server/models.py, agent/client.py, web/app.js, config.yaml]
symbols: [create_agent, AgentRegistry.register, _save_config, _load_config, AgentClient.register, send_heartbeat, _heartbeat_loop, main]
upstream: [business/index.md, contracts/api-reference.md]
downstream: [integrations/downstream/manager-api.md, business/domain-models/agent.md]
---

# `WF-01 · Agent 注册与心跳闭环`

触发条件为前端提交添加表单或被管端 CLI 启动；业务目标是向进程内注册表写入一条 Agent 档案并持久化到 `config.yaml`，随后由被管端周期调用探活路由维持活性。执行形态为「同步写 + 后台心跳协程」，产物是 `Agent` 记录与 YAML 文件。

## 1. 符号级端到端执行调用树（End-to-End Symbolic Call Tree）

```text
Trigger A: web/app.js:206 agentForm submit
  └─ web/app.js:25 createAgent(agentData) -> POST /api/agents
       └─ server/main.py:84 create_agent(agent_data: AgentCreate)
            ├─ [schema] server/models.py:28-40 AgentCreate 校验 name/url 必填
            ├─ server/registry.py:61 AgentRegistry.register
            │    ├─ server/registry.py:64 id = uuid4()[:8]
            │    ├─ server/registry.py:63-72 构造 Agent(status=UNKNOWN)
            │    ├─ server/registry.py:73 agents[id] = agent
            │    └─ server/registry.py:74 _save_config() -> yaml.dump 整文件覆盖
            └─ [return] 200 Agent（api_key 明文回显）

Trigger B: agent/client.py:169 asyncio.run(main())
  └─ agent/client.py:141 main() -> argparse 解析 --server/--name/--type/--api-key/--interval
  └─ agent/client.py:151 构造 AgentClient
  └─ agent/client.py:128 await register()
       ├─ agent/client.py:65-74 _get_system_info() -> 采集主机/平台/CPU/内存
       ├─ agent/client.py:40-50 POST {server_url}/api/agents json={name,type,url,api_key,enabled,metadata}
       ├─ [if 200] agent/client.py:54 agent_id = response.json()['id']
       └─ [else] agent/client.py:58 打印 Registration failed，返回 False（无重试）
  └─ agent/client.py:132 create_task(_heartbeat_loop)
       └─ agent/client.py:117 send_heartbeat() -> GET /api/agents/{id}/health（每 interval 秒）
```

## 2. 分阶段业务规则与分支判定表（Exact Code Rules & Thresholds）

| 阶段 | 负责函数（`路径:行号`） | 精确布尔条件 / 校验规则 / 阈值常量 | 命中分支行为 | 状态或数据副作用 |
|---|---|---|---|---|
| 入参校验 | `AgentCreate`（`server/models.py:28-40`） | `name`/`url` 为 `Field(...)` 必填；`type` 枚举四值 | 非法 → Pydantic 422；合法 → 进入 handler | 无写入 |
| ID 生成 | `AgentRegistry.register`（`server/registry.py:64`） | `str(uuid.uuid4())[:8]` | 每次注册生成新 ID，**不查重** | 同名/同 URL 可产生多条记录 |
| 状态初始化 | `AgentRegistry.register`（`server/registry.py:71`） | 固定 `AgentStatus.UNKNOWN` | 注册后状态恒为 unknown，直到首次探活 | 内存态 |
| 持久化 | `AgentRegistry._save_config`（`server/registry.py:41-59`） | `yaml.dump(config, f, default_flow_style=False)` | 每次注册/更新/删除都全量覆盖 `config.yaml` | 覆盖式写盘，无锁 |
| 客户端注册判定 | `AgentClient.register`（`agent/client.py:52`） | `response.status_code == 200` | 200 → 解析 `data['id']`；非 200 → 打印并返回 False | `agent_id` 仅内存态 |
| 客户端失败处理 | `AgentClient.start`（`agent/client.py:128-132`） | `if not await self.register()` | **只打印 `Failed to register, will retry...`，不实际重试**，继续启动心跳 | 心跳循环因 `agent_id=None` 直接空转（`agent/client.py:78-79`） |
| 心跳周期 | `AgentClient._heartbeat_loop`（`agent/client.py:121`） | `await asyncio.sleep(self.heartbeat_interval)`，`--interval` 默认 30 | 周期调用探活路由 | 服务端 `health_check_count` 自增 |

## 3. 实体状态机与合法迁移约束

```mermaid
stateDiagram-v2
    [*] --> unknown: register / _load_config 初始化
    unknown --> online: 首次 check_agent HTTP 200
    unknown --> offline: 首次探活超时/连接失败
    unknown --> error: 首次探活非 200/其他异常
    online --> offline: 后续探活失败
    offline --> online: 后续探活恢复
    error --> online: 后续探活恢复
```

- **不可违反的业务不变量**：注册时必须落盘（`server/registry.py:74`）；注册后状态必须 `UNKNOWN`（`server/registry.py:71`）；运行期状态改变只能经 `update_status`（`server/registry.py:108-115`），且绝不写盘。

## 4. 幂等、并发互斥与异常补偿回滚表

| 边界 / 故障场景 | 源码检测条件（`路径:行号`） | 保护/回滚/降级动作 |
|---|---|---|
| 重复注册同名 Agent | 无检测（`server/registry.py:61-75`） | 不幂等：每次生成新 ID，产生多条档案，前端列表出现重复卡片 |
| 并发注册/更新写 YAML | 无锁（`server/registry.py:58-59`） | 无保护：后写者整文件覆盖前写者结果；当前仅单进程 asyncio 串行化缓解 |
| 注册响应缺 `id` | `data['id']` 直接索引（`agent/client.py:54`） | `KeyError` 被 `except Exception` 吞掉（`agent/client.py:61-63`），返回 False，不重试 |
| 注册失败 | `status_code != 200`（`agent/client.py:57-59`） | 打印 `Registration failed`，`start` 仍启动心跳循环，但心跳因无 `agent_id` 空转 |
| 服务重启 | `_load_config` 重建（`server/registry.py:22-39`） | 档案从 `config.yaml` 恢复，`status` 复位 UNKNOWN、`health_check_count` 归零 |
| 写盘途中异常 | 无 try/except（`server/registry.py:58-59`） | 异常上抛 FastAPI 返回 500；无回滚，可能留下半截 YAML |

## 5. 共变耦合与修改清单（Agent Co-Change Playbook）

1. 修改注册字典：`agent/client.py:42-49` → `AgentCreate`（`server/models.py:28-40`）→ `_load_config`/`_save_config`（`server/registry.py:29-55`）→ 前端表单（`web/index.html:58-89`、`web/app.js:210-219`）→ [manager-api 契约](../integrations/downstream/manager-api.md)。
2. 引入幂等：在 `AgentRegistry.register`（`server/registry.py:61`）增加按 `name`/`url` 查重与 409 返回，并同步 [错误码字典](../contracts/error-codes.md)。
3. 修复「假重试」：要么在 `AgentClient.start`（`agent/client.py:128-132`）实现退避重试，要么改文案为真实语义。
4. 必做验证：启动服务（`server/main.py:221-223`）后分别用前端表单与 CLI `--name` 注册，核对 `config.yaml` 与 `GET /api/agents`；本仓无自动化测试，命令见 [构建启动与单测验证手册](../operations/dev-and-test.md)。

流程总表见 [业务能力与核心流程总清单](index.md)；CLI 出向字典见 [manager-api 下游契约](../integrations/downstream/manager-api.md)。
