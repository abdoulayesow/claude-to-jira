"""
Workflow: Generate multi-audience release notes for AgriConnect.
"""
from typing import Any

from rich.console import Console
from rich.panel import Panel

from ..claude_client import ClaudeClient
from ..jira_client import JiraClient
from . import make_jira_result

console = Console()

CHANGELOG = """AgriConnect v0.2.0 — Changelog technique:
- feat: Intégration paiement Orange Money (API v2)
- fix: Synchronisation hors-ligne corrigée (conflit de données résolu)
- feat: Support langue Soussou ajouté (3ème langue)
- feat: Tableau de bord vendeur avec statistiques de vente
- perf: Compression images pour réseau 2G (<50kb)
- feat: Système de notation acheteurs/vendeurs (1-5 étoiles)
- feat: Notifications SMS pour nouvelles commandes
- fix: Correction géolocalisation Android 8.x"""

PROMPT = f"""À partir de ce changelog technique, génère des release notes adaptées pour 3 audiences différentes:

{CHANGELOG}

Retourne ce JSON exact:
{{
  "version": "0.2.0",
  "notes": {{
    "agriculteurs": {{
      "title": "...",
      "intro": "...",
      "changes": ["...", "..."],
      "tone": "..."
    }},
    "stakeholders": {{
      "title": "...",
      "intro": "...",
      "changes": ["...", "..."],
      "business_impact": "...",
      "kpis_impacted": ["...", "..."]
    }},
    "support": {{
      "title": "...",
      "intro": "...",
      "changes": ["...", "..."],
      "breaking_changes": ["...", "..."],
      "known_issues": ["...", "..."]
    }}
  }}
}}

Règles:
- agriculteurs: langage simple, pas de jargon technique, ton chaleureux
- stakeholders: focus business impact, KPIs, ROI
- support: détails techniques, changements incompatibles, problèmes connus"""


def run(
    claude: ClaudeClient,
    jira: JiraClient,
    push_to_jira: bool = False,
    version: str = "v0.2.0",
    **kwargs: Any,
) -> dict[str, Any] | None:
    """Generate multi-audience release notes and optionally push to Jira."""
    console.print("[bold]Generating release notes with Claude AI...[/bold]")

    prompt = PROMPT
    if version != "v0.2.0":
        prompt = prompt.replace("v0.2.0", version)

    result = claude.generate_json(prompt)
    if not result:
        console.print("[red]Failed to generate release notes.[/red]")
        return None

    notes = result.get("notes", {})

    # Display agriculteurs panel
    agri = notes.get("agriculteurs", {})
    if agri:
        changes = "\n".join(f"  - {c}" for c in agri.get("changes", []))
        console.print(Panel(
            f"[bold]{agri.get('title', '')}[/bold]\n\n"
            f"{agri.get('intro', '')}\n\n"
            f"[green]{changes}[/green]",
            title=f"Pour les Agriculteurs — v{version}",
            border_style="green",
        ))

    # Display stakeholders panel
    stake = notes.get("stakeholders", {})
    if stake:
        changes = "\n".join(f"  - {c}" for c in stake.get("changes", []))
        kpis = ", ".join(stake.get("kpis_impacted", []))
        console.print(Panel(
            f"[bold]{stake.get('title', '')}[/bold]\n\n"
            f"{stake.get('intro', '')}\n\n"
            f"[blue]{changes}[/blue]\n\n"
            f"[bold]Business Impact:[/bold] {stake.get('business_impact', '')}\n"
            f"[bold]KPIs Impacted:[/bold] {kpis}",
            title=f"Pour les Stakeholders — v{version}",
            border_style="blue",
        ))

    # Display support panel
    support = notes.get("support", {})
    if support:
        changes = "\n".join(f"  - {c}" for c in support.get("changes", []))
        breaking = "\n".join(f"  - {b}" for b in support.get("breaking_changes", []))
        known = "\n".join(f"  - {k}" for k in support.get("known_issues", []))
        console.print(Panel(
            f"[bold]{support.get('title', '')}[/bold]\n\n"
            f"{support.get('intro', '')}\n\n"
            f"{changes}\n\n"
            f"[red bold]Breaking Changes:[/red bold]\n{breaking}\n\n"
            f"[yellow bold]Known Issues:[/yellow bold]\n{known}",
            title=f"Pour le Support — v{version}",
            border_style="yellow",
        ))

    # Jira push
    jira_result = make_jira_result()
    if push_to_jira and jira is not None:
        try:
            description = f"# Release Notes — AgriConnect v{version}\n\n"
            for audience, data in notes.items():
                description += f"## {data.get('title', audience)}\n\n"
                description += f"{data.get('intro', '')}\n\n"
                for c in data.get("changes", []):
                    description += f"- {c}\n"
                if data.get("business_impact"):
                    description += f"\n**Business Impact:** {data['business_impact']}\n"
                if data.get("breaking_changes"):
                    description += "\n**Breaking Changes:**\n"
                    for b in data["breaking_changes"]:
                        description += f"- {b}\n"
                if data.get("known_issues"):
                    description += "\n**Known Issues:**\n"
                    for k in data["known_issues"]:
                        description += f"- {k}\n"
                description += "\n"

            res = jira.create_task(
                f"Release Notes — AgriConnect v{version}",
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

    console.print(f"\n[green]Generated release notes for {len(notes)} audiences[/green]")
    result["jira_result"] = jira_result
    return result
