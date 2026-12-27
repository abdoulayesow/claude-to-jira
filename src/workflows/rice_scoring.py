"""
Workflow: RICE Scoring Matrix for AgriConnect features.
"""
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from ..claude_client import ClaudeClient
from ..jira_client import JiraClient
from . import make_jira_result

console = Console()

PROMPT = """Génère une matrice RICE scoring pour AgriConnect Guinea.

D'abord, définis la North Star Metric du produit, puis évalue 6-8 fonctionnalités clés.

Fonctionnalités à évaluer:
- Mise en vente de produits agricoles (product listing)
- Recherche acheteurs/fournisseurs (buyer search)
- Paiement Orange Money intégré
- Notifications SMS pour commandes
- Mode hors-ligne (offline mode)
- Système de réputation vendeurs/acheteurs
- Suivi de livraison (delivery tracking)
- Tableau de bord analytics

Pour chaque fonctionnalité, calcule le score RICE:
- Portée (Reach): nombre d'utilisateurs impactés par trimestre
- Impact: 0.25 (minimal), 0.5 (faible), 1 (moyen), 2 (élevé), 3 (massif)
- Confiance (Confidence): 0.5 à 1.0
- Effort: en person-months (0.5 à 6)
- Score RICE = (Portée × Impact × Confiance) / Effort

Retourne ce JSON exact:
{
  "north_star_metric": "...",
  "north_star_description": "...",
  "features": [
    {
      "name": "...",
      "description": "...",
      "reach": 5000,
      "impact": 2,
      "confidence": 0.8,
      "effort": 3,
      "rice_score": 2666.67,
      "rationale": "..."
    }
  ]
}

Trie les fonctionnalités par rice_score décroissant."""


def run(
    claude: ClaudeClient,
    jira: JiraClient,
    push_to_jira: bool = False,
    feature_count: int = 8,
    **kwargs: Any,
) -> dict[str, Any] | None:
    """Generate RICE scoring matrix and optionally push to Jira."""
    console.print("[bold]Generating RICE scoring matrix with Claude AI...[/bold]")

    prompt = PROMPT
    try:
        num_features = int(feature_count)
    except (ValueError, TypeError):
        num_features = 8
    if num_features != 8:
        prompt = prompt.replace("6-8 fonctionnalités", f"{num_features} fonctionnalités")

    result = claude.generate_json(prompt)
    if not result:
        console.print("[red]Failed to generate RICE scoring.[/red]")
        return None

    north_star = result.get("north_star_metric", "N/A")
    north_star_desc = result.get("north_star_description", "")
    features = result.get("features", [])

    # Recalculate RICE if missing and sort
    for f in features:
        if "rice_score" not in f:
            effort = max(f.get("effort", 1), 1)
            f["rice_score"] = (f.get("reach", 0) * f.get("impact", 0) * f.get("confidence", 0)) / effort
    features.sort(key=lambda f: f.get("rice_score", 0), reverse=True)

    # Display North Star
    console.print(Panel(
        f"[bold]{north_star}[/bold]\n\n{north_star_desc}",
        title="North Star Metric",
        border_style="cyan",
    ))

    # Display RICE table
    table = Table(title="RICE Scoring Matrix", show_lines=True)
    table.add_column("#", style="bold", width=3)
    table.add_column("Feature", style="cyan", min_width=20)
    table.add_column("Reach", justify="right")
    table.add_column("Impact", justify="right")
    table.add_column("Confidence", justify="right")
    table.add_column("Effort", justify="right")
    table.add_column("RICE Score", justify="right", style="bold green")

    for i, f in enumerate(features, 1):
        table.add_row(
            str(i),
            f.get("name", "?"),
            str(f.get("reach", 0)),
            str(f.get("impact", 0)),
            str(f.get("confidence", 0)),
            str(f.get("effort", 0)),
            f"{f.get('rice_score', 0):,.0f}",
        )
    console.print(table)

    # Jira push
    jira_result = make_jira_result()
    if push_to_jira and jira is not None:
        try:
            description = "# RICE Scoring Matrix — AgriConnect\n\n"
            description += f"## North Star Metric: {north_star}\n\n{north_star_desc}\n\n"
            description += "## Feature Prioritization\n\n"
            for i, f in enumerate(features, 1):
                description += f"### {i}. {f.get('name', '?')} (Score: {f.get('rice_score', 0):,.0f})\n"
                description += f"- Reach: {f.get('reach', 0)} | Impact: {f.get('impact', 0)} | Confidence: {f.get('confidence', 0)} | Effort: {f.get('effort', 0)}\n"
                description += f"- {f.get('rationale', '')}\n\n"

            res = jira.create_task(
                "RICE Scoring Matrix — AgriConnect",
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

    console.print(f"\n[green]Generated RICE scores for {len(features)} features[/green]")
    result["jira_result"] = jira_result
    return result
