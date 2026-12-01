---
kind: operations
scope: deployment-and-runtime
status: draft
origin: generated
source_paths: [server/main.py, agent/client.py, config.yaml, requirements.txt, web/index.html, web/app.js]
symbols: [app, lifespan, uvicorn.run, main, AgentRegistry]
upstream: [INDEX.md, contracts/configuration.md]
downstream: [operations/runbook-and-observability.md]
---

# 部署产物、进程拓扑与持久化目录契约

本仓无 Dockerfile、无 docker-compose、无 Makefile、无 CI 流水线；交付物是 Python 源码加 `requirements.txt`，以两个独立进程运行：服务端 `python server/main.py`（`server/main.py:221-223`）与被管端 `python agent/client.py`（`agent/client.py:169-170`）。

## 1. 构建资产清单

| 构建文件（`路径`） | 构建产物 | 注入的关键目录与运行用户约束 |
|---|---|---|
| `requirements.txt`（`:1-7`） | Python 依赖集合 | `fastapi==0.109.0`、`uvicorn==0.27.0`、`pydantic==2.5.3`、`httpx==0.26.0`、`pyyaml==6.0.1`、`websockets==12.0`、`python-multipart==0.0.6`；**缺 `psutil`**（`agent/client.py:10`） |
| `server/main.py`（`:221-223`） | 管理端 HTTP 服务 | `uvicorn.run(app, host="0.0.0.0", port=8080)`，host/port 硬编码，不受 `config.yaml` 的 `server` 段控制 |
| `agent/client.py`（`:141-170`） | 被管端 CLI 进程 | argparse 五个参数；无守护进程化配置，前台运行至 `KeyboardInterrupt` |
| `web/index.html`、`web/app.js`（`web/`） | 静态前端资源 | 由 `server/main.py:201-216` 的 `FileResponse` 直出；`web/style.css` 缺失（`web/index.html:7`） |
| `config.yaml`（`:1-24`） | 运行时配置与 Agent 档案库 | 必须与服务端进程工作目录下的相对路径一致（`server/main.py:38`）；`_save_config` 整文件覆盖（`server/registry.py:58-59`） |

## 2. 运行期持久化数据目录树契约（Disk Layout Contract）

本仓只有单一持久化文件，无数据库与目录结构：

```text
<repo-root>/
├── config.yaml                    # 唯一持久化载体：server/agents/monitoring/logging 四段
│                                  # 写入方：AgentRegistry._save_config (server/registry.py:58-59)
├── server/                        # 管理端源码（main/models/monitor/registry + __init__）
├── agent/                         # 被管端 CLI 源码（client + __init__）
├── web/                           # 静态资源：index.html、app.js（style.css 缺失）
└── .wally/docs/                   # 本知识库；按边界约定排除生成循环
```

- **无 `data/`、无 SQLite、无快照目录**：所有状态在进程内存中，重启由 `config.yaml` 的 `agents[]` 重建（`server/registry.py:22-39`）。
- **写盘语义**：注册/更新/删除触发 `yaml.dump` 整文件覆盖（`server/registry.py:41-59`）；探活状态、计数、心跳时间不落盘（`server/registry.py:108-115`）。

## 3. 进程、子进程与外部网络边界

| 边界类型 | 方向与端口/协议 | 调用模块（`路径:行号`） | 安全与超时约束 |
|---|---|---|---|
| 入向监听 | `HTTP 0.0.0.0:8080` | `server/main.py:223` | **无鉴权**；12 条路由全部裸奔；静态资源与 API 同端口 |
| 被管端出站 | `POST {server_url}/api/agents`（默认 `http://localhost:8080`） | `agent/client.py:40-50` | 固定 10s 超时；`api_key` 明文进 JSON |
| 被管端出站 | `GET {server_url}/api/agents/{id}/health` | `agent/client.py:82-83` | `--interval` 默认 30s；固定 10s 超时 |
| 被管端出站 | `PUT {server_url}/api/agents/{id}`（未挂载） | `agent/client.py:93-97` | 固定 10s 超时 |
| 服务端出站 | `GET {agent.url}/health` | `server/monitor.py:27-29` | `monitoring.timeout_seconds`（默认 10s）；无重试、无 URL 白名单 |
| 服务端出站 | `POST {agent.url}/execute` | `server/main.py:145-149` | `CommandRequest.timeout`（默认 60s）；无重试 |
| 本地子进程 | **无**：不使用 `subprocess`、`Popen`、外部 CLI | 全仓扫描 | 无进程隔离需求 |
| 文件写入 | `config.yaml` | `server/registry.py:58-59` | 无锁、无原子替换；相对路径依赖工作目录 |

## 4. 启停与生效验证清单

1. 启动前核对 `config.yaml` 的 `agents[]` 内容；`server.host`/`server.port` 不生效，实际监听由 `server/main.py:223` 决定。
2. 启动服务端 `python server/main.py`，用 `curl http://localhost:8080/api/stats` 验证就绪（[配置手册](../contracts/configuration.md)）。
3. 启动被管端 `python agent/client.py --name test-agent`，确认控制台输出 `Registered as agent:`（`agent/client.py:55`）。
4. 修改 `monitoring.interval_seconds`/`timeout_seconds` 后**必须重启服务端**才生效（`server/main.py:57-58` 仅启动时读取）。
5. 停止：服务端 `Ctrl+C`（uvicorn 触发 `lifespan` 的 `monitor.stop()`，`server/main.py:65`）；被管端 `Ctrl+C` 触发 `client.stop()`（`agent/client.py:166`）。

## 5. 共变耦合与修改清单（Agent Co-Change Playbook）

1. 新增构建资产：在本页登记产物与部署方式；当前无任何容器化配置，不要虚构 Docker 拓扑。
2. 修改持久化路径：改 `server/main.py:38` 与 `server/registry.py:17`，同步本页目录树与 [数据底座组件](../architecture/data-and-adapter.md)；生产部署须保证工作目录可写。
3. 修改监听端口：改 `server/main.py:223`，同步本页边界表与 [配置手册](../contracts/configuration.md) 中「`server.port` 不生效」的说明。
4. 补充 `psutil` 依赖：改 `requirements.txt`，否则被管端无法启动（详见 [高危雷区与历史陷阱](pitfalls-and-adr.md)）。

验证入口见 [构造启动与单测验证手册](dev-and-test.md)；故障定位见 [可观测性信号与故障定位决策树](runbook-and-observability.md)。
