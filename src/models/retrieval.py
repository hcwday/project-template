"""
다층 검색 전략 모델 정의
MiroFish zep_tools.py 패턴: InsightForge / Panorama / Quick
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class SearchResult(BaseModel):
    """기본 검색 결과."""

    query: str
    facts: list[str] = Field(default_factory=list)
    total_count: int = 0

    def to_text(self) -> str:
        parts = [f"검색 쿼리: {self.query}", f"결과 {self.total_count}건"]
        for i, fact in enumerate(self.facts, 1):
            parts.append(f"{i}. {fact}")
        return "\n".join(parts)


class InsightForgeResult(BaseModel):
    """깊이 검색 결과: 질문 분해 → 서브쿼리 병렬 검색 → 종합."""

    query: str
    context: str = ""
    sub_queries: list[str] = Field(default_factory=list)
    semantic_facts: list[str] = Field(default_factory=list)
    entity_insights: list[dict[str, Any]] = Field(default_factory=list)
    relationship_chains: list[str] = Field(default_factory=list)
    total_facts: int = 0
    total_entities: int = 0
    total_relationships: int = 0

    def to_text(self) -> str:
        parts = [
            "## 깊이 분석 결과",
            f"분석 질문: {self.query}",
            "\n### 통계",
            f"- 관련 사실: {self.total_facts}건",
            f"- 관련 엔티티: {self.total_entities}개",
            f"- 관계 체인: {self.total_relationships}건",
        ]
        if self.sub_queries:
            parts.append("\n### 분해된 서브 질문")
            for i, sq in enumerate(self.sub_queries, 1):
                parts.append(f"{i}. {sq}")
        if self.semantic_facts:
            parts.append("\n### 핵심 사실")
            for i, fact in enumerate(self.semantic_facts, 1):
                parts.append(f'{i}. "{fact}"')
        if self.entity_insights:
            parts.append("\n### 핵심 엔티티")
            for entity in self.entity_insights:
                parts.append(f"- **{entity.get('name', '?')}** ({entity.get('type', '엔티티')})")
                if entity.get("summary"):
                    parts.append(f'  요약: "{entity["summary"]}"')
        if self.relationship_chains:
            parts.append("\n### 관계 체인")
            for chain in self.relationship_chains:
                parts.append(f"- {chain}")
        return "\n".join(parts)


class PanoramaResult(BaseModel):
    """넓이 검색 결과: 전체 그래프 순회 + 시간 변화 추적."""

    query: str
    active_facts: list[str] = Field(default_factory=list)
    historical_facts: list[str] = Field(default_factory=list)
    entities: list[dict[str, Any]] = Field(default_factory=list)
    total_nodes: int = 0
    total_edges: int = 0
    active_count: int = 0
    historical_count: int = 0

    def to_text(self) -> str:
        parts = [
            "## 전체 전경 검색 결과",
            f"쿼리: {self.query}",
            "\n### 통계",
            f"- 총 노드: {self.total_nodes}",
            f"- 총 엣지: {self.total_edges}",
            f"- 현재 유효 사실: {self.active_count}건",
            f"- 과거/만료 사실: {self.historical_count}건",
        ]
        if self.active_facts:
            parts.append("\n### 현재 유효 사실")
            for i, fact in enumerate(self.active_facts, 1):
                parts.append(f'{i}. "{fact}"')
        if self.historical_facts:
            parts.append("\n### 과거/만료 사실")
            for i, fact in enumerate(self.historical_facts, 1):
                parts.append(f'{i}. "{fact}"')
        return "\n".join(parts)
