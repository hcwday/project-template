"""
공통 모델 정의
MiroFish 패턴: 모든 태스크에 상태 추적 + 비동기 진행률 콜백
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class TaskStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class TaskInfo(BaseModel):
    """비동기 작업 추적 모델."""

    task_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:16])
    task_type: str = ""
    status: TaskStatus = TaskStatus.PENDING
    progress: int = 0
    message: str = ""
    result: dict[str, Any] | None = None
    error: str | None = None
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class APIResponse(BaseModel):
    """일관된 API 응답 포맷."""

    data: Any = None
    error: str | None = None
    meta: dict[str, Any] = Field(default_factory=dict)
