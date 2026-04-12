"""
Claw Manager - FastAPI 主服务
"""

import asyncio
import uuid
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Optional

import httpx
import yaml
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from server.models import (
    Agent, AgentCreate, AgentUpdate, AgentStatus,
    HealthStatus, CommandRequest, CommandResponse, SystemStats
)
from server.registry import AgentRegistry
from server.monitor import HealthMonitor


# 全局变量
start_time = time.time()
registry: AgentRegistry = None
monitor: HealthMonitor = None


def load_config():
    """加载配置"""
    config_path = Path(__file__).parent.parent / "config.yaml"
    if config_path.exists():
        with open(config_path, 'r') as f:
            return yaml.safe_load(f)
    return {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    global registry, monitor
    
    # 启动时初始化
    config = load_config()
    registry = AgentRegistry(str(Path(__file__).parent.parent / "config.yaml"))
    
    monitoring_config = config.get('monitoring', {})
    monitor = HealthMonitor(
        registry,
        interval=monitoring_config.get('interval_seconds', 30),
        timeout=monitoring_config.get('timeout_seconds', 10)
    )
    monitor.start()
    
    yield
    
    # 关闭时清理
    monitor.stop()


app = FastAPI(
    title="Claw Manager",
    description="OpenClaw Agent Management System",
    version="1.0.0",
    lifespan=lifespan
)


# ============ Agent API ============

@app.get("/api/agents", response_model=List[Agent])
async def list_agents():
    """获取所有 Agent"""
    return registry.list()


@app.post("/api/agents", response_model=Agent)
async def create_agent(agent_data: AgentCreate):
    """注册新 Agent"""
    return registry.register(agent_data)


@app.get("/api/agents/{agent_id}", response_model=Agent)
async def get_agent(agent_id: str):
    """获取指定 Agent"""
    agent = registry.get(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    return agent


@app.put("/api/agents/{agent_id}", response_model=Agent)
async def update_agent(agent_id: str, update_data: AgentUpdate):
    """更新 Agent"""
    agent = registry.update(agent_id, update_data)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    return agent


@app.delete("/api/agents/{agent_id}")
async def delete_agent(agent_id: str):
    """删除 Agent"""
    if not registry.delete(agent_id):
        raise HTTPException(status_code=404, detail="Agent not found")
    return {"message": "Agent deleted"}


# ============ Health API ============

@app.get("/api/agents/{agent_id}/health", response_model=HealthStatus)
async def get_agent_health(agent_id: str):
    """获取 Agent 健康状态"""
    health = await monitor.get_health(agent_id)
    if not health:
        raise HTTPException(status_code=404, detail="Agent not found")
    return health


@app.get("/api/health", response_model=List[HealthStatus])
async def get_all_health():
    """获取所有 Agent 健康状态"""
    return await monitor.check_all()


# ============ Command API ============

@app.post("/api/agents/{agent_id}/command", response_model=CommandResponse)
async def send_command(agent_id: str, command: CommandRequest):
    """向 Agent 发送命令"""
    agent = registry.get(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    
    command_id = str(uuid.uuid4())[:8]
    
    try:
        async with httpx.AsyncClient(timeout=command.timeout) as client:
            response = await client.post(
                f"{agent.url}/execute",
                json={"command": command.command}
            )
            
            if response.status_code == 200:
                result = response.json()
                return CommandResponse(
                    agent_id=agent_id,
                    command_id=command_id,
                    status="success",
                    result=result
                )
            else:
                return CommandResponse(
                    agent_id=agent_id,
                    command_id=command_id,
                    status="error",
                    error=f"HTTP {response.status_code}"
                )
                
    except httpx.TimeoutException:
        return CommandResponse(
            agent_id=agent_id,
            command_id=command_id,
            status="timeout",
            error="Command execution timeout"
        )
    except Exception as e:
        return CommandResponse(
            agent_id=agent_id,
            command_id=command_id,
            status="error",
            error=str(e)
        )


# ============ Stats API ============

@app.get("/api/stats", response_model=SystemStats)
async def get_stats():
    """获取系统统计"""
    stats = registry.get_stats()
    return SystemStats(
        total_agents=stats['total'],
        online_agents=stats['online'],
        offline_agents=stats['offline'],
        busy_agents=stats['busy'],
        error_agents=stats['error'],
        uptime_seconds=time.time() - start_time
    )


# ============ Web UI ============

@app.get("/")
async def root():
    """主页"""
    return FileResponse(Path(__file__).parent.parent / "web" / "index.html")


@app.get("/style.css")
async def styles():
    """样式文件"""
    return FileResponse(Path(__file__).parent.parent / "web" / "style.css")


@app.get("/app.js")
async def script():
    """JavaScript 文件"""
    return FileResponse(Path(__file__).parent.parent / "web" / "app.js")


# ============ 启动 ============

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8080)
