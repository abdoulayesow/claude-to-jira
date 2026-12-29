"""
Workflow: AI-powered backlog review — reads Jira, analyzes with Claude.
"""
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from ..claude_client import ClaudeClient
from ..jira_client import EmptyBacklogError, JiraClient
from . import ask, for_display, make_jira_result, to_number

console = Console()

LIKE = {
    "health_label": "", "summary": "", "strengths": [""],
    "improvements": [{"issue": "", "recommendation": "", "priority": ""}],
    "missing_stories": [{"summary": "", "rationale": ""}],
    "sprint_recommendation": {"sprint_goal": "", "suggested_issues": [""], "capacity_warning": ""},
}

PROMPT_TEMPLATE = """Analyse ce backlog Jira pour AgriConnect Guinea et fournis des recommandations.

Backlog ({issue_count} issues):
{backlog_text}

Retourne ce JSON exact:
{{
  "health_score": 7,
  "health_label": "Bon",
  "summary": "...",
  "strengths": ["...", "..."],
  "improvements": [
    {{"issue": "...", "recommendation": "...", "priority": "Haute"}}
  ],
  "missing_stories": [
    {{"summary": "...", "rationale": "..."}}
  ],
  "sprint_recommendation": {{
    "sprint_goal": "...",
    "suggested_issues": ["AC-1", "AC-2"],
    "capacity_warning": "..."
  }}
}}

Règles:
- health_score de 1 à 10
- health_label: Excellent (9-10), Bon (7-8), Moyen (4-6), Faible (1-3)
- 2-4 strengths
- 3-5 improvements avec priorité Haute/Moyenne/Basse
- 2-4 missing stories pertinentes pour AgriConnect
- Sprint recommendation réaliste (1-2 semaines, 3-5 devs)"""


def _format_backlog(issues: list[dict]) -> str:
    """Format Jira issues as readable text for Claude prompt.

    Args:
        issues: List of Jira issue dicts, each containing a "fields" sub-dict
            with summary, issuetype, status, priority, and labels.

    Returns:
        A newline-separated string with one line per issue, formatted as
        ``[KEY] (Type) Summary | Status: ... | Priority: ... | Labels: ...``.
    """
    lines = []
    for issue in issues:
        fields = issue.get("fields", {})
        key = issue.get("key", "?")
        summary = fields.get("summary", "No summary")
        issue_type = (fields.get("issuetype") or {}).get("name", "?")
        status = (fields.get("status") or {}).get("name", "?")
        priority = (fields.get("priority") or {}).get("name", "?")
        labels = ", ".join(fields.get("labels", [])) or "none"
        lines.append(f"[{key}] ({issue_type}) {summary} | Status: {status} | Priority: {priority} | Labels: {labels}")
    return "\n".join(lines)


def run(
    claude: ClaudeClient,
    jira: JiraClient,
    push_to_jira: bool = False,
    **kwargs: Any,
) -> dict[str, Any] | None:
    """Analyze Jira backlog with Claude AI."""
    console.print("[bold]Fetching backlog from Jira...[/bold]")

    # A JiraError goes to the caller: a failure must not look like an empty backlog.
    issues = jira.get_backlog(max_results=50)
    if not issues:
        raise EmptyBacklogError("Le backlog Jira est vide : il n'y a rien à analyser.")

    console.print(f"  Found {len(issues)} issues")

    backlog_text = _format_backlog(issues)
    prompt = PROMPT_TEMPLATE.format(backlog_text=backlog_text, issue_count=len(issues))

    console.print("[bold]Analyzing backlog with Claude AI...[/bold]")
    result = ask(claude, prompt, LIKE, lambda answer: to_number(answer.get("health_score")) is not None)
    if not result:
        console.print("[red]Failed to analyze backlog.[/red]")
        return None

    result["health_score"] = to_number(result.get("health_score"))
    shown = for_display(result)
    health_score = shown["health_score"]
    health_label = shown.get("health_label", "?")
    summary = shown.get("summary", "")

    # Health score color
    if health_score >= 7:
        color = "green"
    elif health_score >= 4:
        color = "yellow"
    else:
        color = "red"

    # Display health score
    console.print(Panel(
        f"[bold {color}]{health_score}/10 — {health_label}[/bold {color}]\n\n{summary}",
        title="Backlog Health",
        border_style=color,
    ))

    # Strengths
    strengths = shown.get("strengths", [])
    if strengths:
        strengths_text = "\n".join(f"  - {s}" for s in strengths)
        console.print(Panel(
            strengths_text,
            title=f"Strengths ({len(strengths)})",
            border_style="green",
        ))

    # Improvements table
    improvements = shown.get("improvements", [])
    if improvements:
        imp_table = Table(title="Recommended Improvements")
        imp_table.add_column("Issue", style="cyan", min_width=25)
        imp_table.add_column("Recommendation", min_width=30)
        imp_table.add_column("Priority", style="yellow")
        for imp in improvements:
            imp_table.add_row(
                imp.get("issue", ""),
                imp.get("recommendation", ""),
                imp.get("priority", ""),
            )
        console.print(imp_table)

    # Missing stories table
    missing = shown.get("missing_stories", [])
    if missing:
        miss_table = Table(title="Suggested Missing Stories")
        miss_table.add_column("Suggested Story", style="bold", min_width=30)
        miss_table.add_column("Rationale", min_width=30)
        for m in missing:
            miss_table.add_row(
                m.get("summary", ""),
                m.get("rationale", ""),
            )
        console.print(miss_table)

    # Sprint recommendation
    sprint_rec = shown.get("sprint_recommendation", {})
    if sprint_rec:
        suggested = ", ".join(sprint_rec.get("suggested_issues", []))
        console.print(Panel(
            f"[bold]Sprint Goal:[/bold] {sprint_rec.get('sprint_goal', '')}\n\n"
            f"[bold]Suggested Issues:[/bold] {suggested}\n\n"
            f"[dim]{sprint_rec.get('capacity_warning', '')}[/dim]",
            title="Sprint Recommendation",
            border_style="cyan",
        ))

    # Backlog review is read-only — no Jira writes
    jira_result = make_jira_result()
    jira_result["jira_success"] = True
    if push_to_jira:
        console.print("[dim]Backlog review is read-only — no Jira changes made.[/dim]")

    console.print(f"\n[green]Backlog analysis complete ({len(issues)} issues reviewed)[/green]")
    result["jira_result"] = jira_result
    return result
