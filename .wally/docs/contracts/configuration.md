---
kind: config-dict
scope: configuration
status: draft
origin: generated
source_paths: [config.yaml, server/main.py, server/registry.py, server/monitor.py, agent/client.py, requirements.txt]
symbols: [load_config, AgentRegistry, HealthMonitor, main, lifespan]
upstream: [INDEX.md, overview/system-architecture.md]
downstream: [operations/deployment-and-runtime.md]
---

# 配置项、环境变量与动态开关全集

本仓**业务代码不读取任何进程环境变量**（`server/` 与 `agent/` 下无 `getenv`/`environ` 调用；仓库内出现的 `os.environ` 全部位于 `.wally/` 的 SOP 计费脚本，与业务运行无关）。配置仅两个来源：`config.yaml` 与 `agent/client.py` 的 argparse 参数。

## 1. 配置覆盖优先级链

`CLI 显式参数` > `config.yaml 对应段` > `代码硬编码默认值`。

- 服务端解析入口：`load_config`（`server/main.py:36-42`）读取 `config.yaml`，`lifespan`（`server/main.py:45-65`）取 `monitoring` 段。
- 注册表解析入口：`AgentRegistry.__init__`（`server/registry.py:17-20`）→ `_load_config`（`server/registry.py:22-39`）。
- 客户端解析入口：`main`（`agent/client.py:141-166`）的 argparse 默认值 → `AgentClient.__init__`（`agent/client.py:19-34`）。
- **无运行时持久化配置开关**：所有写操作直接改内存字典并整文件覆盖 `config.yaml`，无单独的策略开关存储。

---

## 2. 进程环境变量全集（100% 扫描 `getenv` / `environ`）

| 环境变量名 | 类型 | 代码默认值 | 必填 | 控制行为与边界影响 | 读取锚点 |
|---|---|---|---|---|---|
| 无 | — | — | — | 业务源码 `server/`、`agent/`、`web/` 中**未发现任何 `getenv`/`environ` 读取点**；部署时无需设置业务环境变量 | 全仓业务源码扫描结果；`.wally/**/*_token_collect.py` 与 `token_report.py` 中的 `WALLY_CODEX_STATE_DIR`、`CODEBUDDY_PROJECT_DIR`、`CLAUDE_CONFIG_DIR` 等属 SOP 工具链，非业务配置 |

---

## 3. `config.yaml` 全量配置键表

| 配置段.键 | 类型 | 代码默认值 | 文件当前值 | 是否真正生效 | 读取锚点 |
|---|---|---|---|---|---|
| `server.host` | `str` | `"0.0.0.0"` | `"0.0.0.0"` | **否**：`uvicorn.run` 硬编码 host，未读取该键 | `config.yaml:2`、`server/main.py:223` |
| `server.port` | `int` | `8080` | `8080` | **否**：`uvicorn.run` 硬编码 port | `config.yaml:3`、`server/main.py:223` |
| `server.debug` | `bool` | `false` | `false` | **否**：无任何读取点 | `config.yaml:4` |
| `agents[]` | `list[dict]` | `[]` | 1 条 `agent-001` | 是：启动时载入注册表 | `config.yaml:6-16`、`server/registry.py:28-39` |
| `agents[].id` | `str` | `uuid4()[:8]` | `"agent-001"` | 是 | `server/registry.py:30`、`config.yaml:8` |
| `agents[].name` | `str` | `""` | `"openclaw-primary"` | 是 | `server/registry.py:31`、`config.yaml:9` |
| `agents[].type` | `str` | `"openclaw"` | `"openclaw"` | 是，由 Pydantic 转 `AgentType` | `server/registry.py:32`、`config.yaml:10` |
| `agents[].url` | `str` | `""` | `"http://localhost:3000"` | 是，直接拼接下游地址 | `server/registry.py:33`、`config.yaml:11` |
| `agents[].api_key` | `str` | `""` | `""` | 部分生效：仅用于回显与落盘，**不参与任何出向鉴权** | `server/registry.py:34`、`config.yaml:12`、`server/monitor.py:29` |
| `agents[].enabled` | `bool` | `true` | `true` | 是，决定巡检是否发请求 | `server/registry.py:35`、`config.yaml:13`、`server/monitor.py:65` |
| `agents[].metadata` | `dict` | `{}` | `description`、`location` | 是 | `server/registry.py:36`、`config.yaml:14-16` |
| `monitoring.enabled` | `bool` | 不适用（无默认值） | `true` | **否**：`lifespan` 不检查该键，守卫协程无条件启动 | `config.yaml:19`、`server/main.py:54-60` |
| `monitoring.interval_seconds` | `int` | `30` | `30` | 是：`HealthMonitor.interval` | `config.yaml:20`、`server/main.py:57`、`server/monitor.py:88` |
| `monitoring.timeout_seconds` | `int` | `10` | `10` | 是：`HealthMonitor.timeout`，探活 HTTP 超时 | `config.yaml:21`、`server/main.py:58`、`server/monitor.py:27` |
| `logging.level` | `str` | 不适用 | `"INFO"` | **否**：无 `logging` 配置代码，异常仅 `print` 到 stdout | `config.yaml:24`、`server/monitor.py:86` |

