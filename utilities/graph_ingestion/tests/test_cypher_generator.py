"""
Tests for the Cypher generator — no LLM or DB required.
"""

from __future__ import annotations
import re
from pathlib import Path


class TestValueToLiteral:
    """Tests for the low-level _value_to_literal helper."""

    def test_string(self):
        from neo4j_utils.cypher_generator import _value_to_literal
        assert _value_to_literal("hello") == "'hello'"

    def test_string_with_single_quote(self):
        from neo4j_utils.cypher_generator import _value_to_literal
        result = _value_to_literal("it's fine")
        assert "\\'" in result

    def test_integer(self):
        from neo4j_utils.cypher_generator import _value_to_literal
        assert _value_to_literal(42) == "42"

    def test_float(self):
        from neo4j_utils.cypher_generator import _value_to_literal
        assert _value_to_literal(3.14) == "3.14"

    def test_bool_true(self):
        from neo4j_utils.cypher_generator import _value_to_literal
        assert _value_to_literal(True) == "true"

    def test_bool_false(self):
        from neo4j_utils.cypher_generator import _value_to_literal
        assert _value_to_literal(False) == "false"

    def test_list_of_strings(self):
        from neo4j_utils.cypher_generator import _value_to_literal
        result = _value_to_literal(["a", "b", "c"])
        assert result == "['a', 'b', 'c']"

    def test_empty_list(self):
        from neo4j_utils.cypher_generator import _value_to_literal
        assert _value_to_literal([]) == "[]"


class TestNodeToCypher:
    """Tests for _node_to_cypher output correctness."""

    def test_merge_statement_present(self, sample_ontology_node):
        from neo4j_utils.cypher_generator import _node_to_cypher
        cypher = _node_to_cypher(sample_ontology_node)
        assert "MERGE" in cypher
        assert sample_ontology_node.id in cypher
        assert sample_ontology_node.name in cypher

    def test_on_create_and_match(self, sample_ontology_node):
        from neo4j_utils.cypher_generator import _node_to_cypher
        cypher = _node_to_cypher(sample_ontology_node)
        assert "ON CREATE SET" in cypher
        assert "ON MATCH SET" in cypher

    def test_label_in_cypher(self, sample_ontology_node):
        from neo4j_utils.cypher_generator import _node_to_cypher
        cypher = _node_to_cypher(sample_ontology_node)
        assert "Concept" in cypher

    def test_aliases_in_cypher(self, sample_ontology_node):
        from neo4j_utils.cypher_generator import _node_to_cypher
        cypher = _node_to_cypher(sample_ontology_node)
        # Aliases list should be serialised as a Cypher list
        assert "ML" in cypher

    def test_special_chars_escaped(self):
        from neo4j_utils.cypher_generator import _node_to_cypher
        from schemas import OntologyNode
        node = OntologyNode(
            id="node_x",
            labels=["Concept"],
            name="O'Brien's Law",
            description="A rule with apostrophes and a 'quoted' word.",
        )
        cypher = _node_to_cypher(node)
        # Should not contain unescaped single quotes that would break Cypher
        # after removing the literal delimiter quotes
        assert "\\'" in cypher

    def test_ends_with_semicolon(self, sample_ontology_node):
        from neo4j_utils.cypher_generator import _node_to_cypher
        cypher = _node_to_cypher(sample_ontology_node).strip()
        assert cypher.endswith(";")


class TestRelToCypher:
    """Tests for _rel_to_cypher."""

    def test_valid_relationship(self, sample_relationship):
        from neo4j_utils.cypher_generator import _rel_to_cypher
        id_map = {
            "node_test001": "Machine Learning",
            "node_test002": "Artificial Intelligence",
        }
        cypher = _rel_to_cypher(sample_relationship, id_map)
        assert cypher is not None
        assert "IS_A" in cypher
        assert "MERGE" in cypher

    def test_missing_from_returns_none(self, sample_relationship):
        from neo4j_utils.cypher_generator import _rel_to_cypher
        id_map = {"node_test002": "AI"}
        result = _rel_to_cypher(sample_relationship, id_map)
        assert result is None

    def test_missing_to_returns_none(self, sample_relationship):
        from neo4j_utils.cypher_generator import _rel_to_cypher
        id_map = {"node_test001": "ML"}
        result = _rel_to_cypher(sample_relationship, id_map)
        assert result is None

    def test_rel_with_label_property(self):
        from neo4j_utils.cypher_generator import _rel_to_cypher
        from schemas import OntologyRelationship
        rel = OntologyRelationship(
            from_id="a", to_id="b", type="USES", label="heavily uses"
        )
        id_map = {"a": "Node A", "b": "Node B"}
        cypher = _rel_to_cypher(rel, id_map)
        assert "heavily uses" in cypher


class TestGenerateCypher:
    """Integration tests for the full generate_cypher() function."""

    def test_output_is_string(self, sample_graph):
        from neo4j_utils.cypher_generator import generate_cypher
        result = generate_cypher(sample_graph)
        assert isinstance(result, str)
        assert len(result) > 100

    def test_all_section_headers_present(self, sample_graph):
        from neo4j_utils.cypher_generator import generate_cypher
        result = generate_cypher(sample_graph)
        assert "TAXONOMY" in result
        assert "RELATIONSHIPS" in result
        assert "GRAPH METADATA" in result

    def test_node_names_in_output(self, sample_graph):
        from neo4j_utils.cypher_generator import generate_cypher
        result = generate_cypher(sample_graph)
        assert "Machine Learning" in result
        assert "Artificial Intelligence" in result

    def test_relationship_in_output(self, sample_graph):
        from neo4j_utils.cypher_generator import generate_cypher
        result = generate_cypher(sample_graph)
        assert "IS_A" in result

    def test_header_contains_domain(self, sample_graph):
        from neo4j_utils.cypher_generator import generate_cypher
        result = generate_cypher(sample_graph)
        assert "Technology" in result

    def test_metadata_node_present(self, sample_graph):
        from neo4j_utils.cypher_generator import generate_cypher
        result = generate_cypher(sample_graph)
        assert "OntologyMeta" in result


class TestWriteCypherFile:
    """Tests for write_cypher_file()."""

    def test_file_created(self, tmp_output_dir, sample_graph):
        from neo4j_utils.cypher_generator import generate_cypher, write_cypher_file
        cypher = generate_cypher(sample_graph)
        path = write_cypher_file(cypher, tmp_output_dir, "test_stem")
        assert path.exists()
        assert path.suffix == ".cypher"

    def test_filename_contains_stem(self, tmp_output_dir, sample_graph):
        from neo4j_utils.cypher_generator import generate_cypher, write_cypher_file
        cypher = generate_cypher(sample_graph)
        path = write_cypher_file(cypher, tmp_output_dir, "my document")
        assert "my_document" in path.name

    def test_file_content_matches(self, tmp_output_dir, sample_graph):
        from neo4j_utils.cypher_generator import generate_cypher, write_cypher_file
        cypher = generate_cypher(sample_graph)
        path = write_cypher_file(cypher, tmp_output_dir, "check_content")
        assert path.read_text(encoding="utf-8") == cypher
