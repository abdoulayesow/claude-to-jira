# Contributing Guide

## Adding a New Workflow

Follow these steps to add a new demo workflow module.

### 1. Create the module

Create `src/workflows/your_workflow.py` using the reference pattern from `personas.py`:

```python
"""Workflow: Short description of what this generates."""
from typing import Any, Optional

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from ..claude_client import ClaudeClient
from ..jira_client import JiraClient

console = Console()

PROMPT = """Your structured prompt here.

Retourne ce JSON exact:
{
  "key": "value"
}
"""


def run(
    claude: ClaudeClient,
    jira: JiraClient,
    push_to_jira: bool = False,
) -> Optional[dict[str, Any]]:
    """Generate content and optionally push to Jira."""
    console.print("[bold]Generating content with Claude AI...[/bold]")

    result = claude.generate_json(PROMPT)
    if not result:
        console.print("[red]Failed to generate content.[/red]")
        return None

    # Display with Rich panels/tables
    # ...

    # Push to Jira if requested
    if push_to_jira:
        try:
            jira.create_task(
                "Your Summary",
                "Your description (markdown format)",
            )
        except Exception as e:
            console.print(f"[red]Jira push failed: {e}[/red]")

    return result
```

### 2. Register in CLI

Add your workflow to the `DEMOS` dict in `src/main.py`, and to `WORKFLOW_META` in `src/web/app.py`:

```python
DEMOS = {
    # ... existing demos ...
    "your-demo": ("Your Demo Name", "src.workflows.your_workflow"),
}
```

### 3. Test it

```bash
python -m src.main --demo your-demo
python -m src.main --demo your-demo --push-to-jira
```

### 4. Document it

Add a section in `docs/guides/workflows.md` describing your workflow.

---

## Code Style

### Type Hints
All public functions must have type hints:
```python
def run(claude: ClaudeClient, jira: JiraClient, push_to_jira: bool = False) -> Optional[dict[str, Any]]:
```

### Docstrings
Use Google-style docstrings:
```python
def create_issue(self, summary: str, description: str) -> Optional[dict]:
    """Create a Jira issue with ADF description."""
```

### Comments
The codebase is bilingual (English/French). French comments are welcome where they add clarity, especially in prompts and business logic.

### Imports
- Standard library first
- Third-party packages second
- Local imports third (relative: `from ..claude_client import ClaudeClient`)

---

## Conventions

### Jira Labels
Always include these labels on created issues:
```python
labels=["ai-generated", "agriconnect"]
```

### ADF Descriptions
All Jira issue descriptions must use ADF (Atlassian Document Format). Pass markdown-like text to `JiraClient._text_to_adf()` -- it handles the conversion.

### Rate Limiting
When creating multiple issues, use `create_issues_batch()` or add `time.sleep(0.5)` between calls.

### Error Handling
- Wrap API calls in try/except
- Always show AI output even if Jira push fails
- Log errors with Rich formatting: `console.print(f"[red]Error: {e}[/red]")`

### No Emoji in Console Output
Due to Windows cp1252 encoding limitations, do not use emoji characters in `console.print()` calls or Jira task summaries.

---

## Prompt Engineering Tips

### JSON Output
- End prompts with "Retourne ce JSON exact:" followed by the expected structure
- `ClaudeClient.generate_json()` auto-appends "JSON only" instruction
- Use `{{` / `}}` in f-string prompts to produce literal `{` / `}` in the output

### Context
- All prompts are enriched with the project context from `prompts/agriconnect_context.md`
- Reference real personas (Mamadou, Fatoumata) for consistency
- Include West African constraints: offline-first, low bandwidth, mobile money

---

## Tests

```bash
pytest -m "not integration"   # offline, no keys needed
pytest -m integration         # asks Anthropic whether the models still exist; needs a key, costs nothing
ruff check .
```

Claude and Jira are always replaced by fakes in the offline tests. `tests/test_models.py` fails if a file names a model that is not on its list of active models.
