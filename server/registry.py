"""
Claw Manager - Agent 注册表
管理所有已注册的 Agent
"""

import yaml
import uuid
from pathlib import Path
from typing import Dict, Optional, List
from datetime import datetime
from server.models import Agent, AgentCreate, AgentUpdate, AgentStatus


class AgentRegistry:
    """Agent 注册表"""
    
    def __init__(self, config_path: str = "config.yaml"):
        self.config_path = Path(config_path)
        self.agents: Dict[str, Agent] = {}
        self._load_config()
    
    def _load_config(self):
        """从配置文件加载 Agent"""
        if self.config_path.exists():
            with open(self.config_path, 'r') as f:
                config = yaml.safe_load(f)
            
            for agent_data in config.get('agents', []):
                agent = Agent(
                    id=agent_data.get('id', str(uuid.uuid4())[:8]),
                    name=agent_data.get('name', ''),
                    type=agent_data.get('type', 'openclaw'),
                    url=agent_data.get('url', ''),
                    api_key=agent_data.get('api_key', ''),
                    enabled=agent_data.get('enabled', True),
                    metadata=agent_data.get('metadata', {}),
                    status=AgentStatus.UNKNOWN
                )
                self.agents[agent.id] = agent
    
    def _save_config(self):
        """保存配置到文件"""
        config = {
            'agents': [
                {
                    'id': agent.id,
                    'name': agent.name,
                    'type': agent.type.value if hasattr(agent.type, 'value') else agent.type,
                    'url': agent.url,
                    'api_key': agent.api_key,
                    'enabled': agent.enabled,
                    'metadata': agent.metadata
                }
                for agent in self.agents.values()
            ]
        }
        
        with open(self.config_path, 'w') as f:
            yaml.dump(config, f, default_flow_style=False)
    
    def register(self, agent_data: AgentCreate) -> Agent:
        """注册新 Agent"""
        agent = Agent(
            id=str(uuid.uuid4())[:8],
            name=agent_data.name,
            type=agent_data.type,
            url=agent_data.url,
            api_key=agent_data.api_key or "",
            enabled=agent_data.enabled,
            metadata=agent_data.metadata,
            status=AgentStatus.UNKNOWN
        )
        self.agents[agent.id] = agent
        self._save_config()
        return agent
    
    def get(self, agent_id: str) -> Optional[Agent]:
        """获取 Agent"""
        return self.agents.get(agent_id)
    
    def list(self) -> List[Agent]:
        """列出所有 Agent"""
        return list(self.agents.values())
    
    def update(self, agent_id: str, update_data: AgentUpdate) -> Optional[Agent]:
        """更新 Agent"""
        agent = self.agents.get(agent_id)
        if not agent:
            return None
        
        update_dict = update_data.model_dump(exclude_unset=True)
        for key, value in update_dict.items():
            if hasattr(agent, key):
                setattr(agent, key, value)
        
        agent.updated_at = datetime.utcnow()
        self._save_config()
        return agent
    
    def delete(self, agent_id: str) -> bool:
        """删除 Agent"""
        if agent_id in self.agents:
            del self.agents[agent_id]
            self._save_config()
            return True
        return False
    
    def update_status(self, agent_id: str, status: AgentStatus, error_message: Optional[str] = None):
        """更新 Agent 状态"""
        agent = self.agents.get(agent_id)
        if agent:
            agent.status = status
            agent.last_heartbeat = datetime.utcnow()
            agent.error_message = error_message
            agent.health_check_count += 1
    
    def get_stats(self) -> Dict:
        """获取统计信息"""
        stats = {
            'total': len(self.agents),
            'online': 0,
            'offline': 0,
            'busy': 0,
            'error': 0,
            'unknown': 0
        }
        for agent in self.agents.values():
            stats[agent.status.value] = stats.get(agent.status.value, 0) + 1
        return stats
