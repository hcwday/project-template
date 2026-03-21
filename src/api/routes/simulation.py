"""
시뮬레이션 API 라우트

MiroFish api/simulation.py 패턴:
- POST /create: 시뮬레이션 생성
- POST /{sim_id}/prepare: 설정 자동 생성
- POST /{sim_id}/run: 시뮬레이션 실행
- GET /{sim_id}: 상태 조회
- GET /{sim_id}/insights: 인사이트 추출
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from src.api.deps import get_config_generator, get_llm_client
from src.models.common import APIResponse
from src.models.simulation import SimulationState
from src.pipelines.swarm import SwarmEngine
from src.services.config_generator import ConfigGeneratorService
from src.utils.llm_client import LLMClient

router = APIRouter()

# 인메모리 시뮬레이션 저장소 (프로덕션에서는 DB 사용)
_simulations: dict[str, SimulationState] = {}


class CreateSimulationRequest(BaseModel):
    requirement: str
    document_text: str = ""
    entities: list[dict[str, Any]] = []


class RunSimulationRequest(BaseModel):
    initial_context: str = ""


@router.post("/create", response_model=APIResponse)
async def create_simulation(
    req: CreateSimulationRequest,
    config_gen: ConfigGeneratorService = Depends(get_config_generator),
) -> APIResponse:
    """시뮬레이션을 생성하고 설정을 자동 생성한다."""
    state = config_gen.generate_full_config(
        requirement=req.requirement,
        document_text=req.document_text,
        entities=req.entities,
    )
    _simulations[state.simulation_id] = state
    return APIResponse(
        data=state.model_dump(),
        meta={"simulation_id": state.simulation_id},
    )


@router.post("/{sim_id}/run", response_model=APIResponse)
async def run_simulation(
    sim_id: str,
    req: RunSimulationRequest,
    llm: LLMClient = Depends(get_llm_client),
) -> APIResponse:
    """시뮬레이션을 실행한다."""
    state = _simulations.get(sim_id)
    if not state:
        raise HTTPException(status_code=404, detail="시뮬레이션을 찾을 수 없습니다.")

    engine = SwarmEngine(llm=llm)
    state = await engine.run_simulation(
        state,
        requirement=state.config.get("events", {}).get("initial_trigger", ""),
        initial_context=req.initial_context,
    )
    _simulations[sim_id] = state
    return APIResponse(data=state.model_dump())


@router.get("/{sim_id}", response_model=APIResponse)
async def get_simulation(sim_id: str) -> APIResponse:
    """시뮬레이션 상태를 조회한다."""
    state = _simulations.get(sim_id)
    if not state:
        raise HTTPException(status_code=404, detail="시뮬레이션을 찾을 수 없습니다.")
    return APIResponse(data=state.model_dump())


@router.get("/{sim_id}/insights", response_model=APIResponse)
async def get_insights(
    sim_id: str,
    llm: LLMClient = Depends(get_llm_client),
) -> APIResponse:
    """시뮬레이션 결과에서 인사이트를 추출한다."""
    state = _simulations.get(sim_id)
    if not state:
        raise HTTPException(status_code=404, detail="시뮬레이션을 찾을 수 없습니다.")

    engine = SwarmEngine(llm=llm)
    insights = await engine.extract_insights(state)
    return APIResponse(data=[i.model_dump() for i in insights])
