"""다층 검색 전략 테스트."""

import pytest

from src.models.graph import GraphData, GraphEdge, GraphNode
from src.models.retrieval import InsightForgeResult, PanoramaResult, SearchResult


class TestSearchResult:
    def test_to_text(self):
        result = SearchResult(
            query="테스트 쿼리",
            facts=["사실 1", "사실 2"],
            total_count=2,
        )
        text = result.to_text()
        assert "테스트 쿼리" in text
        assert "사실 1" in text
        assert "2건" in text


class TestInsightForgeResult:
    def test_to_text_with_all_fields(self):
        result = InsightForgeResult(
            query="분석 질문",
            sub_queries=["서브1", "서브2"],
            semantic_facts=["핵심 사실"],
            entity_insights=[{"name": "엔티티A", "type": "Person", "summary": "요약"}],
            relationship_chains=["A -> B -> C"],
            total_facts=1,
            total_entities=1,
            total_relationships=1,
        )
        text = result.to_text()
        assert "분석 질문" in text
        assert "서브1" in text
        assert "핵심 사실" in text
        assert "엔티티A" in text

    def test_to_text_empty(self):
        result = InsightForgeResult(query="빈 결과")
        text = result.to_text()
        assert "빈 결과" in text
        assert "0건" in text


class TestPanoramaResult:
    def test_to_text(self):
        result = PanoramaResult(
            query="전경 쿼리",
            active_facts=["유효 사실"],
            historical_facts=["과거 사실"],
            total_nodes=10,
            total_edges=15,
            active_count=1,
            historical_count=1,
        )
        text = result.to_text()
        assert "전경 쿼리" in text
        assert "유효 사실" in text
        assert "과거 사실" in text
        assert "10" in text


class TestRetrievalWithGraphData:
    """그래프 데이터 기반 검색 테스트."""

    @pytest.fixture
    def sample_graph(self) -> GraphData:
        nodes = [
            GraphNode(uuid="n1", name="서울대학교", labels=["University"], summary="국립대학"),
            GraphNode(uuid="n2", name="김교수", labels=["Professor"], summary="컴퓨터공학과"),
            GraphNode(uuid="n3", name="이학생", labels=["Student"], summary="대학원생"),
        ]
        edges = [
            GraphEdge(
                uuid="e1", name="WORKS_AT", fact="김교수는 서울대학교에서 근무한다",
                source_node_uuid="n2", target_node_uuid="n1",
                source_node_name="김교수", target_node_name="서울대학교",
            ),
            GraphEdge(
                uuid="e2", name="STUDIES_AT", fact="이학생은 서울대학교에서 공부한다",
                source_node_uuid="n3", target_node_uuid="n1",
                source_node_name="이학생", target_node_name="서울대학교",
                expired_at="2024-06-01",
            ),
        ]
        return GraphData(
            graph_id="test_graph",
            nodes=nodes,
            edges=edges,
            node_count=3,
            edge_count=2,
        )

    def test_graph_data_structure(self, sample_graph: GraphData):
        assert sample_graph.node_count == 3
        assert sample_graph.edge_count == 2
        assert sample_graph.edges[1].is_expired is True
