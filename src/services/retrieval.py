"""
다층 검색 전략 서비스

MiroFish zep_tools.py 핵심 패턴:
1. InsightForge (깊이): 질문 분해 → 서브쿼리 병렬 검색 → 종합
2. PanoramaSearch (넓이): 전체 그래프 순회 + 시간 변화 추적
3. QuickSearch (속도): 단일 팩트 빠른 검증

Qdrant 벡터 DB + 지식 그래프 결합
"""

from __future__ import annotations

from typing import Any

from src.models.graph import GraphData, GraphEdge
from src.models.retrieval import InsightForgeResult, PanoramaResult, SearchResult
from src.utils.llm_client import LLMClient
from src.utils.logger import get_logger

logger = get_logger("retrieval")

# ── 질문 분해 프롬프트 ──

DECOMPOSE_PROMPT = """\
주어진 질문을 분석하기 위한 3~5개의 서브 질문으로 분해하라.
각 서브 질문은 서로 다른 관점에서 원래 질문을 탐색해야 한다.

원래 질문: {query}
맥락: {context}

JSON 배열로만 출력하라:
["서브질문1", "서브질문2", "서브질문3"]"""


class RetrievalService:
    """
    다층 검색 전략 서비스.

    3가지 검색 모드를 제공하여 ReACT 에이전트가
    상황에 맞는 검색 도구를 선택할 수 있게 한다.
    """

    def __init__(
        self,
        llm: LLMClient | None = None,
        graph_data: GraphData | None = None,
    ) -> None:
        self._llm = llm or LLMClient()
        self._graph = graph_data

    def set_graph(self, graph_data: GraphData) -> None:
        """활성 그래프를 설정한다."""
        self._graph = graph_data

    # ── 1. InsightForge (깊이 검색) ──

    async def insight_forge(
        self,
        query: str,
        context: str = "",
    ) -> InsightForgeResult:
        """
        깊이 검색: 질문을 자동 분해 → 서브쿼리별 다차원 검색 → 결과 종합.

        MiroFish InsightForge 패턴:
        - LLM이 질문을 3~5개 서브 질문으로 분해
        - 각 서브 질문에 대해 병렬 검색 수행
        - 시맨틱 사실, 엔티티 인사이트, 관계 체인을 종합
        """
        logger.info("insight_forge_start", query=query)

        # 1) 질문 분해
        sub_queries = self._decompose_question(query, context)

        # 2) 서브쿼리별 병렬 검색
        all_facts: list[str] = []
        entity_insights: list[dict[str, Any]] = []
        relationship_chains: list[str] = []

        for sq in sub_queries:
            result = self._search_graph(sq)
            all_facts.extend(result.facts)

        # 3) 엔티티 인사이트 수집
        if self._graph:
            for node in self._graph.nodes:
                relevance = self._compute_relevance(node.name, query, sub_queries)
                if relevance > 0.3:
                    entity_insights.append({
                        "name": node.name,
                        "type": node.labels[0] if node.labels else "Entity",
                        "summary": node.summary,
                        "related_facts": [
                            e.fact for e in self._graph.edges
                            if e.source_node_uuid == node.uuid or e.target_node_uuid == node.uuid
                        ],
                    })

            # 4) 관계 체인 추출
            for edge in self._graph.edges:
                if self._is_relevant_edge(edge, query):
                    src, tgt = edge.source_node_name, edge.target_node_name
                    chain = f"{src} --[{edge.name}]--> {tgt}: {edge.fact}"
                    relationship_chains.append(chain)

        # 중복 제거
        unique_facts = list(dict.fromkeys(all_facts))

        result = InsightForgeResult(
            query=query,
            context=context,
            sub_queries=sub_queries,
            semantic_facts=unique_facts,
            entity_insights=entity_insights,
            relationship_chains=relationship_chains,
            total_facts=len(unique_facts),
            total_entities=len(entity_insights),
            total_relationships=len(relationship_chains),
        )

        logger.info(
            "insight_forge_complete",
            facts=result.total_facts,
            entities=result.total_entities,
        )
        return result

    # ── 2. PanoramaSearch (넓이 검색) ──

    async def panorama_search(self, query: str) -> PanoramaResult:
        """
        넓이 검색: 전체 그래프 순회 + 유효/만료 사실 구분.

        MiroFish PanoramaSearch 패턴:
        - 모든 노드와 엣지를 순회
        - 유효한 사실과 만료된 사실을 구분
        - 시간에 따른 변화 추적
        """
        logger.info("panorama_search_start", query=query)

        if not self._graph:
            return PanoramaResult(query=query)

        active_facts: list[str] = []
        historical_facts: list[str] = []
        entities: list[dict[str, Any]] = []

        # 모든 엣지 순회
        for edge in self._graph.edges:
            if edge.is_expired:
                historical_facts.append(f"[만료] {edge.fact}")
            else:
                active_facts.append(edge.fact)

        # 관련 엔티티 수집
        for node in self._graph.nodes:
            entities.append({
                "name": node.name,
                "type": node.labels[0] if node.labels else "Entity",
                "summary": node.summary,
            })

        result = PanoramaResult(
            query=query,
            active_facts=active_facts,
            historical_facts=historical_facts,
            entities=entities,
            total_nodes=len(self._graph.nodes),
            total_edges=len(self._graph.edges),
            active_count=len(active_facts),
            historical_count=len(historical_facts),
        )

        logger.info(
            "panorama_complete",
            active=result.active_count,
            historical=result.historical_count,
        )
        return result

    # ── 3. QuickSearch (속도 검색) ──

    async def quick_search(self, query: str) -> SearchResult:
        """
        빠른 검색: 단일 팩트 검증용 경량 검색.

        MiroFish QuickSearch 패턴:
        - 키워드 매칭 기반 빠른 검색
        - 상위 N개 결과만 반환
        """
        logger.info("quick_search", query=query)
        return self._search_graph(query, max_results=10)

    # ── 도구 실행기 (ReACT 연동) ──

    async def execute_tool(self, tool_name: str, params: dict[str, Any]) -> str:
        """ReACT 엔진에서 호출하는 도구 실행기."""
        query = params.get("query", "")

        if tool_name == "insight_forge":
            result = await self.insight_forge(query, params.get("context", ""))
            return result.to_text()
        elif tool_name == "panorama_search":
            result = await self.panorama_search(query)
            return result.to_text()
        elif tool_name == "quick_search":
            result = await self.quick_search(query)
            return result.to_text()
        else:
            return f"[오류] 알 수 없는 도구: {tool_name}"

    # ── 내부 메서드 ──

    def _decompose_question(self, query: str, context: str = "") -> list[str]:
        """LLM을 사용하여 질문을 서브 질문으로 분해한다."""
        prompt = DECOMPOSE_PROMPT.format(query=query, context=context or "없음")
        try:
            result = self._llm.chat_json(
                [{"role": "user", "content": prompt}],
                temperature=0.3,
            )
            if isinstance(result, list):
                return result[:5]
            return [query]
        except Exception:
            logger.warning("decompose_failed", query=query)
            return [query]

    def _search_graph(self, query: str, max_results: int = 20) -> SearchResult:
        """그래프에서 키워드 기반 검색을 수행한다."""
        if not self._graph:
            return SearchResult(query=query)

        query_lower = query.lower()
        facts: list[str] = []

        for edge in self._graph.edges:
            if (
                query_lower in edge.fact.lower()
                or query_lower in edge.name.lower()
                or query_lower in edge.source_node_name.lower()
                or query_lower in edge.target_node_name.lower()
            ):
                facts.append(edge.fact)
                if len(facts) >= max_results:
                    break

        return SearchResult(
            query=query,
            facts=facts,
            total_count=len(facts),
        )

    def _compute_relevance(
        self, entity_name: str, query: str, sub_queries: list[str]
    ) -> float:
        """엔티티와 쿼리 간 단순 관련도를 계산한다."""
        name_lower = entity_name.lower()
        score = 0.0
        if name_lower in query.lower():
            score += 0.5
        for sq in sub_queries:
            if name_lower in sq.lower():
                score += 0.2
        return min(score, 1.0)

    def _is_relevant_edge(self, edge: GraphEdge, query: str) -> bool:
        """엣지가 쿼리와 관련 있는지 판단한다."""
        query_lower = query.lower()
        return (
            query_lower in edge.fact.lower()
            or query_lower in edge.source_node_name.lower()
            or query_lower in edge.target_node_name.lower()
        )


# ── ReACT 도구 정의 ──

RETRIEVAL_TOOLS = [
    {
        "name": "insight_forge",
        "description": (
            "【깊이 검색 - 가장 강력한 분석 도구】\n"
            "질문을 자동으로 서브 질문으로 분해하고, 다차원에서 검색하여\n"
            "시맨틱 사실, 엔티티 인사이트, 관계 체인을 종합 제공한다.\n"
            "파라미터: query (검색 질문), context (선택: 추가 맥락)"
        ),
    },
    {
        "name": "panorama_search",
        "description": (
            "【넓이 검색 - 전체 전경 파악】\n"
            "전체 그래프를 순회하여 현재 유효한 사실과\n"
            "과거/만료된 사실을 구분하여 제공한다.\n"
            "시간에 따른 변화를 추적할 때 유용하다.\n"
            "파라미터: query (검색 질문)"
        ),
    },
    {
        "name": "quick_search",
        "description": (
            "【빠른 검색 - 사실 검증용】\n"
            "키워드 기반 경량 검색으로 특정 사실을 빠르게 확인한다.\n"
            "파라미터: query (검색 질문)"
        ),
    },
]
