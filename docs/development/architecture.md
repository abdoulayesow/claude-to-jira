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
4. Returns `None` and shows the error on parse failure

**System prompt:** Built from `config.get_system_prompt()`, which includes the full project context from `prompts/agriconnect_context.md` plus general agile rules.

### JiraClient (`src/jira_client.py`)

REST API v3 client with ADF support.

**Authentication:** Basic auth (email + API token).

**Key methods:**
- `create_issue()` -- generic issue creation with ADF conversion
- `create_epic()`, `create_story()`, `create_task()` -- typed helpers
- `create_issues_batch()` -- batch creation with 0.5s rate limiting; one result per issue, and it stops if Jira stops answering
- `get_backlog()` -- JQL query for project issues; raises `JiraError` on failure
- `_text_to_adf()` -- markdown to Atlassian Document Format conversion

### ADF (Atlassian Document Format)

Jira Cloud v3 requires descriptions in ADF, not plain text. The `_text_to_adf()` method converts markdown-like text:

- `# Heading` becomes `heading` node (level 2)
- `## Heading` becomes `heading` node (level 3), and `### Heading` level 4
- `**text**` becomes bold text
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
def run(claude, jira, push_to_jira=False, **kwargs):
    result = ask(claude, fill(PROMPT, count=3), LIKE, lambda answer: answer["items"])
    if not result:
        return None
    # Display for_display(result) with Rich
    result["jira_result"] = push_task(jira, "Title", "Text") if push_to_jira else make_jira_result()
    return result
```

The helpers are in `src/workflows/__init__.py`. A full example is in [Contributing](contributing.md).

---

## Error Handling

- `JiraClient` raises `JiraError` when Jira does not answer
- When issues are created, each one is reported in `jira_keys` or `jira_errors`. The command line exits with 1, and the dashboard shows an error, if anything was not created
- If the epic is not created, its stories are not sent
- If the connection is lost while an issue is sent, the issue may exist: the message says to check Jira
- An answer that is not valid JSON, or has no usable content, stops the workflow. The answer itself is not shown
- Missing settings stop the command before any request

---

## Labels Convention

All Jira issues created by this tool include:
```python
labels=["ai-generated", "agriconnect"]   # the second one comes from PROJECT_NAME
```

This makes it easy to filter and clean up generated issues.

---

## Web dashboard (`src/web/`)

- `app.py` -- Flask routes, limits, and the loop in which Claude calls Jira tools
- `auth.py` -- Google login and guest PIN; refuses unsafe settings at startup
- `jira_tools.py` -- the tools Claude may call; guests get the two read-only ones
- `static/vendor/` -- fixed copies of marked and DOMPurify, so no script comes from another site
- `db.py` -- chats, profiles and daily usage in MongoDB, or in memory without it

### Jira writes in the chat

Text in a Jira issue can contain instructions, and Claude reads it. So Claude can read Jira directly, but can only *propose* a write:

1. The server signs the exact content of the write, for this user, for one hour.
2. The page shows it with two buttons, Confirmer and Ignorer.
3. A click sends the signed proposal to `/api/jira/confirm`, which carries it out once. A second click shows the first result.
4. The server adds the key of the new issue to the chat, so that Claude can use it, for example as the epic of a story. The title is not repeated.

Invisible characters and line breaks in titles are removed before the user sees the text. Used proposals are remembered in MongoDB, or per server process without it. The signature is never sent to Claude.

In the tool loop, Claude's thinking blocks go back unchanged and earlier messages never change. The API can reject the request otherwise. Only text is stored between chats.
