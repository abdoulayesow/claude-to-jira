"""
Workflow: Generate Epic + User Stories for AgriConnect and push to Jira.
"""
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from ..claude_client import ClaudeClient
from ..jira_client import JiraClient
from . import ask, fill, for_display, make_jira_result, record_issue, to_number

console = Console()


def _display_stories(epic: dict, stories: list[dict]) -> None:
    """Display epic and stories in the terminal using Rich panels and tables.

    Args:
        epic: Dict with 'summary' and 'description' keys.
        stories: List of story dicts with summary, user_story,
            acceptance_criteria, story_points, and priority.
    """
    epic, stories = for_display(epic), for_display(stories)

    # Display Epic
    console.print(Panel(
        f"[bold]{epic.get('summary', '')}[/bold]\n\n{epic.get('description', '')}",
        title="Epic",
        border_style="magenta",
    ))

    # Display each story
    for i, story in enumerate(stories, 1):
        ac = story["acceptance_criteria"]
        ac_text = "\n".join(f"  [green]- {c}[/green]" for c in ac)

        console.print(Panel(
            f"[bold]{story.get('summary', '')}[/bold]\n\n"
            f"[italic]{story.get('user_story', '')}[/italic]\n\n"
            f"[bold]Acceptance Criteria:[/bold]\n{ac_text}\n\n"
            f"Story Points: [bold]{story['story_points'] or '?'}[/bold] | "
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
            str(story["story_points"] or "?"),
            story.get("priority", "?"),
        )
    console.print(summary_table)


DEFAULT_THEME = "Mise en vente de produits par agriculteurs"

LIKE = {
    "epic": {"summary": "", "description": ""},
    "stories": [{"summary": "", "user_story": "", "acceptance_criteria": [""], "priority": ""}],
}

PROMPT = """Génère un Epic et [[count]] User Stories pour AgriConnect Guinea.

Epic: "[[theme]]"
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
- [[count]] stories couvrant le parcours complet du thème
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
    epic_theme: str = DEFAULT_THEME,
    story_count: int = 5,
    **kwargs: Any,
) -> dict[str, Any] | None:
    """Generate Epic + User Stories and optionally push to Jira."""
    console.print("[bold]Generating user stories with Claude AI...[/bold]")

    prompt = fill(PROMPT, theme=epic_theme, count=story_count)
    result = ask(claude, prompt, LIKE, lambda answer: answer["epic"].get("summary") and answer["stories"])
    if not result:
        console.print("[red]Failed to generate user stories.[/red]")
        return None

    epic = result.get("epic", {})
    stories = result.get("stories", [])

    for story in stories:
        story["story_points"] = to_number(story.get("story_points"))

    _display_stories(epic, stories)

    # Jira push — critical sequence: Epic first, then child stories
    jira_result = make_jira_result()
    if push_to_jira and jira is not None:
        epic_title = epic["summary"]
        epic_res = jira.create_epic(epic_title, epic.get("description", ""))
        record_issue(jira_result, epic_title, epic_res)
        epic_key = epic_res.get("key")

        story_issues = []
        for story in stories:
            criteria = "".join(f"- {c}\n" for c in story["acceptance_criteria"])
            story_issues.append({
                "summary": story.get("summary") or "Untitled Story",
                "description": f"{story.get('user_story', '')}\n\n## Acceptance Criteria\n\n{criteria}",
                "priority": story.get("priority", "Medium"),
                "story_points": story["story_points"],
            })

        if epic_key:
            for issue, created in zip(story_issues, jira.create_issues_batch(story_issues, parent_key=epic_key), strict=True):
                record_issue(jira_result, issue["summary"], created)
        else:
            # Stories without their epic would have to be sorted or deleted by hand.
            jira_result["jira_errors"].append("The stories were not sent, because the epic was not created.")

    total_points = sum(s["story_points"] or 0 for s in stories)
    console.print(f"\n[green]Generated {len(stories)} stories ({total_points} total points)[/green]")
    result["jira_result"] = jira_result
    return result
