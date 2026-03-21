"""GraphRAG 서비스 테스트."""


from src.models.graph import (
    AttributeDef,
    EdgeTypeDef,
    EntityTypeDef,
    GraphEdge,
    GraphNode,
    Ontology,
    SourceTarget,
)
from src.services.graph import TextProcessor


class TestTextProcessor:
    def test_short_text_no_split(self):
        text = "짧은 텍스트"
        chunks = TextProcessor.split_text(text, chunk_size=100)
        assert len(chunks) == 1
        assert chunks[0] == text

    def test_split_with_overlap(self):
        text = "A" * 200
        chunks = TextProcessor.split_text(text, chunk_size=100, overlap=20)
        assert len(chunks) >= 2
        # 오버랩이 있으므로 청크 간 겹침 확인
        assert len(chunks[0]) <= 100

    def test_empty_text(self):
        chunks = TextProcessor.split_text("", chunk_size=100)
        assert len(chunks) == 0 or chunks == [""]

    def test_sentence_boundary(self):
        text = "첫 번째 문장입니다. 두 번째 문장입니다. 세 번째 문장입니다."
        chunks = TextProcessor.split_text(text, chunk_size=25, overlap=5)
        assert len(chunks) >= 2


class TestGraphModels:
    def test_graph_node_creation(self):
        node = GraphNode(
            uuid="abc123",
            name="테스트 노드",
            labels=["Person"],
            summary="테스트 요약",
        )
        assert node.name == "테스트 노드"
        assert "Person" in node.labels

    def test_graph_edge_expired(self):
        edge = GraphEdge(
            uuid="edge1",
            name="WORKS_FOR",
            fact="A는 B에서 근무한다",
            source_node_uuid="n1",
            target_node_uuid="n2",
            expired_at="2024-01-01",
        )
        assert edge.is_expired is True

    def test_graph_edge_active(self):
        edge = GraphEdge(
            uuid="edge2",
            name="STUDIES_AT",
            fact="C는 D에서 공부한다",
            source_node_uuid="n3",
            target_node_uuid="n4",
        )
        assert edge.is_expired is False

    def test_ontology_model(self):
        ontology = Ontology(
            entity_types=[
                EntityTypeDef(
                    name="Person",
                    description="A person entity",
                    attributes=[AttributeDef(name="full_name", type="text")],
                )
            ],
            edge_types=[
                EdgeTypeDef(
                    name="KNOWS",
                    source_targets=[SourceTarget(source="Person", target="Person")],
                )
            ],
            analysis_summary="테스트 분석",
        )
        assert len(ontology.entity_types) == 1
        assert ontology.entity_types[0].name == "Person"
