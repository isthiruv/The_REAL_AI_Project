"""
Tests for the Augmentation Agent — no LLM or DB required.
Uses offline mode (no Neo4j client passed in).
"""

from __future__ import annotations
import pytest


class TestSimilarityHelpers:
    """Unit tests for the internal similarity functions."""

    def test_normalise(self):
        from agent.augmentor import _normalise
        assert _normalise("Machine-Learning") == "machine learning"
        assert _normalise("  AI  ") == "ai"

    def test_similarity_exact(self):
        from agent.augmentor import _similarity
        assert _similarity("Machine Learning", "Machine Learning") == 1.0

    def test_similarity_partial(self):
        from agent.augmentor import _similarity
        score = _similarity("Machine Learning", "Deep Learning")
        assert 0.0 < score < 1.0

    def test_similarity_unrelated(self):
        from agent.augmentor import _similarity
        score = _similarity("Machine Learning", "Banana")
        assert score < 0.5


class TestAugmentationAgentOffline:
    """Integration tests for AugmentationAgent with no DB (offline mode)."""

    def _make_agent(self):
        from agent.augmentor import AugmentationAgent
        return AugmentationAgent(neo4j_client=None)

    def test_all_nodes_new_when_no_db(self, sample_graph):
        agent = self._make_agent()
        plan = agent.plan(sample_graph)
        # With no DB, there are no existing nodes to match against
        assert len(plan.truly_new_nodes) == len(sample_graph.nodes)
        assert len(plan.matched_nodes) == 0

    def test_plan_has_correct_source_graph(self, sample_graph):
        agent = self._make_agent()
        plan = agent.plan(sample_graph)
        assert plan.source_graph is sample_graph

    def test_relationships_preserved_in_plan(self, sample_graph):
        agent = self._make_agent()
        plan = agent.plan(sample_graph)
        assert len(plan.new_relationships) == len(sample_graph.relationships)

    def test_plan_with_empty_graph(self):
        from agent.augmentor import AugmentationAgent
        from schemas import OntologyGraph
        agent = AugmentationAgent(neo4j_client=None)
        empty_graph = OntologyGraph(
            domain="Test",
            description="Empty graph",
            nodes=[],
            relationships=[],
        )
        plan = agent.plan(empty_graph)
        assert plan.truly_new_nodes == []
        assert plan.matched_nodes == []


class TestAugmentationAgentWithFakeDB:
    """
    Tests with a fake DB that returns pre-seeded existing nodes.
    This exercises the matching logic without a real Neo4j instance.
    """

    def _make_fake_db(self, existing_nodes: list):
        class FakeDB:
            def fetch_all_nodes(self):
                return existing_nodes
        return FakeDB()

    def test_exact_match_becomes_skip(self, sample_graph):
        from agent.augmentor import AugmentationAgent
        existing = [
            {
                "id": "existing_001",
                "name": "Machine Learning",  # exact match to sample node
                "labels": ["Concept"],
                "description": "A field of AI.",
                "aliases": [],
            }
        ]
        agent = AugmentationAgent(neo4j_client=self._make_fake_db(existing))
        plan = agent.plan(sample_graph)

        # The "Machine Learning" node should be matched (SKIP/MERGE)
        matched_names = [m.new_node.name for m in plan.matched_nodes]
        assert "Machine Learning" in matched_names

        skip_match = next(
            m for m in plan.matched_nodes if m.new_node.name == "Machine Learning"
        )
        assert skip_match.recommendation == "SKIP"

    def test_high_similarity_becomes_merge(self, sample_graph):
        from agent.augmentor import AugmentationAgent
        existing = [
            {
                "id": "existing_002",
                "name": "Machine-Learning",  # normalises to same as "Machine Learning"
                "labels": ["Concept"],
                "description": "Learning machines.",
                "aliases": [],
            }
        ]
        agent = AugmentationAgent(neo4j_client=self._make_fake_db(existing))
        plan = agent.plan(sample_graph)

        ml_match = next(
            (m for m in plan.matched_nodes if m.new_node.name == "Machine Learning"),
            None,
        )
        # Should be matched and MERGE (or SKIP) due to high similarity
        assert ml_match is not None
        assert ml_match.recommendation in ("MERGE", "SKIP")

    def test_unrelated_node_creates_new(self, sample_graph):
        from agent.augmentor import AugmentationAgent
        existing = [
            {
                "id": "existing_003",
                "name": "Quantum Computing",  # unrelated
                "labels": ["Technology"],
                "description": "Quantum mechanics applied to computation.",
                "aliases": [],
            }
        ]
        agent = AugmentationAgent(neo4j_client=self._make_fake_db(existing))
        plan = agent.plan(sample_graph)

        # Both sample nodes are unrelated to "Quantum Computing"
        assert len(plan.truly_new_nodes) == len(sample_graph.nodes)
