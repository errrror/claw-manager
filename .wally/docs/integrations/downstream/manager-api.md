---
kind: downstream-contract
scope: manager-api
status: draft
origin: generated
source_paths: [agent/client.py, server/main.py, server/registry.py, server/models.py]
symbols: [AgentClient, register, send_heartbeat, report_status, execute_command, main]
upstream: [integrations/index.md, integrations/topology-and-mapping.md]
downstream: []
---

# 下游出向接口契约：`manager-api`（管理端 HTTP API）

`manager-api` 是从被管端 `AgentClient`（`agent/client.py:16`）视角看到的下游系统，即本仓 FastAPI 管理端暴露的注册、探活触发与状态回写接口。接收端实现在本仓 `server/main.py`，但**客户端部署在另一台机器、由 CLI 独立启动**，因此按外部下游口径展开完整请求字典。

## 1. 封装定位与连接契约

| 契约项 | 精确值 / 规则 | 源码锚点 |
|---|---|---|
| 本仓业务封装文件 | `agent/client.py`，类 `AgentClient` | `agent/client.py:16-138` |
| 底层传输基类 | `httpx.AsyncClient`，三个方法各自新建客户端，固定 `timeout=10` 硬编码 | `agent/client.py:39`、`agent/client.py:82`、`agent/client.py:93` |
| 端点模板 | `POST {server_url}/api/agents`、`GET {server_url}/api/agents/{agent_id}/health`、`PUT {server_url}/api/agents/{agent_id}` | `agent/client.py:41`、`agent/client.py:83`、`agent/client.py:95` |
| 连接地址来源 | CLI `--server`，默认 `http://localhost:8080`；构造时 `rstrip('/')` 归一 | `agent/client.py:143`、`agent/client.py:27` |
| 公共请求信封 | 三个方法均不注入鉴权头；`api_key` 只在注册请求体中明文传递 | `agent/client.py:46` |
| 下游成功判定条件 | `register` 判 `status_code == 200`；`send_heartbeat` 与 `report_status` **完全忽略响应状态码**，只靠异常决定是否打印错误 | `agent/client.py:52`、`agent/client.py:83`、`agent/client.py:94-97` |

---

## 2. 本仓上游调用方反查表（Who Calls This Wrapper）

| 本仓封装方法 | 上游调用模块与函数 | 所属业务流 / 接口 | 调用点锚点 |
|---|---|---|---|
| `AgentClient.register` | `AgentClient.start`、`main` | [Agent 注册与心跳闭环](../../business/wf-agent-registration.md) | `agent/client.py:128`、`agent/client.py:141-166` |
| `AgentClient.send_heartbeat` | `_heartbeat_loop`、`start` | [Agent 注册与心跳闭环](../../business/wf-agent-registration.md) | `agent/client.py:117`、`agent/client.py:132` |
| `AgentClient.report_status` | 无调用点（**存量未挂载 API**） | 存量死路径 | `agent/client.py:87-99` |
| `AgentClient.execute_command` | 无调用点（**存量未挂载 API**，且为模拟响应） | 存量死路径 | `agent/client.py:101-111` |

---

## 3. 封装方法总清单

| 序号 | 封装函数签名 | 下游目标 | 读写类型 | 幂等 / 重试 / 超时 | 定义锚点 |
|---|---|---|---|---|---|
| 1 | `register(self) -> bool` | `POST /api/agents` | 写 | 无重试；固定 10s 超时；注册失败仅打印并返回 `False`，`start` 不重试 | `agent/client.py:36-63` |
| 2 | `send_heartbeat(self)` | `GET /api/agents/{id}/health` | 读（触发探测） | 周期 `heartbeat_interval`（默认 30s）；无重试；固定 10s 超时 | `agent/client.py:76-85` |
| 3 | `report_status(self, status: str, message: str = "")` | `PUT /api/agents/{id}` | 写 | 未挂载；固定 10s 超时 | `agent/client.py:87-99` |

---

## 4. 逐方法请求字典与响应解包契约（Full Dict Schemas）

### 4.1 `register` → `POST /api/agents`（`agent/client.py:36-63`）

#### A. 发往下游的组装字典表（Outbound Payload Dict）

```json
{
  "name": "命令行 --name 入参",
  "type": "命令行 --type 入参，默认 openclaw",
  "url": "http://localhost:3000",
  "api_key": "命令行 --api-key 入参，默认空串",
  "enabled": true,
  "metadata": {
    "hostname": "platform.node()",
    "platform": "platform.system()",
    "platform_release": "platform.release()",
    "cpu_count": "psutil.cpu_count()",
    "memory_total_gb": "总内存 GB，保留两位小数",
    "python_version": "platform.python_version()"
  }
}
```

