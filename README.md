# Claw Manager

OpenClaw Agent 管理平台 - 统一管理多个 AI Agent

## 功能特性

- 🔐 **Agent 注册管理** - 添加、编辑、删除已部署的 Agent
- 📊 **状态监控** - 实时监控 Agent 健康状态和运行状态
- 🎮 **远程控制** - 向指定 Agent 发送命令和任务
- 📡 **统一调度** - 跨多个 Agent 分发任务
- 🔄 **热配置更新** - 无需重启即可更新 Agent 配置

## 系统架构

```
claw-manager/
├── server/           # 后端服务
│   ├── main.py       # FastAPI 主服务
│   ├── models.py     # 数据模型
│   ├── registry.py   # Agent 注册表
│   └── monitor.py    # 健康监控
├── web/              # Web 管理界面
│   ├── index.html    # 主页面
│   └── style.css     # 样式
├── agent/            # Agent 端组件
│   └── client.py     # Agent 客户端
├── config.yaml       # 配置文件
├── requirements.txt  # Python 依赖
└── README.md
```

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置系统

编辑 `config.yaml`：

```yaml
server:
  host: "0.0.0.0"
  port: 8080

agents:
  # 在这里添加你的 Agent
  - name: "my-agent-1"
    url: "http://localhost:3001"
    api_key: "your-api-key"
```

### 3. 启动管理服务器

```bash
cd server
python main.py
```

### 4. 访问 Web 界面

打开浏览器访问: http://localhost:8080

## Agent 端配置

在每个部署了 OpenClaw Agent 的机器上，运行 Agent 客户端：

```bash
python agent/client.py --server http://manager:8080 --api-key your-agent-key
```

## API 接口

| 方法 | 路径 | 描述 |
|------|------|------|
| GET | /api/agents | 获取所有 Agent |
| POST | /api/agents | 注册新 Agent |
| GET | /api/agents/{id} | 获取指定 Agent |
| PUT | /api/agents/{id} | 更新 Agent |
| DELETE | /api/agents/{id} | 删除 Agent |
| POST | /api/agents/{id}/command | 发送命令 |
| GET | /api/agents/{id}/health | 健康检查 |

## 许可证

MIT