---

## 4. 客户端 CLI 参数表（`agent/client.py`）

| 参数 | 类型 | 默认值 | 必填 | 控制行为 | 解析锚点 |
|---|---|---|---|---|---|
| `--server` | `str` | `"http://localhost:8080"` | 否 | 管理端地址，`__init__` 中 `rstrip('/')` | `agent/client.py:143`、`agent/client.py:27` |
| `--name` | `str` | 无 | **是** | 注册请求 `name` | `agent/client.py:144` |
| `--type` | `str` | `"openclaw"` | 否 | 注册请求 `type` | `agent/client.py:145` |
| `--api-key` | `str` | `""` | 否 | 注册请求 `api_key` | `agent/client.py:146` |
| `--interval` | `int` | `30` | 否 | 心跳周期秒数 | `agent/client.py:147`、`agent/client.py:121` |

---

## 5. 请求级运行时开关表

| 字段 / 来源 | 类型 | 默认值 | 生效范围 | 生效情况 | 读写锚点 |
|---|---|---|---|---|---|
| `Agent.enabled` | `bool` | `true` | 单个 Agent 探活 | 通过 `PUT /api/agents/{id}` 写入并落盘 | `server/models.py:34`、`server/monitor.py:64-68`、`server/registry.py:91-97` |
| `CommandRequest.timeout` | `int` | `60` | 单次命令 | 作为 `httpx.AsyncClient` 超时 | `server/models.py:76`、`server/main.py:145` |
| `CommandRequest.async_execute` | `bool` | `false` | 单次命令 | **不生效**：`send_command` 完全不读取 | `server/models.py:77`、`server/main.py:135-180` |

---

## 6. 下游服务端点与凭据安全规则

| 下游目标 | 地址/模型配置来源 | 凭据存储与脱敏规则 | 未配置时的默认回退行为 | 源码锚点 |
|---|---|---|---|---|
| `agent-executor` | `Agent.url`，来自 `config.yaml` 的 `agents[].url` 或注册入参 | `api_key` 明文存入 `config.yaml` 并经 `GET /api/agents` 回显；**出向调用从不使用该密钥** | `url=""` 时拼接出 `/health`、`/execute` 相对地址，`httpx` 抛 `UnsupportedProtocol` 并落入 `ERROR`/`error` 分支 | `server/registry.py:33`、`server/monitor.py:29`、`server/main.py:147` |
| `manager-api` | CLI `--server`，默认 `http://localhost:8080` | `--api-key` 明文进注册 JSON | 注册失败仅打印，不阻断心跳循环启动 | `agent/client.py:143-146`、`agent/client.py:128-132` |
| Python 依赖 | `requirements.txt` | 无锁文件；`psutil` 被 `agent/client.py:10` 导入但**未列入依赖** | 客户端导入即 `ModuleNotFoundError` | `requirements.txt:1-7`、`agent/client.py:10` |

---

## 7. 共变耦合与修改清单（Agent Co-Change Playbook）

1. 新增 `config.yaml` 键：必须同时改读取方代码，并在本页标注是否生效；参照 `server.host`、`monitoring.enabled` 的「配置了但未读取」反例。
2. 修改 `monitoring.interval_seconds` / `timeout_seconds`：影响 `HealthMonitor`（`server/main.py:57-58`）；这两个值在 `lifespan` 启动时一次性读取，运行中改文件需重启生效。
3. 修改 `agents[]` 结构：同步 `AgentRegistry._load_config`（`server/registry.py:29-38`）与 `_save_config`（`server/registry.py:44-55`）；`_save_config` 为整文件覆盖，会丢弃未知键。
4. 修改 CLI 参数：同步 `README.md`（当前仅一行标题）与本页第 4 节；无自动化测试覆盖 argparse。

部署目录与启动命令见 [部署产物、进程拓扑与持久化目录契约](../operations/deployment-and-runtime.md)，配置排障见 [可观测性信号与故障定位决策树](../operations/runbook-and-observability.md)。
