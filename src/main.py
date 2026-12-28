"""
Claude to Jira: command line entry point.

Usage:
    python -m src.main              # Interactive menu
    python -m src.main --demo personas
    python -m src.main --demo stories --push-to-jira
    python -m src.main --test
    python -m src.main --web        # Launch web dashboard on port 5000
    python -m src.main --web --port 8080
"""
import logging
import os

import click
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table

from . import config
from .claude_client import ClaudeClient
from .jira_client import JiraClient, JiraError

console = Console()

BANNER = "[bold blue]Claude to Jira[/bold blue] [dim]prototype[/dim]"

DEMOS = {
    "personas": ("Personas", "src.workflows.personas"),
    "rice": ("RICE Scoring", "src.workflows.rice_scoring"),
    "stories": ("User Stories > Jira", "src.workflows.user_stories"),
    "backlog-review": ("Backlog Review", "src.workflows.backlog_review"),
    "release-notes": ("Release Notes", "src.workflows.release_notes"),
    "retro": ("Retro Assistant", "src.workflows.retro"),
}


def _run_demo(name: str, claude: ClaudeClient, jira: JiraClient, push: bool = False) -> bool:
    """Run a workflow. Return False if it failed or if Jira did not accept everything."""
    import importlib
    label, module_path = DEMOS[name]
    console.print(f"\n[bold cyan]{'='*60}[/bold cyan]")
    console.print(f"[bold]{label}[/bold]")
    console.print(f"[bold cyan]{'='*60}[/bold cyan]\n")

    mod = importlib.import_module(module_path)
    try:
        result = mod.run(claude, jira, push_to_jira=push)
    except JiraError as e:
        console.print(f"[red]{escape(str(e))}[/red]")
        return False
    if not result:
        return False
    if not push:
        return True
    written = result.get("jira_result") or {}
    keys, errors = written.get("jira_keys", []), written.get("jira_errors", [])
    if keys:
        console.print(f"[green]Created in Jira: {', '.join(keys)}[/green]")
    for error in errors:
        console.print(f"[red]Not created in Jira: {escape(str(error))}[/red]")
    return not errors


def _ask_push() -> bool:
    """Ask before writing to Jira. The default answer is no."""
    return Confirm.ask("Write the result to Jira?", default=False)


def _test_connections(claude: ClaudeClient, jira: JiraClient) -> bool:
    """Check Claude and Jira without spending Claude tokens."""
    claude_ok = claude.check_model()
    if claude_ok:
        console.print(f"[green]Claude model available: {claude.model}[/green]")
    jira_ok = jira.test_connection()
    if jira_ok:
        for p in jira.get_projects():
            console.print(f"  {p['key']}: {p['name']}")
    return claude_ok and jira_ok


def interactive_menu(claude: ClaudeClient, jira: JiraClient):
    """Interactive demo selector."""
    while True:
        console.print("\n[bold]DEMO MENU:[/bold]")
        table = Table(show_header=False, box=None, padding=(0, 2))
        for i, (key, (label, _)) in enumerate(DEMOS.items(), 1):
            table.add_row(f"[bold]{i}[/bold]", label, f"[dim]{key}[/dim]")
        full, check = len(DEMOS) + 1, len(DEMOS) + 2
        table.add_row(f"[bold]{full}[/bold]", "Full Demo (all in sequence)", "")
        table.add_row(f"[bold]{check}[/bold]", "Test Connections", "")
        table.add_row("[bold]0[/bold]", "Exit", "")
        console.print(table)

        choice = Prompt.ask("\nChoice", choices=[str(i) for i in range(check + 1)], default="0")

        if choice == "0":
            console.print("\n[bold green]Goodbye[/bold green]")
            break
        elif choice == str(check):
            console.print("\n[bold]Testing connections...[/bold]")
            _test_connections(claude, jira)
        elif choice == str(full):
            console.print("\n[bold green]RUNNING FULL DEMO...[/bold green]")
            push = _ask_push()
            failed = []
            for key in DEMOS:
                if not _run_demo(key, claude, jira, push=push and key != "backlog-review"):
                    failed.append(key)
                if key != list(DEMOS.keys())[-1]:
                    Prompt.ask("\n[dim]Press Enter to continue...[/dim]")
            if failed:
                console.print(f"\n[bold red]Finished, with failures: {', '.join(failed)}[/bold red]")
            else:
                console.print("\n[bold green]FULL DEMO COMPLETE![/bold green]")
        else:
            idx = int(choice) - 1
            keys = list(DEMOS.keys())
            if 0 <= idx < len(keys):
                name = keys[idx]
                push = name != "backlog-review" and _ask_push()
                _run_demo(name, claude, jira, push=push)

        Prompt.ask("\n[dim]Press Enter to return to menu...[/dim]")


@click.command()
@click.option("--demo", type=click.Choice(list(DEMOS.keys())), help="Run a specific demo")
@click.option("--push-to-jira", is_flag=True, help="Push generated content to Jira")
@click.option("--test", is_flag=True, help="Test API connections")
@click.option("--web", is_flag=True, help="Launch web dashboard")
@click.option("--port", type=int, default=5000, help="Port for web dashboard (default: 5000)")
@click.option("--verbose", is_flag=True, help="Show logs, including token usage")
def cli(demo: str | None, push_to_jira: bool, test: bool, web: bool, port: int, verbose: bool):
    """Draft agile documents with Claude and write them to Jira on request."""
    if verbose:
        logging.basicConfig(level=logging.INFO)
    console.print(BANNER)

    if web:
        from .web.app import create_app
        from .web.auth import login_configured
        console.print(f"\n[bold green]Starting the web dashboard on port {port}...[/bold green]")
        console.print(f"[dim]http://localhost:{port}[/dim]\n")
        # Without a login method the dashboard works, but only on this computer.
        try:
            app = create_app(require_login=login_configured())
        except RuntimeError as e:
            console.print(f"[red]{e}[/red]")
            raise SystemExit(1) from e
        app.run(host="127.0.0.1", port=port, debug=os.environ.get("FLASK_DEBUG", "false").lower() == "true")
        return

    # Validate config
    need_jira = demo is None or demo == "backlog-review" or push_to_jira
    missing = config.validate_config(need_jira=need_jira)
    if missing:
        console.print(Panel(
            f"[red]Missing environment variables: {', '.join(missing)}[/red]\n\n"
            f"Copy .env.example to .env and fill in your credentials:\n"
            f"  [dim]cp .env.example .env[/dim]",
            title="Configuration Required",
        ))
        raise SystemExit(1)

    claude = ClaudeClient()
    jira = JiraClient()

    if test:
        if not _test_connections(claude, jira):
            raise SystemExit(1)
        return

    if demo:
        if not _run_demo(demo, claude, jira, push=push_to_jira):
            raise SystemExit(1)
    else:
        interactive_menu(claude, jira)


if __name__ == "__main__":
    cli()
