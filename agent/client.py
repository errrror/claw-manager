"""
Claw Manager - Agent 客户端
部署在每个 Agent 机器上，向管理服务器报告状态
"""

import asyncio
import json
import uuid
import platform
import psutil
from typing import Optional
import httpx
import argparse


class AgentClient:
    """Agent 客户端 - 向管理服务器注册并发送心跳"""
    
    def __init__(
        self,
        server_url: str,
        agent_name: str,
        agent_type: str = "openclaw",
        api_key: str = "",
        heartbeat_interval: int = 30
    ):
        self.server_url = server_url.rstrip('/')
        self.agent_name = agent_name
        self.agent_type = agent_type
        self.api_key = api_key
        self.heartbeat_interval = heartbeat_interval
        self.agent_id: Optional[str] = None
        self._running = False
        self._task: Optional[asyncio.Task] = None
    
    async def register(self) -> bool:
        """向服务器注册 Agent"""
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.post(
                    f"{self.server_url}/api/agents",
                    json={
                        "name": self.agent_name,
                        "type": self.agent_type,
                        "url": f"http://localhost:3000",  # Agent 自身地址
                        "api_key": self.api_key,
                        "enabled": True,
                        "metadata": self._get_system_info()
                    }
                )
                
                if response.status_code == 200:
                    data = response.json()
                    self.agent_id = data['id']
                    print(f"Registered as agent: {self.agent_id}")
                    return True
                else:
                    print(f"Registration failed: {response.status_code}")
                    return False
                    
        except Exception as e:
            print(f"Registration error: {e}")
            return False
    
    def _get_system_info(self) -> dict:
        """获取系统信息"""
        return {
            "hostname": platform.node(),
            "platform": platform.system(),
            "platform_release": platform.release(),
            "cpu_count": psutil.cpu_count(),
            "memory_total_gb": round(psutil.virtual_memory().total / (1024**3), 2),
            "python_version": platform.python_version()
        }
    
    async def send_heartbeat(self):
        """发送心跳"""
        if not self.agent_id:
            return
        
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                await client.get(f"{self.server_url}/api/agents/{self.agent_id}/health")
        except Exception as e:
            print(f"Heartbeat error: {e}")
    
    async def report_status(self, status: str, message: str = ""):
        """报告状态"""
        if not self.agent_id:
            return
        
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                await client.put(
                    f"{self.server_url}/api/agents/{self.agent_id}",
                    json={"metadata": {"status": status, "message": message}}
                )
        except Exception as e:
            print(f"Status report error: {e}")
    
    async def execute_command(self, command_data: dict) -> dict:
        """执行命令（供管理服务器调用）"""
        command = command_data.get('command', '')
        
        # 这里应该调用实际的 OpenClaw 执行逻辑
        # 目前是模拟响应
        return {
            "status": "success",
            "command": command,
            "output": f"Executed: {command}"
        }
    
    async def _heartbeat_loop(self):
        """心跳循环"""
        while self._running:
            try:
                await self.send_heartbeat()
            except Exception as e:
                print(f"Heartbeat error: {e}")
            
            await asyncio.sleep(self.heartbeat_interval)
    
    async def start(self):
        """启动客户端"""
        self._running = True
        
        # 注册到服务器
        if not await self.register():
            print("Failed to register, will retry...")
        
        # 启动心跳
        self._task = asyncio.create_task(self._heartbeat_loop())
    
    def stop(self):
        """停止客户端"""
        self._running = False
        if self._task:
            self._task.cancel()


async def main():
    parser = argparse.ArgumentParser(description="Claw Manager Agent Client")
    parser.add_argument("--server", default="http://localhost:8080", help="Manager server URL")
    parser.add_argument("--name", required=True, help="Agent name")
    parser.add_argument("--type", default="openclaw", help="Agent type")
    parser.add_argument("--api-key", default="", help="API key")
    parser.add_argument("--interval", type=int, default=30, help="Heartbeat interval (seconds)")
    
    args = parser.parse_args()
    
    client = AgentClient(
        server_url=args.server,
        agent_name=args.name,
        agent_type=args.type,
        api_key=args.api_key,
        heartbeat_interval=args.interval
    )
    
    await client.start()
    
    # 保持运行
    try:
        while True:
            await asyncio.sleep(1)
    except KeyboardInterrupt:
        client.stop()


if __name__ == "__main__":
    asyncio.run(main())
