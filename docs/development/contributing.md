# Contributing Guide

## Adding a New Workflow

Follow these steps to add a new demo workflow module.

### 1. Create the module

Create `src/workflows/your_workflow.py` using the reference pattern from `personas.py`:

```python
"""Workflow: Short description of what this generates."""
from typing import Any

from rich.console import Console

from ..claude_client import ClaudeClient
from ..jira_client import JiraClient
from . import ask, for_display, make_jira_result, push_task

console = Console()

# The shape of the answer, for text and lists. Missing lists become empty.
# In a list of objects, put the name first: items without it are dropped.
LIKE = {"title": "", "points": [""]}

PROMPT = """Your structured prompt here.

Retourne ce JSON exact:
{
  "title": "...",
  "points": ["..."]
}
"""


def run(
    claude: ClaudeClient,
    jira: JiraClient,
    push_to_jira: bool = False,
    **kwargs: Any,
) -> dict[str, Any] | None:
    """Generate content and optionally write it to Jira."""
    result = ask(claude, PROMPT, LIKE, lambda answer: answer["points"])
    if not result:
        console.print("[red]Failed to generate content.[/red]")
        return None

    console.print(for_display(result).get("title", ""))

    jira_result = make_jira_result()
    if push_to_jira and jira is not None:
        jira_result = push_task(jira, "Your title", "Your text, in simple markdown")
    result["jira_result"] = jira_result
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

It then appears in the menu and works from the command line. For a button in the dashboard, also add it to `src/web/templates/index.html`, and to `WORKFLOW_TITLES`, `WORKFLOW_ORDER` and the renderers in `src/web/static/app.js`.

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
def run(claude: ClaudeClient, jira: JiraClient, push_to_jira: bool = False) -> dict[str, Any] | None:
```

### Docstrings
Use Google-style docstrings:
```python
def create_issue(self, summary: str, description: str) -> dict:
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
`JiraClient` adds `ai-generated` and the project name to each issue it creates.

### ADF Descriptions
All Jira issue descriptions must use ADF (Atlassian Document Format). Pass markdown-like text to `JiraClient._text_to_adf()` -- it handles the conversion.

### Rate Limiting
When creating multiple issues, use `create_issues_batch()` or add `time.sleep(0.5)` between calls.

### Error Handling
- Record each created issue and each error with `push_task()` or `record_issue()`
- Always show AI output even if Jira push fails
- Log errors with Rich formatting: `console.print(f"[red]Error: {e}[/red]")`

### No Emoji in Console Output
Due to Windows cp1252 encoding limitations, do not use emoji characters in `console.print()` calls or Jira task summaries.

---

## Prompt Engineering Tips

### JSON Output
- End prompts with "Retourne ce JSON exact:" followed by the expected structure
- `ClaudeClient.generate_json()` auto-appends "JSON only" instruction
- Write `[[name]]` where a parameter goes, and fill it with `fill(PROMPT, name=value)`
- Use `{{` / `}}` in f-string prompts to produce literal `{` / `}` in the output

### Context
- All prompts are enriched with the project context from `prompts/agriconnect_context.md`
- Reference real personas (Mamadou, Fatoumata) for consistency
- Include West African constraints: offline-first, low bandwidth, mobile money

---

## Tests

```bash
pip install ruff
pytest -m "not integration"   # offline, no keys needed
pytest -m integration         # asks Anthropic whether the models still exist; needs a key, costs nothing
ruff check .
```

The offline tests run the real workflow code and fake only the network. `tests/test_workflows.py` checks that nothing is written to Jira without a request and that failures are reported: add your workflow to `ANSWERS` there. `tests/test_models.py` fails if a file names a model that is not on its list of active models.
