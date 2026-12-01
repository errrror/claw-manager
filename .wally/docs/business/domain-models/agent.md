---
kind: domain-model
scope: agent-entity
status: draft
origin: generated
source_paths: [server/models.py, server/registry.py, config.yaml, agent/client.py]
symbols: [Agent, AgentBase, AgentType, AgentStatus, AgentRegistry, _save_config, _load_config]
upstream: [business/domain-models/index.md]
downstream: [integrations/downstream/manager-api.md, contracts/api-reference.md]
---

# Agent 实体字段字典

`Agent` 是本仓唯一的持久化聚合根：一个被管节点的注册档案 + 运行期健康快照，定义于 `server/models.py:53-61`，经 `AgentRegistry`（`server/registry.py:14`）装入进程内字典并回写 `config.yaml`。

## 1. 精确字段字典（Exact Schema Dictionary）

| 字段 / JSON 键路径 | 类型 | 必填 / 默认值 | 枚举值集合与业务约束 | 定义/校验源码锚点 |
|---|---|---|---|---|
| `id` | `str` | 必填（创建时自动生成） | `str(uuid.uuid4())[:8]`，8 位；配置文件缺省时同样取 8 位（`server/registry.py:30`） | `server/models.py:55`、`server/registry.py:64` |
| `name` | `str` | 必填 | 继承 `AgentBase`，无长度/格式校验，前端 `required` 仅做浏览器侧约束 | `server/models.py:30`、`web/index.html:62` |
| `type` | `AgentType` | 否，`AgentType.OPENCLAW` | `openclaw\|claude_code\|claw_code\|custom` 四值枚举 | `server/models.py:20-25`、`server/models.py:31` |
| `url` | `str` | 必填 | 无 URL 格式校验；被直接拼接为 `{agent.url}/health` 与 `{agent.url}/execute`，末尾斜杠未做归一 | `server/models.py:32`、`server/monitor.py:29`、`server/main.py:147` |
| `api_key` | `str` | 否，`""` | 客户端注册时缺省为空串（`agent/client.py:46`）；**明文写入 `config.yaml` 且随 `GET /api/agents` 原样回显**，无脱敏 | `server/models.py:33`、`server/registry.py:50` |
| `enabled` | `bool` | 否，`true` | `HealthMonitor.check_all` 据此分流：false 走 `_disabled_agent` 短路，不发网络请求 | `server/models.py:34`、`server/monitor.py:64-68` |
| `metadata` | `Dict[str, Any]` | 否，`{}`（`default_factory=dict`） | 客户端写入主机名/平台/CPU/内存/Python 版本（`agent/client.py:67-74`）；`report_status` 还会写入 `status`/`message` 子键（`agent/client.py:96`） | `server/models.py:35`、`agent/client.py:65-74` |
| `status` | `AgentStatus` | 否，`AgentStatus.UNKNOWN` | `online\|offline\|busy\|error\|unknown`；`busy` 无任何写入点；仅由 `update_status` 改写 | `server/models.py:56`、`server/registry.py:108-115` |
| `last_heartbeat` | `datetime \| None` | 否，`None` | 每次 `update_status` 置 `datetime.utcnow()`，实为「上次探活时间」而非客户端心跳时间 | `server/models.py:57`、`server/registry.py:113` |
| `health_check_count` | `int` | 否，`0` | 每次 `update_status` 自增 1（`server/registry.py:115`），仅内存态，重启归零 | `server/models.py:58` |
| `error_message` | `str \| None` | 否，`None` | 探活异常字符串透传：`HTTP ` 加状态码、`Connection timeout`、`Connection failed` 或 `str(e)` | `server/models.py:59`、`server/monitor.py:36-46` |
| `created_at` | `datetime` | 否，`datetime.utcnow()` | 构造时生成，后续从不更新 | `server/models.py:60` |
| `updated_at` | `datetime` | 否，`datetime.utcnow()` | 仅 `AgentRegistry.update` 显式刷新（`server/registry.py:96`）；探活与注册均不刷新 | `server/models.py:61` |

## 2. 实体状态机与合法迁移约束

```mermaid
stateDiagram-v2
    [*] --> unknown: register / _load_config
    unknown --> online: check_agent HTTP 200
    unknown --> error: check_agent 非 200 / 其他异常
    unknown --> offline: timeout / connect error
    online --> offline: 后续探活超时
    error --> online: 后续探活恢复 200
    offline --> online: 后续探活恢复 200
```

- **不可违反的约束**：状态只能经 `AgentRegistry.update_status` 修改（`server/registry.py:108-115`）；在线/离线判定权在 `HealthMonitor.check_agent`（`server/monitor.py:31-46`），前端无权写入。
- **状态不持久化**：`AgentRegistry._save_config` 的写出字典不含 `status`、`last_heartbeat`、`health_check_count`、`error_message`（`server/registry.py:44-55`），因此进程重启后所有 Agent 必为 `UNKNOWN`。

## 3. 持久化映射：内存实体 → YAML 键

| 内存字段 | `config.yaml` 键 | 序列化规则 | 反序列化规则 |
|---|---|---|---|
| `id` / `name` / `url` / `api_key` / `enabled` / `metadata` | `agents[]` 下的同名字段 | 原值直写（`server/registry.py:46-53`） | `agent_data.get(...)` 带缺省值（`server/registry.py:30-36`） |
| `type` | `agents[].type` | `agent.type.value if hasattr(agent.type, 'value') else agent.type`（`server/registry.py:48`） | 字符串直接传给 Pydantic，由 `AgentType` 强转（`server/registry.py:32`） |
| `status` 及其余运行期字段 | 不落盘 | 写出字典中不存在 | 构造时强制 `AgentStatus.UNKNOWN`（`server/registry.py:37`） |

## 4. 字段增删改共变清单（Agent Co-Change Playbook）

1. 新增持久化字段：改 `Agent` 模型（`server/models.py:53-61`）→ `AgentBase`/`AgentUpdate`（`server/models.py:28-50`）→ `_save_config` 写出字典（`server/registry.py:44-55`）→ `_load_config` 读入构造（`server/registry.py:29-38`）→ 前端表单与卡片渲染（`web/index.html:58-89`、`web/app.js:113-133`）。
2. **全量覆盖陷阱**：`_save_config` 用 `yaml.dump` 整文件覆盖（`server/registry.py:58-59`）；调用方若持有旧 `agents` 快照再写入会抹掉并发新增项，安全做法是写前重读 `config.yaml`。
3. **密钥暴露陷阱**：`api_key` 明文落盘且出现在 `GET /api/agents` 响应中（`server/main.py:78-81`），新增敏感字段前先确认脱敏策略。
4. 修改状态枚举必须同步前端 `getStatusText`（`web/app.js:136-145`）与 `get_stats` 计数键（`server/registry.py:119-126`）。

术语对照见 [领域术语与代码符号精确映射表](../../overview/glossary.md)，写盘调用链见 [数据持久化与传输底座组件](../../architecture/data-and-adapter.md)。