| 下游字典键路径 | 类型 | 必填条件 | 默认值 / 固定值 | 值来源与转换逻辑 | 组装行号 |
|---|---|---|---|---|---|
| `name` | `str` | 必填（`--name` 为 argparse required） | 无 | `args.name` 直接透传 | `agent/client.py:43`、`agent/client.py:144` |
| `type` | `str` | 否 | `"openclaw"` | `args.type`，服务端由 `AgentType` 强转枚举 | `agent/client.py:44`、`agent/client.py:145` |
| `url` | `str` | 必填（固定值） | `"http://localhost:3000"` | **硬编码**：注册时上报的地址恒为本机 3000 端口，与实际 Agent 监听地址无关 | `agent/client.py:45` |
| `api_key` | `str` | 否 | `""` | `args.api-key`，明文进 JSON | `agent/client.py:46` |
| `enabled` | `bool` | 必填（固定值） | `true` | 字面量 `True`，CLI 无开关 | `agent/client.py:47` |
| `metadata.hostname` | `str` | 必填 | — | `platform.node()` | `agent/client.py:68` |
| `metadata.platform` | `str` | 必填 | — | `platform.system()` | `agent/client.py:69` |
| `metadata.platform_release` | `str` | 必填 | — | `platform.release()` | `agent/client.py:70` |
| `metadata.cpu_count` | `int \| None` | 必填 | — | `psutil.cpu_count()`；**`psutil` 未列入 `requirements.txt`**，未安装时模块导入即失败 | `agent/client.py:71`、`requirements.txt:1-7` |
| `metadata.memory_total_gb` | `float` | 必填 | — | `round(psutil.virtual_memory().total / 1024**3, 2)` | `agent/client.py:72` |
| `metadata.python_version` | `str` | 必填 | — | `platform.python_version()` | `agent/client.py:73` |

#### B. 下游返回字典与解包规则表（Response Unpacking）

| 下游返回键路径 | 类型 | 本仓提取、判空兜底与转换规则 | 解包行号 |
|---|---|---|---|
| `response.status_code` | `int` | `== 200` 才进入解包；否则打印 `Registration failed: {code}` 并返回 `False` | `agent/client.py:52-59` |
| `data.id` | `str` | `response.json()['id']` 直接索引赋值 `self.agent_id`；**无 KeyError 保护**，服务端若缺 `id` 会抛异常并被外层 `except Exception` 吞掉返回 `False` | `agent/client.py:53-54` |

#### C. 下游错误码拦截与翻译

| 下游错误码 / 条件 | 下游语义 | 本仓转换后的异常 / 错误码 / 兜底返回值 | 代码行号 |
|---|---|---|---|
| 非 200 状态码 | 注册被拒 | 打印 `Registration failed: {code}`，返回 `False` | `agent/client.py:57-59` |
| 任意 `Exception` | 网络/解析异常 | 打印 `Registration error: {e}`，返回 `False` | `agent/client.py:61-63` |
| 422（Pydantic 校验失败） | 入参非法 | 客户端只打印 `Registration failed: 422`，不解析 `detail` | `agent/client.py:58` |

### 4.2 `send_heartbeat` → `GET /api/agents/{id}/health`（`agent/client.py:76-85`）

| 下游字典键路径 | 类型 | 必填条件 | 默认值 / 固定值 | 值来源与转换逻辑 | 组装行号 |
|---|---|---|---|---|---|
| `agent_id` 路径参数 | `str` | 必填 | 无 | `self.agent_id`，注册时由响应 `id` 写入；为空直接 `return` 不发请求 | `agent/client.py:78-79`、`agent/client.py:83` |
| 请求体 / Header | — | 不适用 | 无 | `client.get` 不传任何附加参数 | `agent/client.py:83` |

- **响应解包**：无。服务端 `get_agent_health`（`server/main.py:118-124`）返回的 `HealthStatus` 被客户端丢弃；客户端不会据此更新本地状态。

### 4.3 `report_status` → `PUT /api/agents/{id}`（`agent/client.py:87-99`）

#### A. 发往下游的组装字典表（Outbound Payload Dict）

```json
{
  "metadata": {
    "status": "调用方传入的状态字符串",
    "message": "调用方传入的说明，默认空串"
  }
}
```

| 下游字典键路径 | 类型 | 必填条件 | 默认值 / 固定值 | 值来源与转换逻辑 | 组装行号 |
|---|---|---|---|---|---|
| `metadata.status` | `str` | 必填（函数入参） | 无 | 原样透传，**不做 `AgentStatus` 枚举校验** | `agent/client.py:96` |
| `metadata.message` | `str` | 否 | `""` | 函数入参默认值 | `agent/client.py:87`、`agent/client.py:96` |

#### B. 下游返回字典与解包规则表

- **无解包**：`client.put` 的响应被丢弃（`agent/client.py:94-97`）。服务端 `AgentRegistry.update` 会把整个 `metadata` 字典覆盖写入（`server/registry.py:91-97`），因此调用此方法会**抹掉注册时写入的主机/平台/内存等系统信息**。

---

## 5. 共变耦合与修改清单（Co-Change Playbook）

- **修改注册请求字典**：改 `register` 的 `json`（`agent/client.py:42-49`）→ 同步 `AgentCreate` 模型（`server/models.py:38-40`）→ 同步 `_load_config` 缺省值（`server/registry.py:29-38`）→ 更新 [字段映射矩阵](../topology-and-mapping.md)。
- **启用 `report_status`**：先解决覆盖语义——服务端 `update` 是整体替换 `metadata`（`server/registry.py:91-94`），应改为合并后再写；否则系统信息丢失。
- **补齐依赖**：将 `psutil` 加入 `requirements.txt`（当前 `requirements.txt:1-7` 缺失），否则客户端无法启动。
- **特殊协议陷阱**：服务端对 `/api/agents/{id}/command` 与 `/health` 的业务失败均以 HTTP 200 返回（`server/main.py:151-180`、`server/monitor.py:53-59`），客户端仅靠 `response.ok` 无法判定业务成功；新增调用方必须读取响应体中的 `status` 字段。

入向端点全表见 [入向接口契约全集](../../contracts/api-reference.md)，注册流程见 [Agent 注册与心跳闭环](../../business/wf-agent-registration.md)。
