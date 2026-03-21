"""
멀티에이전트 시뮬레이션 모델 정의
MiroFish simulation_manager.py + simulation_runner.py 패턴
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class SimulationStatus(StrEnum):
    CREATED = "created"
    PREPARING = "preparing"
    READY = "ready"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPED = "stopped"
    COMPLETED = "completed"
    FAILED = "failed"


class AgentProfile(BaseModel):
    """시뮬레이션 에이전트 프로필."""

    agent_id: int
    name: str
    role: str = ""
    bio: str = ""
    personality: str = ""
    stance: str = "neutral"
    influence_weight: float = 1.0
    sentiment_bias: float = 0.0
    active_hours: list[int] = Field(default_factory=lambda: list(range(8, 23)))


class AgentAction(BaseModel):
    """에이전트 행동 기록."""

    round_num: int
    agent_id: int
    agent_name: str
    action_type: str
    content: str = ""
    target_agent_id: int | None = None
    timestamp: datetime = Field(default_factory=datetime.now)


class RoundSummary(BaseModel):
    """시뮬레이션 라운드 요약."""

    round_num: int
    actions_count: int = 0
    active_agents: list[int] = Field(default_factory=list)
    emergent_topics: list[str] = Field(default_factory=list)
    sentiment_distribution: dict[str, float] = Field(default_factory=dict)


class SimulationState(BaseModel):
    """시뮬레이션 전체 상태."""

    simulation_id: str
    status: SimulationStatus = SimulationStatus.CREATED
    total_rounds: int = 5
    current_round: int = 0
    agents: list[AgentProfile] = Field(default_factory=list)
    rounds: list[RoundSummary] = Field(default_factory=list)
    config: dict[str, Any] = Field(default_factory=dict)
    config_reasoning: str = ""
    error: str | None = None
    created_at: datetime = Field(default_factory=datetime.now)


class SimulationInsight(BaseModel):
    """시뮬레이션에서 도출된 인사이트."""

    topic: str
    description: str
    supporting_quotes: list[str] = Field(default_factory=list)
    agent_perspectives: dict[str, str] = Field(default_factory=dict)
    confidence: float = 0.0
