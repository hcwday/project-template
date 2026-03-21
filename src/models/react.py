"""
ReACT 파이프라인 모델 정의
MiroFish report_agent.py의 ReACT 루프 패턴
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class ReACTAction(StrEnum):
    """ReACT 행동 유형."""

    THOUGHT = "thought"
    TOOL_CALL = "tool_call"
    OBSERVATION = "observation"
    FINAL_ANSWER = "final_answer"


class ToolCall(BaseModel):
    """도구 호출 명세."""

    name: str
    parameters: dict[str, Any] = Field(default_factory=dict)


class ReACTStep(BaseModel):
    """ReACT 루프의 한 단계."""

    iteration: int
    action: ReACTAction
    content: str = ""
    tool_call: ToolCall | None = None
    tool_result: str | None = None


class ReACTResult(BaseModel):
    """ReACT 루프 최종 결과."""

    question: str
    final_answer: str = ""
    steps: list[ReACTStep] = Field(default_factory=list)
    tool_calls_count: int = 0
    tools_used: list[str] = Field(default_factory=list)
    success: bool = True
    error: str | None = None


class ToolDefinition(BaseModel):
    """사용 가능한 도구 정의."""

    name: str
    description: str
    parameters_schema: dict[str, Any] = Field(default_factory=dict)
