"""
Rich-powered terminal UI for the Graph Ingestion Agent.

Provides:
  - Animated progress panels
  - Colour-coded result summaries
  - Augmentation plan tables
  - Ontology node/relationship preview
"""

from __future__ import annotations
import sys
from pathlib import Path
from typing import Callable

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.columns import Columns
from rich.rule import Rule
from rich.progress import (
    Progress, SpinnerColumn, TextColumn,
    BarColumn, TimeElapsedColumn, TaskProgressColumn,
)
from rich.syntax import Syntax
from rich import box

console = Console()


# ── Branding ───────────────────────────────────────────────────────────────────

BANNER = """
[bold cyan] ██████╗ ██████╗  █████╗ ██████╗ ██╗  ██╗[/bold cyan]
[bold cyan]██╔════╝ ██╔══██╗██╔══██╗██╔══██╗██║  ██║[/bold cyan]
[bold cyan]██║  ███╗██████╔╝███████║██████╔╝███████║[/bold cyan]
[bold cyan]██║   ██║██╔══██╗██╔══██║██╔═══╝ ██╔══██║[/bold cyan]
[bold cyan]╚██████╔╝██║  ██║██║  ██║██║     ██║  ██║[/bold cyan]
[bold cyan] ╚═════╝ ╚═╝  ╚═╝╚═╝  ╚═╝╚═╝     ╚═╝  ╚═╝[/bold cyan]
[dim]         Knowledge Graph Ingestion Agent[/dim]
"""


def print_banner() -> None:
    console.print(BANNER)
    console.print(Rule(style="cyan dim"))


# ── Config summary ─────────────────────────────────────────────────────────────

def print_config(settings) -> None:
    table = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
    table.add_column("Key", style="bold dim")
    table.add_column("Value", style="white")

    table.add_row("Model", settings.openai_model)
    table.add_row("Neo4j URI", settings.neo4j_uri if settings.has_neo4j() else "[dim]offline[/dim]")
    table.add_row("Database", settings.neo4j_database)
    table.add_row("Output dir", settings.output_dir)

    console.print(Panel(table, title="[bold]Configuration[/bold]", border_style="dim"))


# ── Progress spinner ───────────────────────────────────────────────────────────

def make_progress() -> Progress:
    return Progress(
        SpinnerColumn(spinner_name="dots"),
        TextColumn("[bold blue]{task.description}"),
        BarColumn(bar_width=30),
        TaskProgressColumn(),
        TimeElapsedColumn(),
        console=console,
        transient=True,
    )


def run_with_spinner(description: str, fn: Callable, *args, **kwargs):
    """Run fn(*args, **kwargs) while displaying a spinner. Returns result."""
    with make_progress() as progress:
        task = progress.add_task(description, total=None)
        result = fn(*args, **kwargs)
        progress.update(task, completed=100, total=100)
    return result


# ── Ingestion result panel ─────────────────────────────────────────────────────

def print_result(result) -> None:
    """Print a colour-coded summary panel for an IngestionResult."""
    status_icon = "✅" if result.success else "❌"
    status_color = "green" if result.success else "red"
    mode_color = "cyan" if result.mode == "new" else "yellow"

    table = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
    table.add_column("", style="bold dim", width=22)
    table.add_column("")

    table.add_row("Status", f"[{status_color}]{status_icon} {'Success' if result.success else 'Failed'}[/{status_color}]")
    table.add_row("Mode", f"[{mode_color}]{result.mode.upper()}[/{mode_color}]")
    table.add_row("Source file", Path(result.source_file).name)
    table.add_row("Nodes extracted", str(result.node_count))
    table.add_row("Relationships", str(result.relationship_count))
    table.add_row("Cypher file", result.cypher_file or "[dim]none[/dim]")
    table.add_row("Time", f"{result.elapsed_seconds}s")

    if result.upload_result:
        up = result.upload_result
        table.add_row(
            "DB upload",
            f"[green]{up.get('succeeded', 0)} ✓[/green]  "
            f"[red]{up.get('failed', 0)} ✗[/red]"
            f"  of {up.get('executed', 0)} statements"
        )

    if result.errors:
        for err in result.errors:
            table.add_row("[red]Error[/red]", f"[red dim]{err[:120]}[/red dim]")

    border_style = "green" if result.success else "red"
    console.print(Panel(table, title="[bold]Ingestion Result[/bold]", border_style=border_style))


# ── Ontology graph preview ─────────────────────────────────────────────────────

