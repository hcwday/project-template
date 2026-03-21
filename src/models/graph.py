"""
GraphRAG 관련 모델 정의
MiroFish graph_builder.py + ontology_generator.py 패턴
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

# ── 온톨로지 ──


class AttributeDef(BaseModel):
    """엔티티/엣지 속성 정의."""

    name: str
    type: str = "text"
    description: str = ""


class EntityTypeDef(BaseModel):
    """엔티티 타입 정의."""

    name: str
    description: str = ""
    attributes: list[AttributeDef] = Field(default_factory=list)
    examples: list[str] = Field(default_factory=list)


class SourceTarget(BaseModel):
    source: str = "Entity"
    target: str = "Entity"


class EdgeTypeDef(BaseModel):
    """엣지(관계) 타입 정의."""

    name: str
    description: str = ""
    source_targets: list[SourceTarget] = Field(default_factory=list)
    attributes: list[AttributeDef] = Field(default_factory=list)


class Ontology(BaseModel):
    """자동 생성된 온톨로지."""

    entity_types: list[EntityTypeDef] = Field(default_factory=list)
    edge_types: list[EdgeTypeDef] = Field(default_factory=list)
    analysis_summary: str = ""


# ── 그래프 노드/엣지 ──


class GraphNode(BaseModel):
    """지식 그래프 노드."""

    uuid: str
    name: str
    labels: list[str] = Field(default_factory=list)
    summary: str = ""
    attributes: dict[str, Any] = Field(default_factory=dict)
    embedding: list[float] | None = None


class GraphEdge(BaseModel):
    """지식 그래프 엣지."""

    uuid: str
    name: str
    fact: str = ""
    source_node_uuid: str
    target_node_uuid: str
    source_node_name: str = ""
    target_node_name: str = ""
    attributes: dict[str, Any] = Field(default_factory=dict)
    created_at: str | None = None
    valid_at: str | None = None
    invalid_at: str | None = None
    expired_at: str | None = None

    @property
    def is_expired(self) -> bool:
        return self.expired_at is not None


class GraphInfo(BaseModel):
    """그래프 통계 정보."""

    graph_id: str
    node_count: int = 0
    edge_count: int = 0
    entity_types: list[str] = Field(default_factory=list)


class GraphData(BaseModel):
    """전체 그래프 데이터."""

    graph_id: str
    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)
    node_count: int = 0
    edge_count: int = 0
