"""
Claw Manager - 健康监控模块
"""

import asyncio
import httpx
from typing import Optional
from datetime import datetime
from server.models import Agent, AgentStatus, HealthStatus


class HealthMonitor:
    """Agent 健康监控"""
    
    def __init__(self, registry, interval: int = 30, timeout: int = 10):
        self.registry = registry
        self.interval = interval
        self.timeout = timeout
        self._running = False
        self._task: Optional[asyncio.Task] = None
    
    async def check_agent(self, agent: Agent) -> HealthStatus:
        """检查单个 Agent 健康状态"""
        start_time = datetime.utcnow()
        
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                # 尝试访问 Agent 的健康检查端点
                response = await client.get(f"{agent.url}/health")
                
                if response.status_code == 200:
                    status = AgentStatus.ONLINE
                    error = None
                else:
                    status = AgentStatus.ERROR
                    error = f"HTTP {response.status_code}"
                    
        except httpx.TimeoutException:
            status = AgentStatus.OFFLINE
            error = "Connection timeout"
        except httpx.ConnectError:
            status = AgentStatus.OFFLINE
            error = "Connection failed"
        except Exception as e:
            status = AgentStatus.ERROR
            error = str(e)
        
        response_time = (datetime.utcnow() - start_time).total_seconds() * 1000
        
        # 更新注册表中的状态
        self.registry.update_status(agent.id, status, error)
        
        return HealthStatus(
            agent_id=agent.id,
            status=status,
            response_time_ms=response_time,
            error=error,
            timestamp=datetime.utcnow()
        )
    
    async def check_all(self) -> list[HealthStatus]:
        """检查所有 Agent"""
        tasks = []
        for agent in self.registry.list():
            if agent.enabled:
                tasks.append(self.check_agent(agent))
            else:
                tasks.append(asyncio.create_task(self._disabled_agent(agent.id)))
        
        return await asyncio.gather(*tasks)
    
    async def _disabled_agent(self, agent_id: str) -> HealthStatus:
        """处理已禁用的 Agent"""
        return HealthStatus(
            agent_id=agent_id,
            status=AgentStatus.OFFLINE,
            error="Agent is disabled"
        )
    
    async def _monitor_loop(self):
        """监控循环"""
        while self._running:
            try:
                await self.check_all()
            except Exception as e:
                print(f"Monitor error: {e}")
            
            await asyncio.sleep(self.interval)
    
    def start(self):
        """启动监控"""
        if not self._running:
            self._running = True
            self._task = asyncio.create_task(self._monitor_loop())
    
    def stop(self):
        """停止监控"""
        self._running = False
        if self._task:
            self._task.cancel()
    
    async def get_health(self, agent_id: str) -> Optional[HealthStatus]:
        """获取指定 Agent 的健康状态"""
        agent = self.registry.get(agent_id)
        if not agent:
            return None
        return await self.check_agent(agent)
