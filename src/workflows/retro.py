"""
Workflow: Generate 4L Retrospective template for AgriConnect team.
"""
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from ..claude_client import ClaudeClient
from ..jira_client import JiraClient
from . import make_jira_result

console = Console()

PROMPT = """Génère un template de rétrospective 4L (Apprécié, Appris, Manqué, Aspiré) pour l'équipe AgriConnect Guinea.

Contexte:
- Sprint 3 terminé
- Équipe distribuée: Conakry, Abidjan, Dakar
- Fonctionnalités livrées: Orange Money, mode hors-ligne, support Soussou
- Challenges: connectivité, fuseaux horaires, tests terrain

Retourne ce JSON exact:
{
  "sprint": "Sprint 3",
  "team": "AgriConnect Guinea",
  "icebreaker": {
    "question": "...",
    "context": "..."
  },
  "liked": [
    {"item": "...", "detail": "...", "who": "..."}
  ],
  "learned": [
    {"item": "...", "detail": "...", "who": "..."}
  ],
  "lacked": [
    {"item": "...", "detail": "...", "who": "..."}
  ],
  "longed_for": [
    {"item": "...", "detail": "...", "who": "..."}
  ],
  "discussion_topics": [
    {"topic": "...", "time_minutes": 10}
  ],
  "action_items": [
    {"action": "...", "owner": "...", "deadline": "Sprint 4"}
  ]
}

Règles:
- 3-5 items par section 4L
- Icebreaker adapté à la culture ouest-africaine
- Mentionner les rôles: dev mobile, dev backend, QA terrain, PO, Scrum Master
- Actions concrètes avec owners et deadlines"""


def run(
    claude: ClaudeClient,
    jira: JiraClient,
    push_to_jira: bool = False,
    sprint_number: int = 3,
    **kwargs: Any,
) -> dict[str, Any] | None:
    """Generate 4L retrospective template and optionally push to Jira."""
    console.print("[bold]Generating retrospective template with Claude AI...[/bold]")

    prompt = PROMPT
    try:
        sprint_num = int(sprint_number)
    except (ValueError, TypeError):
        sprint_num = 3
    if sprint_num != 3:
        prompt = prompt.replace("Sprint 3", f"Sprint {sprint_num}")

    result = claude.generate_json(prompt)
    if not result:
        console.print("[red]Failed to generate retrospective.[/red]")
        return None

    sprint = result.get("sprint", "Sprint 3")
    icebreaker = result.get("icebreaker", {})

    # Display icebreaker
    console.print(Panel(
        f"[bold]{icebreaker.get('question', '')}[/bold]\n\n"
        f"[dim]{icebreaker.get('context', '')}[/dim]",
        title="Icebreaker",
        border_style="cyan",
    ))

    # Display 4L sections
    sections = [
        ("Liked", "liked", "green"),
        ("Learned", "learned", "blue"),
        ("Lacked", "lacked", "red"),
        ("Longed For", "longed_for", "yellow"),
    ]
    for label, key, color in sections:
        items = result.get(key, [])
        content = ""
        for item in items:
            content += f"[bold]{item.get('item', '')}[/bold]\n"
            content += f"  {item.get('detail', '')}\n"
            content += f"  [dim]— {item.get('who', '')}[/dim]\n\n"
        console.print(Panel(
            content.strip(),
            title=f"{label} ({len(items)})",
            border_style=color,
        ))

    # Discussion topics table
    topics = result.get("discussion_topics", [])
    if topics:
        topic_table = Table(title="Discussion Topics")
        topic_table.add_column("Topic", style="cyan", min_width=30)
        topic_table.add_column("Time (min)", justify="right")
        for t in topics:
            topic_table.add_row(t.get("topic", ""), str(t.get("time_minutes", "")))
        console.print(topic_table)

    # Action items table
    actions = result.get("action_items", [])
    if actions:
        action_table = Table(title="Action Items")
        action_table.add_column("Action", style="bold", min_width=30)
        action_table.add_column("Owner", style="cyan")
        action_table.add_column("Deadline")
        for a in actions:
            action_table.add_row(
                a.get("action", ""),
                a.get("owner", ""),
                a.get("deadline", ""),
            )
        console.print(action_table)

    # Jira push
    jira_result = make_jira_result()
    if push_to_jira and jira is not None:
        try:
            description = f"# Retrospective 4L — {sprint}\n\n"
            description += f"## Icebreaker\n\n{icebreaker.get('question', '')}\n\n"

            for label, key, _ in sections:
                description += f"## {label}\n\n"
                for item in result.get(key, []):
                    description += f"- **{item.get('item', '')}**: {item.get('detail', '')} ({item.get('who', '')})\n"
                description += "\n"

            if topics:
                description += "## Discussion Topics\n\n"
                for t in topics:
                    description += f"- {t.get('topic', '')} ({t.get('time_minutes', '')} min)\n"
                description += "\n"

            if actions:
                description += "## Action Items\n\n"
                for a in actions:
                    description += f"- {a.get('action', '')} — Owner: {a.get('owner', '')} — Deadline: {a.get('deadline', '')}\n"

            res = jira.create_task(
                f"Retrospective 4L — {sprint}",
                description,
            )
            if "key" in res:
                jira_result["jira_success"] = True
                jira_result["jira_keys"].append(res["key"])
            elif "error" in res:
                jira_result["jira_errors"].append(res["error"])
        except Exception as e:
            jira_result["jira_errors"].append(str(e))
            console.print(f"[red]Jira push failed: {e}[/red]")

    console.print(f"\n[green]Generated 4L retrospective for {sprint}[/green]")
    result["jira_result"] = jira_result
    return result
