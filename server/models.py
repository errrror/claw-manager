"""
Claw Manager - 数据模型定义
"""

from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List
from datetime import datetime
from enum import Enum


class AgentStatus(str, Enum):
    """Agent 状态枚举"""
    ONLINE = "online"
    OFFLINE = "offline"
    BUSY = "busy"
    ERROR = "error"
    UNKNOWN = "unknown"


class AgentType(str, Enum):
    """Agent 类型"""
    OPENCLAW = "openclaw"
    CLAUDE_CODE = "claude_code"
    CLAW_CODE = "claw_code"
    CUSTOM = "custom"


class AgentBase(BaseModel):
    """Agent 基础模型"""
    name: str = Field(..., description="Agent 名称")
    type: AgentType = Field(default=AgentType.OPENCLAW, description="Agent 类型")
    url: str = Field(..., description="Agent 服务地址")
    api_key: Optional[str] = Field(default="", description="API 密钥")
    enabled: bool = Field(default=True, description="是否启用")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="元数据")


class AgentCreate(AgentBase):
    """创建 Agent 请求"""
    pass


class AgentUpdate(BaseModel):
    """更新 Agent 请求"""
    name: Optional[str] = None
    type: Optional[AgentType] = None
    url: Optional[str] = None
    api_key: Optional[str] = None
    enabled: Optional[bool] = None
    metadata: Optional[Dict[str, Any]] = None


class Agent(AgentBase):
    """Agent 完整模型"""
    id: str = Field(..., description="唯一标识符")
    status: AgentStatus = Field(default=AgentStatus.UNKNOWN, description="状态")
    last_heartbeat: Optional[datetime] = Field(default=None, description="最后心跳时间")
    health_check_count: int = Field(default=0, description="健康检查次数")
    error_message: Optional[str] = Field(default=None, description="错误信息")
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class HealthStatus(BaseModel):
    """健康状态"""
    agent_id: str
    status: AgentStatus
    response_time_ms: Optional[float] = None
    error: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class CommandRequest(BaseModel):
    """命令请求"""
    command: str = Field(..., description="要执行的命令")
    timeout: int = Field(default=60, description="超时时间(秒)")
    async_execute: bool = Field(default=False, description="是否异步执行")


class CommandResponse(BaseModel):
    """命令响应"""
    agent_id: str
    command_id: str
    status: str
    result: Optional[Any] = None
    error: Optional[str] = None
    execution_time_ms: Optional[float] = None


class SystemStats(BaseModel):
    """系统统计"""
    total_agents: int
    online_agents: int
    offline_agents: int
    busy_agents: int
    error_agents: int
    uptime_seconds: float
