"""
Ingestion Pipeline Orchestrator
────────────────────────────────
Ties together: Parser → AI Extraction → Augmentation Check → Cypher Generation → DB Upload

Steps:
  1. Parse the document into a ParsedDocument
  2. Run OntologyExtractionAgent → OntologyGraph
  3. If Neo4j is available, run AugmentationAgent → AugmentationPlan
     otherwise treat everything as new
  4. Generate Cypher (full graph OR augmentation diff)
  5. Write .cypher file to output/
  6. Optionally upload to Neo4j

Returns an IngestionResult with all relevant metadata.
"""

from __future__ import annotations
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

from config import settings
from parsers import get_parser
from schemas import OntologyGraph, AugmentationPlan, ParsedDocument
from agent.extractor import OntologyExtractionAgent
from agent.augmentor import AugmentationAgent
from neo4j_utils.cypher_generator import (
    generate_cypher, generate_augmentation_cypher, write_cypher_file
)

logger = logging.getLogger(__name__)


@dataclass
class IngestionResult:
    """Summary of a completed ingestion run."""
    source_file: str
    success: bool
    mode: str = "new"              # "new" | "augment"
    node_count: int = 0
    relationship_count: int = 0
    cypher_file: str = ""
    upload_result: dict = field(default_factory=dict)
    elapsed_seconds: float = 0.0
    errors: list[str] = field(default_factory=list)
    graph: OntologyGraph | None = None
    augmentation_plan: AugmentationPlan | None = None


class IngestionPipeline:
    """
    Full end-to-end ingestion pipeline.

    Usage:
        pipeline = IngestionPipeline()
        result = pipeline.ingest(Path("my_document.pptx"), upload=True)
    """

    def __init__(self) -> None:
        self._extractor = OntologyExtractionAgent()
        self._db = self._init_db()
        self._augmentor = AugmentationAgent(self._db)

    def _init_db(self):
        """Initialise Neo4j client if credentials are available."""
        if not settings.has_neo4j():
            logger.info(
                "Neo4j not configured — running in file-only (offline) mode."
            )
            return None
        try:
            from neo4j_utils.client import Neo4jClient
            client = Neo4jClient(
                uri=settings.neo4j_uri,
                user=settings.neo4j_user,
                password=settings.neo4j_password,
                database=settings.neo4j_database,
            )
            if client.verify_connectivity():
                logger.info("✓ Connected to Neo4j at %s", settings.neo4j_uri)
                return client
            else:
                logger.warning(
                    "⚠ Neo4j is configured but unreachable — offline mode."
                )
                return None
        except Exception as exc:
            logger.error("Neo4j init failed: %s — offline mode.", exc)
            return None

    # ── Main entry point ────────────────────────────────────────────────────────

    def ingest(
        self,
        filepath: Path,
        upload: bool = False,
        force_new: bool = False,
    ) -> IngestionResult:
        """
        Ingest a single file and produce/upload ontology Cypher.

        Args:
            filepath: Path to the document to ingest.
            upload:   If True and Neo4j is available, upload the Cypher to DB.
            force_new: Skip augmentation check; treat all nodes as new.
        """
        start = time.perf_counter()
        result = IngestionResult(source_file=str(filepath), success=False)

        try:
            # ── Step 1: Parse ──────────────────────────────────────────────────
            logger.info("[1/5] Parsing %s …", filepath.name)
            parser = get_parser(filepath)
            doc: ParsedDocument = parser.parse(filepath)
            logger.info(
                "      ✓ %d words, %d pages/sections",
                doc.word_count, doc.page_count
            )

            # ── Step 2: Extract ontology ───────────────────────────────────────
            logger.info("[2/5] Extracting ontology (AI agent) …")
            graph: OntologyGraph = self._extractor.extract(doc)
            result.graph = graph
            result.node_count = len(graph.nodes)
            result.relationship_count = len(graph.relationships)
            logger.info(
                "      ✓ %d nodes, %d relationships extracted",
                result.node_count, result.relationship_count
            )

            # ── Step 3: Augmentation check ─────────────────────────────────────
            cypher_content: str
            if self._db is not None and not force_new:
                logger.info("[3/5] Checking existing ontology for augmentation …")
                plan = self._augmentor.plan(graph)
                result.augmentation_plan = plan
                result.mode = "augment"
                cypher_content = generate_augmentation_cypher(plan)
                logger.info(
                    "      ✓ %d new | %d merged | %d linked | %d skipped",
                    len(plan.truly_new_nodes),
                    sum(1 for m in plan.matched_nodes if m.recommendation == "MERGE"),
                    sum(1 for m in plan.matched_nodes if m.recommendation == "LINK"),
                    sum(1 for m in plan.matched_nodes if m.recommendation == "SKIP"),
                )
            else:
                logger.info("[3/5] Offline mode — generating full ontology Cypher …")
                result.mode = "new"
                cypher_content = generate_cypher(graph)

            # ── Step 4: Write Cypher file ──────────────────────────────────────
            logger.info("[4/5] Writing Cypher file …")
            out_path = write_cypher_file(
                cypher_content,
                settings.output_path,
                stem=filepath.stem,
            )
            result.cypher_file = str(out_path)
            logger.info("      ✓ Cypher written → %s", out_path)

            # ── Step 5: Upload ─────────────────────────────────────────────────
            if upload and self._db is not None:
                logger.info("[5/5] Uploading to Neo4j …")
                upload_result = self._db.run_cypher_file(cypher_content)
                result.upload_result = upload_result
                logger.info(
                    "      ✓ %d/%d statements succeeded",
                    upload_result.get("succeeded", 0),
                    upload_result.get("executed", 0),
                )
            else:
                logger.info("[5/5] Upload skipped (upload=%s, db=%s)", upload, self._db is not None)

            result.success = True

        except Exception as exc:
            logger.error("Ingestion failed: %s", exc, exc_info=True)
            result.errors.append(str(exc))

        result.elapsed_seconds = round(time.perf_counter() - start, 2)
        return result

    def ingest_directory(
        self,
        directory: Path,
        upload: bool = False,
        force_new: bool = False,
        recursive: bool = False,
    ) -> list[IngestionResult]:
        """Ingest all supported files in a directory."""
        from parsers import supported_extensions
        exts = set(supported_extensions())
        pattern = "**/*" if recursive else "*"
        files = [
            f for f in directory.glob(pattern)
            if f.is_file() and f.suffix.lower() in exts
        ]
        logger.info("Found %d supported files in %s", len(files), directory)

        results = []
        for i, filepath in enumerate(files, start=1):
            logger.info("── File %d/%d: %s", i, len(files), filepath.name)
            results.append(self.ingest(filepath, upload=upload, force_new=force_new))

        return results

    def close(self) -> None:
        """Release database connections."""
        if self._db is not None:
            self._db.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
