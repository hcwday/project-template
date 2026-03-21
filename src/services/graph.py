"""
GraphRAG 지식 그래프 서비스

MiroFish graph_builder.py + ontology_generator.py 핵심 패턴:
1. LLM 기반 온톨로지 자동 생성 (엔티티 10개 + 관계 6~10개)
2. 텍스트 → 청크 분할 → 그래프 구축
3. 엔티티/관계 추출 + 벡터 임베딩 결합
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

from src.config import get_settings
from src.models.graph import (
    AttributeDef,
    EdgeTypeDef,
    EntityTypeDef,
    GraphData,
    GraphEdge,
    GraphInfo,
    GraphNode,
    Ontology,
    SourceTarget,
)
from src.utils.llm_client import LLMClient
from src.utils.logger import get_logger

logger = get_logger("graph")

# ── 온톨로지 생성 프롬프트 ──

ONTOLOGY_SYSTEM_PROMPT = """\
너는 지식 그래프 온톨로지 설계 전문가다.
주어진 텍스트와 요구사항을 분석하여 엔티티 타입과 관계 타입을 설계한다.

**반드시 유효한 JSON만 출력하라. 다른 텍스트는 출력하지 마라.**

## 설계 원칙

### 엔티티 타입 (정확히 10개)
- 8개: 텍스트 내용에 맞는 구체적 타입
- 2개: 폴백 타입 (Person, Organization) — 반드시 마지막 2개

엔티티는 현실에서 행동하고 발화할 수 있는 주체여야 한다:
✅ 개인, 기업, 조직, 기관, 미디어
❌ 추상 개념, 주제, 관점, 감정

### 관계 타입 (6~10개)
- 엔티티 간 실제 상호작용을 반영
- source_targets로 허용 조합 명시

### 속성
- 엔티티당 1~3개 핵심 속성
- 예약어 금지: name, uuid, group_id, created_at, summary

## 출력 형식
```json
{
    "entity_types": [
        {
            "name": "PascalCase 영문 타입명",
            "description": "100자 이내 영문 설명",
            "attributes": [{"name": "snake_case", "type": "text", "description": "설명"}],
            "examples": ["예시1", "예시2"]
        }
    ],
    "edge_types": [
        {
            "name": "UPPER_SNAKE_CASE",
            "description": "100자 이내 영문 설명",
            "source_targets": [{"source": "타입A", "target": "타입B"}],
            "attributes": []
        }
    ],
    "analysis_summary": "분석 요약 (한국어)"
}
```"""

ONTOLOGY_USER_TEMPLATE = """\
## 분석 요구사항
{requirement}

## 문서 내용
{text}

위 내용을 분석하여 온톨로지를 설계하라.
규칙: 엔티티 정확히 10개, 관계 6~10개, 마지막 2개는 Person/Organization 폴백."""


# ── 엔티티 추출 프롬프트 ──

EXTRACT_SYSTEM_PROMPT = """\
너는 텍스트에서 엔티티와 관계를 추출하는 전문가다.
주어진 온톨로지 정의에 따라 텍스트에서 엔티티와 관계를 추출한다.

**반드시 유효한 JSON만 출력하라.**

출력 형식:
```json
{
    "nodes": [
        {"name": "엔티티명", "type": "엔티티타입", "summary": "요약", "attributes": {}}
    ],
    "edges": [
        {
            "source": "소스 엔티티명",
            "target": "타겟 엔티티명",
            "relation": "관계타입",
            "fact": "관계를 설명하는 사실 문장"
        }
    ]
}
```"""

EXTRACT_USER_TEMPLATE = """\
## 온톨로지 정의
엔티티 타입: {entity_types}
관계 타입: {edge_types}

## 텍스트
{text}

