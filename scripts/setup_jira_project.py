#!/usr/bin/env python3
"""
Setup script — verify Jira configuration and display project info.

Usage:
    python scripts/setup_jira_project.py
"""
import sys
from pathlib import Path

# Add project root to path so we can import src modules
sys.path.insert(0, str(Path(__file__).parent.parent))

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from src import config
from src.jira_client import JiraClient, JiraError

console = Console()


def main():
    """Verify Jira setup and display project configuration."""
    console.print(Panel(
        "[bold blue]Claude to Jira: setup check[/bold blue]\n\n"
        "Checking Jira configuration and connectivity...",
        border_style="blue",
    ))

    # 1. Validate config
    missing = config.missing_jira_config()
    if missing:
        console.print(f"[red]Missing environment variables: {', '.join(missing)}[/red]")
        console.print("[dim]Copy .env.example to .env and fill in your credentials.[/dim]")
        sys.exit(1)

    console.print("[green]Configuration loaded[/green]")
    console.print(f"  Base URL: {config.JIRA_BASE_URL}")
    console.print(f"  Project Key: {config.JIRA_PROJECT_KEY}")
    console.print(f"  Email: {config.JIRA_EMAIL}")

    # 2. Test connection
    jira = JiraClient()
    console.print("\n[bold]Testing Jira connection...[/bold]")
    if not jira.test_connection():
        console.print("[red]Cannot connect to Jira. Check your credentials.[/red]")
        sys.exit(1)

    # 3. List projects
    console.print("\n[bold]Projects:[/bold]")
    projects = jira.get_projects()
    if projects:
        proj_table = Table(title="Jira Projects")
        proj_table.add_column("Key", style="bold cyan")
        proj_table.add_column("Name")
        proj_table.add_column("Type", style="dim")
        for p in projects:
            proj_table.add_row(
                p.get("key", "?"),
                p.get("name", "?"),
                p.get("projectTypeKey", "?"),
            )
        console.print(proj_table)
    else:
        console.print("[yellow]No projects found.[/yellow]")

    # 4. List issue types
    console.print("\n[bold]Issue Types:[/bold]")
    issue_types = jira.get_issue_types()
    has_story = False
    has_epic = False
    if issue_types:
        type_table = Table(title="Available Issue Types")
        type_table.add_column("Name", style="bold")
        type_table.add_column("Subtask?", justify="center")
        type_table.add_column("Description", style="dim", max_width=50)
        for it in issue_types:
            name = it.get("name", "?")
            if name == "Story":
                has_story = True
            if name == "Epic":
                has_epic = True
            type_table.add_row(
                name,
                "Yes" if it.get("subtask", False) else "No",
                (it.get("description", "") or "")[:50],
            )
        console.print(type_table)
    else:
        console.print("[yellow]No issue types found.[/yellow]")

    # 5. List boards
    console.print("\n[bold]Boards:[/bold]")
    boards = jira.get_boards()
    if boards:
        for b in boards:
            console.print(f"  [{b.get('id')}] {b.get('name', '?')} ({b.get('type', '?')})")
    else:
        console.print("[yellow]No boards found.[/yellow]")

    # 6. Summary
    warnings = []
    if not has_story:
        warnings.append("Story issue type not found — will fall back to Task")
    if not has_epic:
        warnings.append("Epic issue type not found — epic creation may fail")

    target_project = [p for p in projects if p.get("key") == config.JIRA_PROJECT_KEY]
    if not target_project:
        warnings.append(f"Project '{config.JIRA_PROJECT_KEY}' not found in accessible projects")

    status = "[green]Ready[/green]" if not warnings else "[yellow]Ready with warnings[/yellow]"
    warning_text = ""
    if warnings:
        warning_text = "\n\n[yellow]Warnings:[/yellow]\n" + "\n".join(f"  - {w}" for w in warnings)

    console.print(Panel(
        f"Status: {status}{warning_text}",
        title="Setup Summary",
        border_style="green" if not warnings else "yellow",
    ))


if __name__ == "__main__":
    try:
        main()
    except JiraError as e:
        console.print(f"[red]{e}[/red]")
        sys.exit(1)
