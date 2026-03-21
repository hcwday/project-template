"""
지식 그래프 API 라우트

MiroFish api/graph.py 패턴:
- POST /ontology: 온톨로지 자동 생성
- POST /build: 텍스트 → 그래프 구축
- GET /{graph_id}: 그래프 데이터 조회
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.deps import get_graph_service
from src.models.common import APIResponse
from src.models.graph import Ontology
from src.services.graph import GraphBuilderService

router = APIRouter()


class OntologyRequest(BaseModel):
    text: str
    requirement: str
    additional_context: str = ""


class GraphBuildRequest(BaseModel):
    text: str
    ontology: dict[str, Any]
    graph_name: str = "Knowledge Graph"
    chunk_size: int = 500
    chunk_overlap: int = 50


@router.post("/ontology", response_model=APIResponse)
async def generate_ontology(
    req: OntologyRequest,
    service: GraphBuilderService = Depends(get_graph_service),
) -> APIResponse:
    """텍스트에서 온톨로지를 자동 생성한다."""
    ontology = service.generate_ontology(req.text, req.requirement)
    return APIResponse(data=ontology.model_dump())


@router.post("/build", response_model=APIResponse)
async def build_graph(
    req: GraphBuildRequest,
    service: GraphBuilderService = Depends(get_graph_service),
) -> APIResponse:
    """텍스트로부터 지식 그래프를 구축한다."""

    ontology = Ontology(**req.ontology)
    graph = service.build_graph(
        req.text,
        ontology,
        chunk_size=req.chunk_size,
        chunk_overlap=req.chunk_overlap,
    )
    return APIResponse(
        data=graph.model_dump(),
        meta={"graph_id": graph.graph_id},
    )
