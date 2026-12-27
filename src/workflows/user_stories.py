"""
Workflow: Generate Epic + User Stories for AgriConnect and push to Jira.
"""
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from ..claude_client import ClaudeClient
from ..jira_client import JiraClient
from . import make_jira_result

console = Console()


def _normalize_acceptance_criteria(story: dict) -> list[str]:
    """Normalize acceptance_criteria field to a list of strings."""
    ac = story.get("acceptance_criteria", [])
    return [ac] if isinstance(ac, str) else ac


def _display_stories(epic: dict, stories: list[dict]) -> None:
    """Display epic and stories in the terminal using Rich panels and tables.

    Args:
        epic: Dict with 'summary' and 'description' keys.
        stories: List of story dicts with summary, user_story,
            acceptance_criteria, story_points, and priority.
    """
    # Display Epic
    console.print(Panel(
        f"[bold]{epic.get('summary', '')}[/bold]\n\n{epic.get('description', '')}",
        title="Epic",
        border_style="magenta",
    ))

    # Display each story
    for i, story in enumerate(stories, 1):
        ac = _normalize_acceptance_criteria(story)
        ac_text = "\n".join(f"  [green]- {c}[/green]" for c in ac)

        console.print(Panel(
            f"[bold]{story.get('summary', '')}[/bold]\n\n"
            f"[italic]{story.get('user_story', '')}[/italic]\n\n"
            f"[bold]Acceptance Criteria:[/bold]\n{ac_text}\n\n"
            f"Story Points: [bold]{story.get('story_points', '?')}[/bold] | "
            f"Priority: [bold]{story.get('priority', '?')}[/bold]",
            title=f"Story {i}",
            border_style="blue",
        ))

    # Summary table
    summary_table = Table(title="Stories Summary")
    summary_table.add_column("#", style="bold", width=3)
    summary_table.add_column("Summary", min_width=30)
    summary_table.add_column("Points", justify="right", style="cyan")
    summary_table.add_column("Priority", style="yellow")

    for i, story in enumerate(stories, 1):
        summary_table.add_row(
            str(i),
            story.get("summary", ""),
            str(story.get("story_points", "?")),
            story.get("priority", "?"),
        )
    console.print(summary_table)


PROMPT = """Génère un Epic et 5 User Stories pour AgriConnect Guinea.

Epic: "Mise en vente de produits par agriculteurs"
Personas: Mamadou (agriculteur de riz, Kindia), Fatoumata (restauratrice, Conakry)

Retourne ce JSON exact:
{
  "epic": {
    "summary": "...",
    "description": "..."
  },
  "stories": [
    {
      "summary": "...",
      "user_story": "En tant que [persona], je veux [capacité], afin de [bénéfice]",
      "acceptance_criteria": [
        "Étant donné [contexte], Quand [action], Alors [résultat]"
      ],
      "story_points": 5,
      "priority": "Haute"
    }
  ]
}

Règles:
- 5 stories couvrant le parcours complet de mise en vente
- Story points en Fibonacci (1, 2, 3, 5, 8, 13)
- Critères d'acceptation en Étant donné/Quand/Alors (2-4 par story)
- Penser offline-first (réseau 2G/3G instable en zone rurale)
- Penser low literacy (interfaces visuelles, audio, icônes)
- Inclure Orange Money comme moyen de paiement
- Utiliser les vrais personas Mamadou et Fatoumata
- Priorités: Haute, Moyenne, Basse"""


def run(
    claude: ClaudeClient,
    jira: JiraClient,
    push_to_jira: bool = False,
    epic_theme: str = "Mise en vente de produits par agriculteurs",
    story_count: int = 5,
    **kwargs: Any,
) -> dict[str, Any] | None:
    """Generate Epic + User Stories and optionally push to Jira."""
    console.print("[bold]Generating user stories with Claude AI...[/bold]")

    prompt = PROMPT
    if epic_theme != "Mise en vente de produits par agriculteurs":
        prompt = prompt.replace(
            "Mise en vente de produits par agriculteurs", epic_theme
        )
    try:
        num_stories = int(story_count)
    except (ValueError, TypeError):
        num_stories = 5
    if num_stories != 5:
        prompt = prompt.replace("5 User Stories", f"{num_stories} User Stories")
        prompt = prompt.replace("5 stories couvrant", f"{num_stories} stories couvrant")

    result = claude.generate_json(prompt)
    if not result:
        console.print("[red]Failed to generate user stories.[/red]")
        return None

    epic = result.get("epic", {})
    stories = result.get("stories", [])

    _display_stories(epic, stories)

    # Jira push — critical sequence: Epic first, then child stories
    jira_result = make_jira_result()
    if push_to_jira and jira is not None:
        try:
            # 1. Create Epic
            epic_key = None
            try:
                epic_res = jira.create_epic(
                    epic.get("summary", "AgriConnect — Mise en vente"),
                    epic.get("description", ""),
                )
                if "error" in epic_res:
                    jira_result["jira_errors"].append(f"Epic: {epic_res['error']}")
                    console.print("[yellow]Epic creation failed, stories will be standalone.[/yellow]")
                else:
                    epic_key = epic_res.get("key")
                    jira_result["jira_keys"].append(epic_key)
                    console.print(f"  [green]Epic created: {epic_key}[/green]")
            except Exception as e:
                jira_result["jira_errors"].append(f"Epic: {e}")
                console.print(f"[yellow]Epic creation failed ({e}), continuing with standalone stories.[/yellow]")

            # 2. Build story issues and create batch
            story_issues = []
            for story in stories:
                ac = _normalize_acceptance_criteria(story)

                description = f"{story.get('user_story', '')}\n\n"
                description += "## Acceptance Criteria\n\n"
                for c in ac:
                    description += f"- {c}\n"

                story_issues.append({
                    "summary": story.get("summary", "Untitled Story"),
                    "description": description,
                    "priority": story.get("priority", "Medium"),
                    "story_points": story.get("story_points"),
                })

            batch_results = jira.create_issues_batch(story_issues, parent_key=epic_key)
            for r in batch_results:
                if "key" in r:
                    jira_result["jira_keys"].append(r["key"])
                elif "error" in r:
                    jira_result["jira_errors"].append(r["error"])

            created_count = len([r for r in batch_results if "key" in r])
            console.print(
                f"\n  [green]Created {created_count}/{len(stories)} stories"
                f"{f' under {epic_key}' if epic_key else ''}[/green]"
            )
            jira_result["jira_success"] = created_count > 0
        except Exception as e:
            jira_result["jira_errors"].append(str(e))
            console.print(f"[red]Jira push failed: {e}[/red]")

    total_points = sum(s.get("story_points", 0) for s in stories)
    console.print(f"\n[green]Generated {len(stories)} stories ({total_points} total points)[/green]")
    result["jira_result"] = jira_result
    return result
