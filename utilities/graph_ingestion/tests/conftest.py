"""
Pytest configuration and shared fixtures for graph_ingestion tests.
"""

from __future__ import annotations
import sys
from pathlib import Path

import pytest

# ── Make sure the graph_ingestion package root is on sys.path ──────────────────
ROOT = Path(__file__).parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


# ── Shared fixtures ────────────────────────────────────────────────────────────

@pytest.fixture()
def sample_ontology_node():
    """A minimal valid OntologyNode for use in tests."""
    from schemas import OntologyNode
    return OntologyNode(
        id="node_test001",
        labels=["Concept"],
        name="Machine Learning",
        description="A field of AI that enables systems to learn from data.",
        aliases=["ML"],
        properties={"domain": "AI", "year_coined": 1959},
        source_section="Introduction",
    )


@pytest.fixture()
def sample_relationship():
    """A valid OntologyRelationship for use in tests."""
    from schemas import OntologyRelationship
    return OntologyRelationship(
        from_id="node_test001",
        to_id="node_test002",
        type="IS_A",
        label="is a subfield of",
    )


@pytest.fixture()
def sample_graph(sample_ontology_node, sample_relationship):
    """A minimal OntologyGraph with two nodes and one relationship."""
    from schemas import OntologyGraph, OntologyNode
    node2 = OntologyNode(
        id="node_test002",
        labels=["Framework"],
        name="Artificial Intelligence",
        description="The broad discipline of building intelligent machines.",
        aliases=["AI"],
    )
    return OntologyGraph(
        domain="Technology",
        subdomain="Machine Learning",
        description="A small test ontology covering AI concepts.",
        nodes=[sample_ontology_node, node2],
        relationships=[sample_relationship],
        source_file="test_file.pptx",
        ingested_at="2026-02-24T12:00:00+00:00",
    )


@pytest.fixture()
def sample_parsed_doc():
    """A minimal ParsedDocument mimicking a parsed .txt file."""
    from schemas import ParsedDocument
    return ParsedDocument(
        filename="test.txt",
        file_type="txt",
        content="Machine Learning is a subfield of Artificial Intelligence.",
        sections=[{"title": "Introduction", "content": "ML is AI."}],
        word_count=10,
        page_count=1,
    )


@pytest.fixture()
def tmp_output_dir(tmp_path):
    """A temporary output directory for Cypher file tests."""
    out = tmp_path / "output"
    out.mkdir()
    return out
