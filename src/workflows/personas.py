"""
Workflow: Generate contextualized user personas for AgriConnect Guinea.
"""
from typing import Any

from rich.console import Console
from rich.panel import Panel

from .. import config
from ..claude_client import ClaudeClient
from ..jira_client import JiraClient
from . import ask, fill, for_display, make_jira_result, push_task

console = Console()

# Used when nobody chose a number or a region. Replace them with your own.
SAMPLE_PERSONAS = """Personas requis:
1. Agriculteur de riz (région Kindia)
2. Restauratrice (Conakry)
3. Transporteur logistique (route Kindia-Conakry)
"""

DEFAULT_REGION = "Guinea"

LIKE = {"personas": [{
    "name": "", "role": "", "location": "", "device": "", "literacy_level": "", "quote_fr": "",
    "goals": [""], "pain_points": [""], "barriers": [""], "apps_used": [""],
}]}

PROMPT = """Génère [[count]] personas détaillés pour AgriConnect. Région: [[region]].

Pour chaque persona, retourne un JSON avec cette structure exacte:
{
  "personas": [
    {
      "name": "...",
      "role": "...",
      "age": 45,
      "location": "...",
      "device": "...",
      "literacy_level": "...",
      "tech_comfort": "...",
      "goals": ["...", "..."],
      "pain_points": ["...", "..."],
      "apps_used": ["...", "..."],
      "quote_fr": "...",
      "barriers": ["...", "..."]
    }
  ]
}

[[profiles]]"""


def run(
    claude: ClaudeClient,
    jira: JiraClient,
    push_to_jira: bool = False,
    count: int = 3,
    region: str = DEFAULT_REGION,
    **kwargs: Any,
) -> dict[str, Any] | None:
    """Generate personas and optionally push to Jira as documentation."""
    console.print("[bold]Generating personas with Claude AI...[/bold]")

    is_sample = (count, region) == (3, DEFAULT_REGION)
    prompt = fill(
        PROMPT, count=count, region=region,
        profiles=SAMPLE_PERSONAS if is_sample else "Choisis des profils différents et utiles pour ce projet.",
    )
    result = ask(claude, prompt, LIKE, lambda answer: answer["personas"])
    if not result:
        console.print("[red]Failed to generate personas.[/red]")
        return None

    personas = result.get("personas", [])

    # Display results
    for i, p in enumerate(for_display(personas)):
        console.print(Panel(
            f"[bold]{p.get('name', '?')}[/bold] — {p.get('role', '?')}\n"
            f"{p.get('location', '?')} | {p.get('device', '?')} | Literacy: {p.get('literacy_level', '?')}\n\n"
            f"[italic]\"{p.get('quote_fr', '?')}\"[/italic]\n\n"
            f"[green]Goals:[/green] {', '.join(p.get('goals', []))}\n"
            f"[red]Pains:[/red] {', '.join(p.get('pain_points', []))}\n"
            f"[yellow]Barriers:[/yellow] {', '.join(p.get('barriers', []))}",
            title=f"Persona {i + 1}",
            border_style="blue",
        ))

    # Push to Jira as a documentation task
    jira_result = make_jira_result()
    if push_to_jira and jira is not None:
        description = f"# User Personas — {config.PROJECT_NAME}\n\n"
        for p in personas:
            description += f"## {p.get('name', '?')} — {p.get('role', '?')}\n"
            description += f"- Location: {p.get('location', '?')}\n"
            description += f"- Device: {p.get('device', '?')}\n"
            description += f"- Literacy: {p.get('literacy_level', '?')}\n"
            description += f"- Quote: \"{p.get('quote_fr', '?')}\"\n"
            description += f"- Goals: {', '.join(p.get('goals', []))}\n"
            description += f"- Pain Points: {', '.join(p.get('pain_points', []))}\n\n"
        jira_result = push_task(jira, f"User Personas — {config.PROJECT_NAME}", description)

    console.print(f"\n[green]Generated {len(personas)} personas[/green]")
    result["jira_result"] = jira_result
    return result
