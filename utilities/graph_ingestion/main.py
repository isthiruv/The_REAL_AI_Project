#!/usr/bin/env python3
"""
Graph Ingestion Agent — CLI Entrypoint
═══════════════════════════════════════

Usage:
  python main.py ingest FILE [OPTIONS]
  python main.py ingest-dir DIRECTORY [OPTIONS]
  python main.py db-status
  python main.py list-formats

Run with --help on any subcommand for full option details.
"""

from __future__ import annotations
import logging
import sys
from pathlib import Path

import click
from rich.logging import RichHandler

# ── Logging setup (must happen before other imports so config.py loads cleanly)
logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    datefmt="[%X]",
    handlers=[RichHandler(rich_tracebacks=True, show_path=False)],
)
logger = logging.getLogger(__name__)

# ── Local imports ──────────────────────────────────────────────────────────────
from config import settings
from parsers import supported_extensions
from ui.console_ui import (
    console,
    print_banner,
    print_config,
    print_result,
    print_graph_preview,
    print_augmentation_plan,
    print_cypher_preview,
    print_batch_summary,
)


# ── CLI group ──────────────────────────────────────────────────────────────────

@click.group()
@click.option("--debug", is_flag=True, help="Enable debug-level logging.")
def cli(debug: bool) -> None:
    """Graph Ingestion Agent — ingest documents and build Neo4j ontologies."""
    if debug:
        logging.getLogger().setLevel(logging.DEBUG)
    print_banner()
    print_config(settings)


# ── ingest ─────────────────────────────────────────────────────────────────────

@cli.command()
@click.argument("file", type=click.Path(exists=True, path_type=Path))
@click.option("--upload/--no-upload", default=False,
              help="Upload generated Cypher to Neo4j (requires DB config).")
@click.option("--force-new", is_flag=True,
              help="Skip augmentation check and treat all nodes as new.")
@click.option("--preview/--no-preview", default=True,
              help="Show an ontology node/relationship preview in the terminal.")
@click.option("--cypher-preview/--no-cypher-preview", default=False,
              help="Show the first 30 lines of the generated Cypher file.")
def ingest(
    file: Path,
    upload: bool,
    force_new: bool,
    preview: bool,
    cypher_preview: bool,
) -> None:
    """Ingest a single document and produce an ontology Cypher file."""
    from agent.pipeline import IngestionPipeline

    if not settings.has_openai():
        console.print(
            "[bold red]ERROR:[/bold red] OPENAI_API_KEY is not set. "
            "Add it to your .env file and try again."
        )
        sys.exit(1)

    console.print(f"\n[bold]Ingesting:[/bold] [cyan]{file}[/cyan]\n")

    with IngestionPipeline() as pipeline:
        result = pipeline.ingest(file, upload=upload, force_new=force_new)

    print_result(result)

    if result.success:
        if preview and result.graph:
            print_graph_preview(result.graph)
        if result.augmentation_plan:
            print_augmentation_plan(result.augmentation_plan)
        if cypher_preview and result.cypher_file:
            print_cypher_preview(result.cypher_file)

    sys.exit(0 if result.success else 1)


# ── ingest-dir ─────────────────────────────────────────────────────────────────

@cli.command("ingest-dir")
@click.argument("directory", type=click.Path(exists=True, path_type=Path))
@click.option("--upload/--no-upload", default=False,
              help="Upload to Neo4j after each file.")
@click.option("--force-new", is_flag=True,
              help="Skip augmentation check for all files.")
@click.option("--recursive/--no-recursive", default=False,
              help="Recursively scan subdirectories.")
@click.option("--preview/--no-preview", default=False,
              help="Show per-file ontology previews.")
def ingest_dir(
    directory: Path,
    upload: bool,
    force_new: bool,
    recursive: bool,
    preview: bool,
) -> None:
    """Ingest all supported documents in a directory."""
    from agent.pipeline import IngestionPipeline

    if not settings.has_openai():
        console.print("[bold red]ERROR:[/bold red] OPENAI_API_KEY is not set.")
        sys.exit(1)

    console.print(
        f"\n[bold]Ingesting directory:[/bold] [cyan]{directory}[/cyan] "
        f"[dim](recursive={recursive})[/dim]\n"
    )

    with IngestionPipeline() as pipeline:
        results = pipeline.ingest_directory(
            directory,
            upload=upload,
            force_new=force_new,
            recursive=recursive,
        )

    if not results:
        console.print("[yellow]No supported files found in directory.[/yellow]")
        console.print(f"Supported extensions: {', '.join(supported_extensions())}")
        sys.exit(0)

    if preview:
        for r in results:
            console.rule(f"[dim]{Path(r.source_file).name}[/dim]")
            print_result(r)
            if r.graph:
                print_graph_preview(r.graph, max_nodes=8)

    print_batch_summary(results)
    failed = sum(1 for r in results if not r.success)
    sys.exit(1 if failed > 0 else 0)


