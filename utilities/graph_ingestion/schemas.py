"""
Pydantic models representing the ontology graph schema.
These are used by the AI agent (structured output) and the Cypher generator.
"""

from __future__ import annotations
import uuid
from typing import Any
from pydantic import BaseModel, Field


# ── Approved vocabularies ──────────────────────────────────────────────────────

NODE_LABELS: list[str] = [
    "Concept", "Entity", "Process", "Technology", "Organization",
    "Person", "Event", "Location", "Product", "Category",
    "Rule", "Metric", "DataSource", "Framework", "Method",
    "Component", "System", "Term", "Principle", "Goal",
]

RELATIONSHIP_TYPES: list[str] = [
    "IS_A", "PART_OF", "RELATES_TO", "USES", "USED_BY",
    "CREATED_BY", "CREATES", "DEPENDS_ON", "INFLUENCES",
    "CONTAINS", "DEFINED_IN", "IMPLEMENTS", "EXTENDS",
    "ENABLES", "REQUIRES", "PRECEDES", "FOLLOWS",
    "SIMILAR_TO", "OPPOSITE_OF", "INSTANCE_OF",
]


# ── Core ontology models ───────────────────────────────────────────────────────

class OntologyNode(BaseModel):
    """A node (vertex) in the ontology knowledge graph."""

    id: str = Field(
        default_factory=lambda: f"node_{uuid.uuid4().hex[:8]}",
        description="Unique node identifier within this ontology"
    )
    labels: list[str] = Field(
        description=(
            "One or more Neo4j node labels classifying this concept. "
            f"Choose from: {NODE_LABELS}"
        )
    )
    name: str = Field(
        description="Primary canonical name — precise and unambiguous"
    )
    aliases: list[str] = Field(
        default_factory=list,
        description="Alternative names, acronyms, or synonyms for this concept"
    )
    description: str = Field(
        description="Detailed, informative description (2-4 sentences) explaining what this is"
    )
    properties: dict[str, Any] = Field(
        default_factory=dict,
        description="Domain-specific key-value properties (e.g. version, domain, status, year)"
    )
    source_section: str = Field(
        default="",
        description="Document section, slide number, or sheet name where this was found"
    )


class OntologyRelationship(BaseModel):
    """A directed relationship (edge) between two ontology nodes."""

    from_id: str = Field(description="ID of the source node")
    to_id: str = Field(description="ID of the target node")
    type: str = Field(
        description=(
            "Semantic relationship type. "
            f"Choose from: {RELATIONSHIP_TYPES}"
        )
    )
    label: str = Field(
        default="",
        description="Human-readable description of this specific relationship instance"
    )
    properties: dict[str, Any] = Field(default_factory=dict)


class OntologyGraph(BaseModel):
    """
    Complete ontology graph extracted from a document.
    This is the structured output returned by the AI agent.
    """

    domain: str = Field(
        description="Primary subject domain (e.g. 'Machine Learning', 'Healthcare', 'Finance')"
    )
    subdomain: str = Field(
        default="",
        description="More specific subdomain if applicable"
    )
    description: str = Field(
        description="2-3 sentence summary of what this ontology represents and covers"
    )
    nodes: list[OntologyNode] = Field(
        description="All concept/entity nodes extracted from the document (aim for 15-50+)"
    )
    relationships: list[OntologyRelationship] = Field(
        description="All relationships between nodes — be thorough"
    )

    # Set programmatically (not by LLM)
    source_file: str = Field(default="")
    ingested_at: str = Field(default="")


# ── Augmentation models ────────────────────────────────────────────────────────

class NodeMatch(BaseModel):
    """A candidate match between a new node and an existing Neo4j node."""

    new_node: OntologyNode
    existing_node_id: str
    existing_node_name: str
    existing_labels: list[str]
    existing_description: str = ""
    similarity_reason: str = ""
    recommendation: str = "MERGE"   # MERGE | LINK | SKIP | CREATE_NEW


class AugmentationPlan(BaseModel):
    """
    User-reviewed plan for augmenting an existing Neo4j ontology
    with new data from an ingested document.
    """

    truly_new_nodes: list[OntologyNode] = Field(default_factory=list)
    matched_nodes: list[NodeMatch] = Field(default_factory=list)
    new_relationships: list[OntologyRelationship] = Field(default_factory=list)
    source_graph: OntologyGraph


class ParsedDocument(BaseModel):
    """Intermediate representation of a parsed document before AI processing."""

    filename: str
    file_type: str
    content: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    sections: list[dict[str, str]] = Field(default_factory=list)  # [{title, content}]
    word_count: int = 0
    page_count: int = 0
