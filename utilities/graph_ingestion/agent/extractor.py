"""
Ontology Extraction Agent
─────────────────────────
Uses OpenAI structured outputs via LangChain to extract a full OntologyGraph
from a ParsedDocument.

The agent is designed to produce ALL six ontology categories requested:
  1. Taxonomy        — concept hierarchies, categories, vocabulary
  2. Business Rules  — constraints, policies, governance
  3. Actions         — processes, workflows, operations
  4. Logic           — causal chains, inference rules, dependencies
  5. Data            — data sources, metrics, KPIs
  6. Insights        — goals, findings, derived conclusions
"""

from __future__ import annotations
import logging
import textwrap
from datetime import datetime, timezone

from schemas import OntologyGraph, ParsedDocument
from config import settings

logger = logging.getLogger(__name__)

# ── System prompt ──────────────────────────────────────────────────────────────

_SYSTEM_PROMPT = textwrap.dedent("""
You are an expert Knowledge Graph Architect and Ontology Engineer.
Your task is to analyse a document and extract a comprehensive ontology
structured as a labelled property graph compatible with Neo4j.

You MUST produce ALL six ontology categories:

1. TAXONOMY
   Extract concepts, categories, hierarchies, frameworks, principles, and
   domain vocabulary. Assign labels: Concept, Category, Term, Framework, Principle.
   Connect with IS_A, PART_OF, INSTANCE_OF, SIMILAR_TO, OPPOSITE_OF.

2. BUSINESS RULES
   Extract policies, constraints, governance rules, compliance requirements,
   and decision criteria. Assign label: Rule.
   Connect with REQUIRES, ENABLES, DEPENDS_ON.

3. ACTIONS
   Extract processes, workflows, procedures, operations, and activities.
   Assign label: Process.
   Connect with PRECEDES, FOLLOWS, USES, CREATES.

4. LOGIC
   Extract causal relationships, inference chains, conditional dependencies,
   and decision flows. Use INFLUENCES, DEPENDS_ON, ENABLES, REQUIRES.

5. DATA
   Extract data sources, datasets, metrics, KPIs, and measurable indicators.
   Assign labels: DataSource, Metric.
   Connect with DEFINED_IN, USED_BY, CONTAINS.

6. INSIGHTS
   Extract key findings, strategic goals, recommendations, and derived conclusions.
   Assign labels: Goal, Metric, Principle.
   Connect with RELATES_TO, INFLUENCES, ENABLES.

RULES:
- Aim for 20-60+ nodes. Be thorough — more is better.
- Every node MUST have a unique id, a precise name, and a 2-4 sentence description.
- Every relationship MUST reference valid node ids from the nodes list.
- Use only the approved labels and relationship types provided.
- Never invent node ids that differ from what you define — relationships must be consistent.
- The domain and description fields should summarise the overall ontology.
""").strip()


def _build_user_prompt(doc: ParsedDocument) -> str:
    """Build the user message sent to the LLM for ontology extraction."""
    sections_summary = ""
    if doc.sections:
        section_titles = [s.get("title", "") for s in doc.sections[:20]]
        sections_summary = f"\nDocument Sections: {', '.join(section_titles)}"

    # Limit content to avoid token overflow (keep the most meaningful portion)
    max_content_chars = 28_000
    content = doc.content
    if len(content) > max_content_chars:
        content = content[:max_content_chars] + "\n\n[... content truncated for length ...]"

    return textwrap.dedent(f"""
    Analyse the following document and extract a comprehensive ontology graph.

    FILE: {doc.filename}
    TYPE: {doc.file_type}
    WORDS: {doc.word_count:,}
    PAGES/SLIDES: {doc.page_count}{sections_summary}

    ── DOCUMENT CONTENT ──────────────────────────────────────────────────────────
    {content}
    ──────────────────────────────────────────────────────────────────────────────

    Extract ALL six ontology categories: Taxonomy, Business Rules, Actions, Logic,
    Data, and Insights. Be thorough and comprehensive.
    """).strip()


# ── Agent class ────────────────────────────────────────────────────────────────

class OntologyExtractionAgent:
    """
    LangChain-powered agent that extracts an OntologyGraph from a ParsedDocument.

    Usage:
        agent = OntologyExtractionAgent()
        graph = agent.extract(parsed_doc)
    """

    def __init__(self) -> None:
        if not settings.has_openai():
            raise EnvironmentError(
                "OPENAI_API_KEY is not configured. "
                "Set it in your .env file or environment variables."
            )
        self._llm = self._build_llm()

    def _build_llm(self):
        """Build a structured-output LLM chain bound to OntologyGraph."""
        try:
            from langchain_openai import ChatOpenAI
        except ImportError:
            raise ImportError("langchain-openai required: pip install langchain-openai")

        llm = ChatOpenAI(
            model=settings.openai_model,
            temperature=settings.openai_temperature,
            max_tokens=settings.openai_max_tokens,
            api_key=settings.openai_api_key,
        )
        return llm.with_structured_output(OntologyGraph)

    def extract(self, doc: ParsedDocument) -> OntologyGraph:
        """
        Run the LLM agent on the parsed document and return an OntologyGraph.
        Raises on LLM errors.
        """
        from langchain_core.messages import SystemMessage, HumanMessage

        logger.info(
            "Extracting ontology from '%s' (%d words) …",
            doc.filename, doc.word_count
        )

        messages = [
            SystemMessage(content=_SYSTEM_PROMPT),
            HumanMessage(content=_build_user_prompt(doc)),
        ]

        graph: OntologyGraph = self._llm.invoke(messages)

        # Stamp provenance
        graph.source_file = doc.filename
        graph.ingested_at = datetime.now(timezone.utc).isoformat()

        logger.info(
            "✓ Extracted %d nodes, %d relationships | Domain: %s",
            len(graph.nodes), len(graph.relationships), graph.domain
        )
        return graph
