# Architecture

## Overview

Claude to Jira follows a simple pipeline architecture:

```
User --> CLI (Click) --> Workflow Module --> ClaudeClient + JiraClient
```

The CLI (`src/main.py`) dispatches to workflow modules, which orchestrate AI generation and Jira integration independently.

---

## Data Flow

### Single Workflow Execution

```
1. CLI parses --demo <name> and --push-to-jira flags
2. ClaudeClient and JiraClient are instantiated
3. Workflow module's run(claude, jira, push_to_jira) is called
4. Workflow sends structured prompt to ClaudeClient.generate_json()
5. ClaudeClient calls Anthropic Messages API with system prompt + user prompt
6. Response is parsed from JSON (markdown fences stripped)
7. Workflow displays results using Rich (panels, tables)
8. If push_to_jira: workflow creates Jira issues via JiraClient
9. Workflow returns parsed dict (or None on failure)
```

### Interactive Menu Flow

```
1. CLI shows menu with all 6 demos
2. User selects a demo (or "Full Demo" for all)
   and says whether to write to Jira (default: no)
3. Each demo runs the single workflow flow above
4. "Press Enter to continue" between demos
```

---

## Core Components

### ClaudeClient (`src/claude_client.py`)

Wraps the Anthropic Messages API.

**Key methods:**
- `generate_json(prompt)` -- parsed JSON object, or `None` on failure
- `chat(messages)` and `chat_with_tools(messages, tools)` -- web chat
- `check_model()` -- free lookup that also detects a retired model

A refused answer or one cut off by the token limit counts as a failure.

**JSON cleanup pipeline:**
1. Appends "Respond ONLY with valid JSON" instruction
2. Strips markdown fences (```json ... ```)
3. Calls `json.loads()` on cleaned text
4. Returns `None` with error display on parse failure

**System prompt:** Built from `config.get_system_prompt()`, which includes the full project context from `prompts/agriconnect_context.md` plus Agile/West Africa expertise instructions.

### JiraClient (`src/jira_client.py`)

REST API v3 client with ADF support.

**Authentication:** Basic auth (email + API token).

**Key methods:**
- `create_issue()` -- generic issue creation with ADF conversion
- `create_epic()`, `create_story()`, `create_task()` -- typed helpers
- `create_issues_batch()` -- batch creation with 0.5s rate limiting
- `get_backlog()` -- JQL query for project issues; raises `JiraError` on failure
- `_text_to_adf()` -- markdown to Atlassian Document Format conversion

### ADF (Atlassian Document Format)

Jira Cloud v3 requires descriptions in ADF, not plain text. The `_text_to_adf()` static method converts markdown-like text:

- `# Heading` becomes `heading` node (level 2)
- `## Heading` becomes `heading` node (level 3)
- `- item` / `* item` becomes `bulletList` with `listItem` nodes
- Plain paragraphs become `paragraph` nodes

**Structure:**
```json
{
  "type": "doc",
  "version": 1,
  "content": [
    {
      "type": "paragraph",
      "content": [{"type": "text", "text": "..."}]
    }
  ]
}
```

### Config (`src/config.py`)

Loads `.env` via `python-dotenv` and exports typed constants. Also builds the system prompt from project context file.

---

## Workflow Module Pattern

Every workflow in `src/workflows/` follows this pattern:

```python
"""Docstring describing the workflow."""
from typing import Any, Optional
from rich.console import Console
from ..claude_client import ClaudeClient
from ..jira_client import JiraClient

console = Console()

PROMPT = """Structured prompt asking for JSON output..."""

def run(
    claude: ClaudeClient,
    jira: JiraClient,
    push_to_jira: bool = False,
) -> Optional[dict[str, Any]]:
    """Generate content and optionally push to Jira."""
    result = claude.generate_json(PROMPT)
    if not result:
        return None

    # Display with Rich
    # ...

    # Push to Jira (if enabled)
    if push_to_jira:
        jira.create_task("Summary", "description")

    return result
```

---

## Error Handling

- All API calls are wrapped in try/except
- Jira failures are non-fatal: AI output is still displayed
- Epic creation failure in user_stories: stories created standalone
- JSON parse failures: raw output displayed for debugging
- Missing config: CLI exits with clear error message before any API calls

---

## Labels Convention

All Jira issues created by this tool include:
```python
labels=["ai-generated", "agriconnect"]
```

This makes it easy to filter and clean up generated issues.

---

## Web dashboard (`src/web/`)

- `app.py` -- Flask routes, limits, and the loop in which Claude calls Jira tools
- `auth.py` -- Google login and guest PIN; refuses unsafe settings at startup
- `jira_tools.py` -- the tools Claude may call; guests get the two read-only ones
- `db.py` -- chats, profiles and daily usage in MongoDB, or in memory without it

In the tool loop, Claude's thinking blocks go back unchanged and earlier messages never change. The API can reject the request otherwise. Only text is stored between chats.
