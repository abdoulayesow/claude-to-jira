"""
Workflow: Generate multi-audience release notes for AgriConnect.
"""
from typing import Any

from rich.console import Console
from rich.panel import Panel

from .. import config
from ..claude_client import ClaudeClient
from ..jira_client import JiraClient
from . import ask, fill, for_display, make_jira_result, push_task

console = Console()

_SECTION = {
    "title": "", "intro": "", "changes": [""], "business_impact": "",
    "kpis_impacted": [""], "breaking_changes": [""], "known_issues": [""],
}
LIKE = {"notes": {"agriculteurs": _SECTION, "stakeholders": _SECTION, "support": _SECTION}}

CHANGELOG = """AgriConnect — Changelog technique:
- feat: Intégration paiement Orange Money (API v2)
- fix: Synchronisation hors-ligne corrigée (conflit de données résolu)
- feat: Support langue Soussou ajouté (3ème langue)
- feat: Tableau de bord vendeur avec statistiques de vente
- perf: Compression images pour réseau 2G (<50kb)
- feat: Système de notation acheteurs/vendeurs (1-5 étoiles)
- feat: Notifications SMS pour nouvelles commandes
- fix: Correction géolocalisation Android 8.x"""

PROMPT = f"""À partir de ce changelog technique, génère les release notes de la version [[version]], adaptées pour 3 audiences différentes:

{CHANGELOG}

Retourne ce JSON exact:
{{
  "version": "[[version]]",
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

    prompt = fill(PROMPT, version=version)
    result = ask(claude, prompt, LIKE, lambda answer: any(s["changes"] for s in answer["notes"].values()))
    if not result:
        console.print("[red]Failed to generate release notes.[/red]")
        return None

    result["version"] = version
    notes = {name: result["notes"][name] for name in LIKE["notes"]}

    shown = for_display(notes)

    # Display agriculteurs panel
    agri = shown.get("agriculteurs", {})
    if agri:
        changes = "\n".join(f"  - {c}" for c in agri.get("changes", []))
        console.print(Panel(
            f"[bold]{agri.get('title', '')}[/bold]\n\n"
            f"{agri.get('intro', '')}\n\n"
            f"[green]{changes}[/green]",
            title=f"Pour les Agriculteurs — {for_display(version)}",
            border_style="green",
        ))

    # Display stakeholders panel
    stake = shown.get("stakeholders", {})
    if stake:
        changes = "\n".join(f"  - {c}" for c in stake.get("changes", []))
        kpis = ", ".join(stake.get("kpis_impacted", []))
        console.print(Panel(
            f"[bold]{stake.get('title', '')}[/bold]\n\n"
            f"{stake.get('intro', '')}\n\n"
            f"[blue]{changes}[/blue]\n\n"
            f"[bold]Business Impact:[/bold] {stake.get('business_impact', '')}\n"
            f"[bold]KPIs Impacted:[/bold] {kpis}",
            title=f"Pour les Stakeholders — {for_display(version)}",
            border_style="blue",
        ))

    # Display support panel
    support = shown.get("support", {})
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
            title=f"Pour le Support — {for_display(version)}",
            border_style="yellow",
        ))

    # Jira push
    jira_result = make_jira_result()
    if push_to_jira and jira is not None:
        title = f"Release Notes — {config.PROJECT_NAME} {version}"
        description = f"# {title}\n\n"
        for audience, data in notes.items():
            description += f"## {data.get('title', audience)}\n\n"
            description += f"{data.get('intro', '')}\n\n"
            for c in data.get("changes", []):
                description += f"- {c}\n"
            if data.get("business_impact"):
                description += f"\n**Business Impact:** {data['business_impact']}\n"
            if data.get("kpis_impacted"):
                description += f"\n**KPIs Impacted:** {', '.join(data['kpis_impacted'])}\n"
            for heading, key in (("Breaking Changes", "breaking_changes"), ("Known Issues", "known_issues")):
                if data.get(key):
                    description += f"\n**{heading}:**\n\n" + "".join(f"- {item}\n" for item in data[key])
            description += "\n"
        jira_result = push_task(jira, title, description)

    console.print(f"\n[green]Generated release notes for {len(notes)} audiences[/green]")
    result["jira_result"] = jira_result
    return result