def print_graph_preview(graph, max_nodes: int = 15, max_rels: int = 10) -> None:
    """Print a preview table of extracted nodes and relationships."""
    if graph is None:
        return

    # Nodes table
    node_table = Table(
        title=f"[bold cyan]Extracted Nodes ({len(graph.nodes)})[/bold cyan]",
        box=box.ROUNDED,
        border_style="cyan",
        show_lines=False,
    )
    node_table.add_column("Label(s)", style="cyan", no_wrap=True, width=18)
    node_table.add_column("Name", style="bold white", width=28)
    node_table.add_column("Description", style="dim", overflow="fold")

    for node in graph.nodes[:max_nodes]:
        labels = ":".join(node.labels)
        desc = node.description[:80] + "…" if len(node.description) > 80 else node.description
        node_table.add_row(labels, node.name, desc)

    if len(graph.nodes) > max_nodes:
        node_table.add_row(
            "…", f"[dim]+ {len(graph.nodes) - max_nodes} more nodes[/dim]", ""
        )

    # Relationships table
    id_to_name = {n.id: n.name for n in graph.nodes}
    rel_table = Table(
        title=f"[bold magenta]Relationships ({len(graph.relationships)})[/bold magenta]",
        box=box.ROUNDED,
        border_style="magenta",
        show_lines=False,
    )
    rel_table.add_column("From", style="white", width=20)
    rel_table.add_column("Type", style="bold yellow", width=18)
    rel_table.add_column("To", style="white", width=20)

    for rel in graph.relationships[:max_rels]:
        from_name = id_to_name.get(rel.from_id, rel.from_id)[:22]
        to_name = id_to_name.get(rel.to_id, rel.to_id)[:22]
        rel_table.add_row(from_name, rel.type, to_name)

    if len(graph.relationships) > max_rels:
        rel_table.add_row(
            "…", f"[dim]+{len(graph.relationships) - max_rels} more[/dim]", ""
        )

    console.print(node_table)
    console.print(rel_table)


# ── Augmentation plan preview ──────────────────────────────────────────────────

def print_augmentation_plan(plan) -> None:
    """Display the augmentation decision table."""
    if plan is None:
        return

    table = Table(
        title="[bold yellow]Augmentation Plan[/bold yellow]",
        box=box.ROUNDED,
        border_style="yellow",
    )
    table.add_column("Action", style="bold", width=12)
    table.add_column("New Node", style="white", width=25)
    table.add_column("Existing Node", style="dim", width=25)
    table.add_column("Reason", style="dim italic", overflow="fold")

    colors = {
        "MERGE": "green", "LINK": "cyan",
        "SKIP": "dim", "CREATE_NEW": "magenta"
    }

    for node in plan.truly_new_nodes[:10]:
        table.add_row("[magenta]CREATE[/magenta]", node.name, "—", "Genuinely new concept")

    for match in plan.matched_nodes[:15]:
        color = colors.get(match.recommendation, "white")
        table.add_row(
            f"[{color}]{match.recommendation}[/{color}]",
            match.new_node.name,
            match.existing_node_name,
            match.similarity_reason,
        )

    total_new = len(plan.truly_new_nodes)
    total_matched = len(plan.matched_nodes)
    if total_new + total_matched > 25:
        table.add_row("…", f"[dim]+{total_new + total_matched - 25} more[/dim]", "", "")

    console.print(table)


# ── Cypher file preview ────────────────────────────────────────────────────────

def print_cypher_preview(cypher_path: str, max_lines: int = 30) -> None:
    """Syntax-highlight the first N lines of the generated Cypher file."""
    path = Path(cypher_path)
    if not path.exists():
        return
    lines = path.read_text(encoding="utf-8").splitlines()[:max_lines]
    preview = "\n".join(lines)
    if len(path.read_text(encoding="utf-8").splitlines()) > max_lines:
        preview += f"\n// … ({path.stat().st_size // 1024} KB total)"

    console.print(
        Panel(
            Syntax(preview, "cypher", theme="monokai", line_numbers=True),
            title=f"[bold]Cypher Preview — {path.name}[/bold]",
            border_style="blue",
        )
    )


# ── Batch summary ──────────────────────────────────────────────────────────────

def print_batch_summary(results: list) -> None:
    """Print a one-row-per-file summary table for batch ingestion."""
    table = Table(
        title="[bold]Batch Ingestion Summary[/bold]",
        box=box.ROUNDED,
        border_style="blue",
    )
    table.add_column("File", width=30)
    table.add_column("Status", width=10)
    table.add_column("Mode", width=10)
    table.add_column("Nodes", justify="right", width=7)
    table.add_column("Rels", justify="right", width=7)
    table.add_column("Time", justify="right", width=8)

    for r in results:
        status_cell = "[green]✓[/green]" if r.success else "[red]✗[/red]"
        mode_cell = f"[cyan]{r.mode}[/cyan]" if r.mode == "new" else f"[yellow]{r.mode}[/yellow]"
        table.add_row(
            Path(r.source_file).name[:30],
            status_cell,
            mode_cell,
            str(r.node_count),
            str(r.relationship_count),
            f"{r.elapsed_seconds}s",
        )

    total_nodes = sum(r.node_count for r in results)
    total_rels = sum(r.relationship_count for r in results)
    successes = sum(1 for r in results if r.success)
    console.print(table)
    console.print(
        f"  [bold green]{successes}/{len(results)} files succeeded[/bold green] · "
        f"[cyan]{total_nodes} nodes[/cyan] · "
        f"[magenta]{total_rels} relationships[/magenta] ingested total."
    )
