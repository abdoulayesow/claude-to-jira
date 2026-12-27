"""
Workflow: Generate contextualized user personas for AgriConnect Guinea.
"""
from typing import Any

from rich.console import Console
from rich.panel import Panel

from ..claude_client import ClaudeClient
from ..jira_client import JiraClient
from . import make_jira_result

console = Console()

PROMPT = """Génère 3 personas détaillés pour AgriConnect Guinea.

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

Personas requis:
1. Agriculteur de riz (région Kindia)
2. Restauratrice (Conakry)
3. Transporteur logistique (route Kindia-Conakry)
"""


def run(
    claude: ClaudeClient,
    jira: JiraClient,
    push_to_jira: bool = False,
    count: int = 3,
    region: str = "Guinea",
    **kwargs: Any,
) -> dict[str, Any] | None:
    """Generate personas and optionally push to Jira as documentation."""
    console.print("[bold]Generating personas with Claude AI...[/bold]")

    prompt = PROMPT
    try:
        persona_count = int(count)
    except (ValueError, TypeError):
        persona_count = 3
    if persona_count != 3 or region != "Guinea":
        prompt = prompt.replace("3 personas", f"{persona_count} personas")
        prompt = prompt.replace("AgriConnect Guinea", f"AgriConnect {region}")

    result = claude.generate_json(prompt)
    if not result:
        console.print("[red]Failed to generate personas.[/red]")
        return None

    personas = result.get("personas", [])

    # Display results
    for i, p in enumerate(personas):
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
        try:
            description = "# User Personas — AgriConnect Guinea\n\n"
            for p in personas:
                description += f"## {p.get('name', '?')} — {p.get('role', '?')}\n"
                description += f"- Location: {p.get('location', '?')}\n"
                description += f"- Device: {p.get('device', '?')}\n"
                description += f"- Literacy: {p.get('literacy_level', '?')}\n"
                description += f"- Quote: \"{p.get('quote_fr', '?')}\"\n"
                description += f"- Goals: {', '.join(p.get('goals', []))}\n"
                description += f"- Pain Points: {', '.join(p.get('pain_points', []))}\n\n"

            res = jira.create_task(
                "User Personas -- AgriConnect Guinea",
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

    console.print(f"\n[green]Generated {len(personas)} personas[/green]")
    result["jira_result"] = jira_result
    return result