# ── db-status ─────────────────────────────────────────────────────────────────

@cli.command("db-status")
def db_status() -> None:
    """Check Neo4j connectivity and display current ontology statistics."""
    from rich.table import Table
    from rich import box as rbox

    if not settings.has_neo4j():
        console.print(
            "[yellow]Neo4j is not configured.[/yellow] "
            "Set NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD in your .env file."
        )
        return

    from neo4j_utils.client import Neo4jClient

    console.print(f"\nConnecting to [cyan]{settings.neo4j_uri}[/cyan] …")
    client = Neo4jClient(
        uri=settings.neo4j_uri,
        user=settings.neo4j_user,
        password=settings.neo4j_password,
        database=settings.neo4j_database,
    )

    if not client.verify_connectivity():
        console.print("[bold red]✗ Cannot reach Neo4j database.[/bold red]")
        client.close()
        sys.exit(1)

    console.print("[bold green]✓ Connected.[/bold green]\n")

    stats = client.get_ontology_stats()
    table = Table(title="Ontology Database Stats", box=rbox.ROUNDED, border_style="cyan")
    table.add_column("Metric", style="bold dim")
    table.add_column("Value", style="cyan")
    for k, v in stats.items():
        table.add_row(str(k), str(v))

    console.print(table)

    # Show a sample of existing nodes
    sample_nodes = client.fetch_all_nodes()[:10]
    if sample_nodes:
        node_table = Table(
            title=f"Sample Nodes (first 10 of {len(client.fetch_all_nodes())})",
            box=rbox.SIMPLE,
        )
        node_table.add_column("Name", style="white")
        node_table.add_column("Labels", style="cyan")
        node_table.add_column("Description", style="dim", overflow="fold")
        for n in sample_nodes:
            node_table.add_row(
                n.get("name", ""),
                ":".join(n.get("labels", [])),
                n.get("description", "")[:60],
            )
        console.print(node_table)

    client.close()


# ── list-formats ───────────────────────────────────────────────────────────────

@cli.command("list-formats")
def list_formats() -> None:
    """List all file formats this agent can ingest."""
    from rich.table import Table
    from rich import box as rbox

    exts = supported_extensions()
    table = Table(
        title="Supported File Formats",
        box=rbox.ROUNDED,
        border_style="green",
    )
    table.add_column("Extension", style="cyan bold")
    table.add_column("Parser", style="white")

    from parsers import _EXTENSION_MAP
    for ext in exts:
        parser_name = type(_EXTENSION_MAP[ext]).__name__
        table.add_row(ext, parser_name)

    console.print(table)


# ── upload-cypher ──────────────────────────────────────────────────────────────

@cli.command("upload-cypher")
@click.argument("cypher_file", type=click.Path(exists=True, path_type=Path))
def upload_cypher(cypher_file: Path) -> None:
    """Upload an existing .cypher file directly to Neo4j (skip extraction)."""
    if not settings.has_neo4j():
        console.print("[bold red]ERROR:[/bold red] Neo4j is not configured.")
        sys.exit(1)

    from neo4j_utils.client import Neo4jClient
    client = Neo4jClient(
        uri=settings.neo4j_uri,
        user=settings.neo4j_user,
        password=settings.neo4j_password,
        database=settings.neo4j_database,
    )

    if not client.verify_connectivity():
        console.print("[bold red]✗ Cannot reach Neo4j.[/bold red]")
        sys.exit(1)

    console.print(f"\n[bold]Uploading:[/bold] [cyan]{cypher_file}[/cyan]\n")
    cypher_content = cypher_file.read_text(encoding="utf-8")
    result = client.run_cypher_file(cypher_content)
    client.close()

    console.print(
        f"[bold green]✓ Done.[/bold green] "
        f"{result.get('succeeded', 0)} succeeded · "
        f"{result.get('failed', 0)} failed · "
        f"{result.get('executed', 0)} total statements."
    )


# ── Entry ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    cli()
