"""
Tests for Pydantic schemas — validate model constraints and defaults.
"""

from __future__ import annotations
import pytest


class TestOntologyNode:
    def test_default_id_generated(self):
        from schemas import OntologyNode
        node = OntologyNode(
            labels=["Concept"],
            name="Test",
            description="A test node.",
        )
        assert node.id.startswith("node_")
        assert len(node.id) > 5

    def test_aliases_default_empty(self):
        from schemas import OntologyNode
        node = OntologyNode(labels=["Rule"], name="R1", description="A rule.")
        assert node.aliases == []

    def test_properties_default_empty(self):
        from schemas import OntologyNode
        node = OntologyNode(labels=["Process"], name="P1", description="A process.")
        assert node.properties == {}

    def test_explicit_id_preserved(self):
        from schemas import OntologyNode
        node = OntologyNode(id="my_id", labels=["Concept"], name="N", description="D.")
        assert node.id == "my_id"


class TestOntologyGraph:
    def test_graph_defaults(self):
        from schemas import OntologyGraph
        graph = OntologyGraph(
            domain="Tech",
            description="A test graph.",
            nodes=[],
            relationships=[],
        )
        assert graph.subdomain == ""
        assert graph.source_file == ""
        assert graph.ingested_at == ""

    def test_graph_with_nodes(self, sample_graph):
        assert len(sample_graph.nodes) == 2
        assert sample_graph.domain == "Technology"

    def test_graph_with_relationships(self, sample_graph):
        assert len(sample_graph.relationships) == 1
        rel = sample_graph.relationships[0]
        assert rel.type == "IS_A"


class TestParsedDocument:
    def test_defaults(self):
        from schemas import ParsedDocument
        doc = ParsedDocument(filename="f.txt", file_type="txt", content="hello")
        assert doc.metadata == {}
        assert doc.sections == []
        assert doc.word_count == 0

    def test_from_sample_fixture(self, sample_parsed_doc):
        assert sample_parsed_doc.filename == "test.txt"
        assert sample_parsed_doc.word_count == 10


class TestAugmentationPlan:
    def test_plan_structure(self, sample_graph):
        from schemas import AugmentationPlan
        plan = AugmentationPlan(
            truly_new_nodes=sample_graph.nodes,
            matched_nodes=[],
            new_relationships=sample_graph.relationships,
            source_graph=sample_graph,
        )
        assert len(plan.truly_new_nodes) == 2
        assert plan.source_graph.domain == "Technology"

    def test_empty_plan(self, sample_graph):
        from schemas import AugmentationPlan
        plan = AugmentationPlan(source_graph=sample_graph)
        assert plan.truly_new_nodes == []
        assert plan.matched_nodes == []
        assert plan.new_relationships == []