위 텍스트에서 온톨로지에 정의된 엔티티와 관계를 추출하라."""


class TextProcessor:
    """텍스트 분할 유틸리티."""

    @staticmethod
    def split_text(
        text: str,
        chunk_size: int = 500,
        overlap: int = 50,
    ) -> list[str]:
        """텍스트를 겹치는 청크로 분할한다."""
        if len(text) <= chunk_size:
            return [text]

        chunks: list[str] = []
        start = 0
        while start < len(text):
            end = start + chunk_size
            chunk = text[start:end]

            # 문장 경계에서 자르기 시도
            if end < len(text):
                for sep in ["。", ".", "\n", "!", "?", "！", "？"]:
                    last_sep = chunk.rfind(sep)
                    if last_sep > chunk_size * 0.5:
                        chunk = chunk[: last_sep + 1]
                        end = start + last_sep + 1
                        break

            chunks.append(chunk.strip())
            start = end - overlap

        return [c for c in chunks if c]


class GraphBuilderService:
    """
    지식 그래프 구축 서비스.

    MiroFish 5단계 워크플로우:
    ① 온톨로지 생성 → ② 텍스트 분할 → ③ 엔티티/관계 추출
    → ④ 그래프 구축 → ⑤ 통계 반환
    """

    def __init__(self, llm: LLMClient | None = None) -> None:
        self._llm = llm or LLMClient()
        self._settings = get_settings()

    # ── 1. 온톨로지 자동 생성 ──

    def generate_ontology(
        self,
        text: str,
        requirement: str,
    ) -> Ontology:
        """
        LLM을 사용하여 텍스트에서 온톨로지를 자동 생성한다.

        MiroFish ontology_generator.py 패턴:
        - 텍스트 + 요구사항 → LLM → 온톨로지 JSON
        - 폴백 타입(Person/Organization) 보장
        - 최대 엔티티/관계 수 제한
        """
        logger.info("generating_ontology", text_length=len(text))

        # 텍스트가 너무 길면 앞부분만 사용
        max_len = 50000
        truncated = text[:max_len] if len(text) > max_len else text

        user_msg = ONTOLOGY_USER_TEMPLATE.format(
            requirement=requirement, text=truncated
        )

        raw = self._llm.chat_json(
            [{"role": "user", "content": user_msg}],
            system=ONTOLOGY_SYSTEM_PROMPT,
            temperature=0.3,
            max_tokens=4096,
        )

        ontology = self._validate_ontology(raw)
        logger.info(
            "ontology_generated",
            entity_types=len(ontology.entity_types),
            edge_types=len(ontology.edge_types),
        )
        return ontology

    # ── 2. 그래프 구축 ──

    def build_graph(
        self,
        text: str,
        ontology: Ontology,
        *,
        graph_id: str | None = None,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
        progress_callback: Callable[[str, int], None] | None = None,
    ) -> GraphData:
        """
        텍스트를 청크로 분할하고 엔티티/관계를 추출하여 그래프를 구축한다.

        MiroFish graph_builder.py 핵심 흐름:
        ① 텍스트 분할 → ② 청크별 엔티티/관계 추출 → ③ 노드/엣지 통합 → ④ 그래프 반환
        """
        gid = graph_id or f"graph_{uuid.uuid4().hex[:12]}"
        cs = chunk_size or self._settings.graph_chunk_size
        co = chunk_overlap or self._settings.graph_chunk_overlap

        if progress_callback:
            progress_callback("텍스트 분할 중...", 5)

        chunks = TextProcessor.split_text(text, cs, co)
        total = len(chunks)
        logger.info("graph_build_start", graph_id=gid, chunks=total)

        if progress_callback:
            progress_callback(f"텍스트를 {total}개 청크로 분할 완료", 10)

        # 엔티티 타입/관계 타입 이름 리스트
        entity_type_names = [et.name for et in ontology.entity_types]
        edge_type_names = [et.name for et in ontology.edge_types]

        all_nodes: dict[str, GraphNode] = {}  # name → node (중복 제거)
        all_edges: list[GraphEdge] = []

        for i, chunk in enumerate(chunks):
            pct = 10 + int((i / total) * 80)
            if progress_callback:
                progress_callback(f"청크 {i + 1}/{total} 처리 중...", pct)

            try:
                extracted = self._extract_entities(
                    chunk, entity_type_names, edge_type_names
                )
            except Exception as e:
                logger.warning("chunk_extraction_failed", chunk_idx=i, error=str(e))
                continue

            # 노드 통합
            for node_data in extracted.get("nodes", []):
                name = node_data.get("name", "")
                if not name:
                    continue
                if name not in all_nodes:
                    all_nodes[name] = GraphNode(
                        uuid=uuid.uuid4().hex[:16],
                        name=name,
                        labels=[node_data.get("type", "Entity")],
                        summary=node_data.get("summary", ""),
                        attributes=node_data.get("attributes", {}),
                    )

            # 엣지 추가
            for edge_data in extracted.get("edges", []):
                src_name = edge_data.get("source", "")
                tgt_name = edge_data.get("target", "")
                if not src_name or not tgt_name:
                    continue

                # 소스/타겟 노드가 없으면 자동 생성
                for n in [src_name, tgt_name]:
                    if n not in all_nodes:
                        all_nodes[n] = GraphNode(
                            uuid=uuid.uuid4().hex[:16],
                            name=n,
                            labels=["Entity"],
                        )

                all_edges.append(GraphEdge(
                    uuid=uuid.uuid4().hex[:16],
                    name=edge_data.get("relation", "RELATED_TO"),
                    fact=edge_data.get("fact", ""),
                    source_node_uuid=all_nodes[src_name].uuid,
                    target_node_uuid=all_nodes[tgt_name].uuid,
                    source_node_name=src_name,
                    target_node_name=tgt_name,
                ))

        if progress_callback:
            progress_callback("그래프 구축 완료", 100)

        nodes_list = list(all_nodes.values())
        graph = GraphData(
            graph_id=gid,
            nodes=nodes_list,
            edges=all_edges,
            node_count=len(nodes_list),
            edge_count=len(all_edges),
        )

        logger.info(
            "graph_build_complete",
            graph_id=gid,
            nodes=graph.node_count,
            edges=graph.edge_count,
        )
        return graph

    def get_graph_info(self, graph: GraphData) -> GraphInfo:
        """그래프 통계 정보를 반환한다."""
        entity_types: set[str] = set()
        for node in graph.nodes:
            for label in node.labels:
                if label not in ("Entity", "Node"):
                    entity_types.add(label)

        return GraphInfo(
            graph_id=graph.graph_id,
            node_count=graph.node_count,
            edge_count=graph.edge_count,
            entity_types=sorted(entity_types),
        )

    # ── 내부 메서드 ──

    def _extract_entities(
        self,
        text: str,
        entity_types: list[str],
        edge_types: list[str],
    ) -> dict[str, Any]:
        """청크에서 엔티티와 관계를 추출한다."""
        user_msg = EXTRACT_USER_TEMPLATE.format(
            entity_types=", ".join(entity_types),
            edge_types=", ".join(edge_types),
            text=text,
        )

        return self._llm.chat_json(
            [{"role": "user", "content": user_msg}],
            system=EXTRACT_SYSTEM_PROMPT,
            temperature=0.1,
            max_tokens=2048,
        )

    def _validate_ontology(self, raw: dict[str, Any]) -> Ontology:
        """온톨로지 결과를 검증하고 폴백 타입을 보장한다."""
        max_et = self._settings.ontology_max_entity_types
        max_edge = self._settings.ontology_max_edge_types

        entity_types = []
        for et in raw.get("entity_types", []):
            entity_types.append(EntityTypeDef(
                name=et.get("name", "Unknown"),
                description=et.get("description", "")[:100],
                attributes=[
                    AttributeDef(**a) for a in et.get("attributes", [])
                ],
                examples=et.get("examples", []),
            ))

        edge_types = []
        for edge in raw.get("edge_types", []):
            edge_types.append(EdgeTypeDef(
                name=edge.get("name", "RELATED"),
                description=edge.get("description", "")[:100],
                source_targets=[
                    SourceTarget(**st) for st in edge.get("source_targets", [])
                ],
                attributes=[
                    AttributeDef(**a) for a in edge.get("attributes", [])
                ],
            ))

        # 폴백 타입 보장
        existing_names = {et.name for et in entity_types}
        fallbacks = []
        if "Person" not in existing_names:
            fallbacks.append(EntityTypeDef(
                name="Person",
                description="Any individual person not fitting other types.",
                attributes=[
                    AttributeDef(name="full_name", type="text", description="Full name"),
                    AttributeDef(name="role", type="text", description="Role or occupation"),
                ],
            ))
        if "Organization" not in existing_names:
            fallbacks.append(EntityTypeDef(
                name="Organization",
                description="Any organization not fitting other types.",
                attributes=[
                    AttributeDef(name="org_name", type="text", description="Organization name"),
                    AttributeDef(name="org_type", type="text", description="Type of organization"),
                ],
            ))

        if fallbacks:
            slots_needed = len(fallbacks)
            if len(entity_types) + slots_needed > max_et:
                entity_types = entity_types[: max_et - slots_needed]
            entity_types.extend(fallbacks)

        entity_types = entity_types[:max_et]
        edge_types = edge_types[:max_edge]

        return Ontology(
            entity_types=entity_types,
            edge_types=edge_types,
            analysis_summary=raw.get("analysis_summary", ""),
        )
