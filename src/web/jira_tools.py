"""
Jira tool schemas and execution dispatcher for Claude tool use.

Provides tool definitions (Anthropic format) and a dispatcher that routes
tool calls to the existing JiraClient methods.
"""
import logging
import re
import unicodedata
from typing import Any

from ..jira_client import JiraClient

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Tool schemas (Anthropic tools format)
# ---------------------------------------------------------------------------

_READ_TOOLS: list[dict[str, Any]] = [
    {
        "name": "get_backlog",
        "description": (
            "Retrieve the project backlog from Jira. Returns a list of issues "
            "with their key, summary, status, and type. Use this when the user "
            "asks to see the backlog, list issues, or check what work exists."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "max_results": {
                    "type": "integer",
                    "description": "Maximum number of issues to return (default 20, max 50).",
                    "default": 20,
                },
            },
            "required": [],
        },
    },
    {
        "name": "get_issue",
        "description": (
            "Get details of a single Jira issue by its key (e.g. AC-42). "
            "Returns the issue key, summary, status and type."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "issue_key": {
                    "type": "string",
                    "description": "The Jira issue key, e.g. 'AC-42'.",
                },
            },
            "required": ["issue_key"],
        },
    },
]

WRITE_TOOLS: list[dict[str, Any]] = [
    {
        "name": "create_epic",
        "description": (
            "Create a new Epic in Jira. Use when the user asks to create an epic, "
            "a large feature, or a theme of work."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "summary": {
                    "type": "string",
                    "description": "Short title for the epic.",
                },
                "description": {
                    "type": "string",
                    "description": "Detailed description of the epic.",
                },
            },
            "required": ["summary", "description"],
        },
    },
    {
        "name": "create_story",
        "description": (
            "Create a new User Story in Jira. Falls back to Task if Story type "
            "is unavailable. Optionally link it to a parent Epic."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "summary": {
                    "type": "string",
                    "description": "Short title for the story.",
                },
                "description": {
                    "type": "string",
                    "description": "Detailed description or user story text.",
                },
                "parent_key": {
                    "type": "string",
                    "description": "Parent epic key (e.g. 'AC-1'). Optional.",
                },
                "priority": {
                    "type": "string",
                    "description": "Priority: Highest, High, Medium, Low, Lowest.",
                    "default": "Medium",
                },
            },
            "required": ["summary", "description"],
        },
    },
    {
        "name": "create_task",
        "description": (
            "Create a new Task in Jira. Use for technical tasks, chores, "
            "or when the user explicitly asks for a Task."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "summary": {
                    "type": "string",
                    "description": "Short title for the task.",
                },
                "description": {
                    "type": "string",
                    "description": "Detailed description of the task.",
                },
                "parent_key": {
                    "type": "string",
                    "description": "Parent epic key (e.g. 'AC-1'). Optional.",
                },
                "priority": {
                    "type": "string",
                    "description": "Priority: Highest, High, Medium, Low, Lowest.",
                    "default": "Medium",
                },
            },
            "required": ["summary", "description"],
        },
    },
    {
        "name": "add_comment",
        "description": (
            "Add a comment to an existing Jira issue. Use when the user asks "
            "to comment on or annotate an issue."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "issue_key": {
                    "type": "string",
                    "description": "The Jira issue key, e.g. 'AC-42'.",
                },
                "comment": {
                    "type": "string",
                    "description": "The comment text to add.",
                },
            },
            "required": ["issue_key", "comment"],
        },
    },
]


def get_tools(include_write: bool = True) -> list[dict[str, Any]]:
    """Return tool definitions in Anthropic format.

    Args:
        include_write: If False, only read tools are returned (for guests).
    """
    tools = list(_READ_TOOLS)
    if include_write:
        tools.extend(WRITE_TOOLS)
    return tools


WRITE_TOOL_NAMES = {tool["name"] for tool in WRITE_TOOLS}


MAX_TITLE = 255  # Jira's own limit
MAX_TEXT = 10_000


# Variation selectors, Hangul fillers and blank Braille: shown as nothing, but not control characters
_BLANK = re.compile("[\ufe00-\ufe0f\U000e0100-\U000e01ef\u115f\u1160\u3164\uffa0\u2800\u034f]")


def _visible(text: str) -> str:
    """Remove control and invisible characters, which could hide what the user confirms."""
    text = "".join(
        c for c in text.replace("\t", " ")
        if c == "\n" or (unicodedata.category(c) not in {"Cc", "Cf", "Co", "Zl", "Zp"} and not _BLANK.match(c))
    )
    return re.sub(r"\s*\n\s*\n\s*", "\n\n", text).strip()


def clean_write_input(tool_name: str, tool_input: Any) -> dict[str, str]:
    """Return exactly what a write tool will send to Jira, for the user to confirm.

    Raises:
        ValueError: if a required field is missing, too long, or not text.
    """
    schema = next(tool["input_schema"] for tool in WRITE_TOOLS if tool["name"] == tool_name)
    if not isinstance(tool_input, dict):
        raise ValueError("The input must be an object.")
    clean = {}
    for key in schema["properties"]:
        value = tool_input.get(key)
        if value is None:
            continue
        if not isinstance(value, str):
            raise ValueError("Every field must be text.")
        is_text = key in ("description", "comment")
        if len(value) > (MAX_TEXT if is_text else MAX_TITLE):
            raise ValueError(f"The field {key} is too long.")
        value = _visible(value) if is_text else " ".join(_visible(value).split())
        if value:
            clean[key] = value
    missing = [key for key in schema["required"] if key not in clean]
    if missing:
        raise ValueError(f"Missing required field(s): {', '.join(missing)}")
    if tool_name != "add_comment":  # an epic is written with a priority too
        clean["priority"] = JiraClient.normalize_priority(clean.get("priority", ""))
    return clean


# ---------------------------------------------------------------------------
# Tool execution dispatcher
# ---------------------------------------------------------------------------

def _simplify_issue(issue: dict[str, Any]) -> dict[str, Any]:
    """Extract key fields from a raw Jira issue to avoid token bloat."""
    fields = issue.get("fields", {})
    return {
        "key": issue.get("key", ""),
        "summary": fields.get("summary", ""),
        "status": (fields.get("status") or {}).get("name", ""),
        "type": (fields.get("issuetype") or {}).get("name", ""),
    }


def _require(tool_input: dict[str, Any], *fields: str) -> str | None:
    """Check that required fields are present in tool_input.

    Returns an error message string if any field is missing, or None if all present.
    """
    missing = [f for f in fields if f not in tool_input]
    if missing:
        return f"Missing required field(s): {', '.join(missing)}"
    return None


def execute_tool(tool_name: str, tool_input: dict[str, Any], jira: JiraClient) -> dict[str, Any]:
    """Dispatch a tool call to the appropriate JiraClient method.

    Args:
        tool_name: The name of the tool to execute.
        tool_input: The input parameters for the tool.
        jira: An initialized JiraClient instance.

    Returns:
        A result dict. On success contains relevant data; on error contains {"error": ...}.
    """
    try:
        if tool_name == "get_backlog":
            max_results = min(tool_input.get("max_results", 20), 50)
            issues = jira.get_backlog(max_results=max_results)
            return {
                "issues": [_simplify_issue(i) for i in issues],
                "count": len(issues),
            }

        elif tool_name == "get_issue":
            err = _require(tool_input, "issue_key")
            if err:
                return {"error": err}
            issue = jira.get_issue(tool_input["issue_key"])
            if issue is None:
                return {"error": f"Issue {tool_input['issue_key']} not found."}
            return _simplify_issue(issue)

        elif tool_name == "create_epic":
            err = _require(tool_input, "summary", "description")
            if err:
                return {"error": err}
            result = jira.create_epic(
                tool_input["summary"],
                tool_input["description"],
            )
            if result and "error" in result:
                return {"error": result["error"]}
            return {"key": result.get("key", ""), "summary": tool_input["summary"], "type": "Epic"}

        elif tool_name == "create_story":
            err = _require(tool_input, "summary", "description")
            if err:
                return {"error": err}
            actual_type = "Story"
            result = jira.create_story(
                tool_input["summary"],
                tool_input["description"],
                parent_key=tool_input.get("parent_key"),
                priority=tool_input.get("priority", "Medium"),
            )
            # Story-to-Task fallback
            if result and "error" in result and result.get("status_code") == 400:
                logger.info("Story type failed, retrying as Task...")
                result = jira.create_task(
                    tool_input["summary"],
                    tool_input["description"],
                    parent_key=tool_input.get("parent_key"),
                    priority=tool_input.get("priority", "Medium"),
                )
                actual_type = "Task"
            if result and "error" in result:
                return {"error": result["error"]}
            return {"key": result.get("key", ""), "summary": tool_input["summary"], "type": actual_type}

        elif tool_name == "create_task":
            err = _require(tool_input, "summary", "description")
            if err:
                return {"error": err}
            result = jira.create_task(
                tool_input["summary"],
                tool_input["description"],
                parent_key=tool_input.get("parent_key"),
                priority=tool_input.get("priority", "Medium"),
            )
            if result and "error" in result:
                return {"error": result["error"]}
            return {"key": result.get("key", ""), "summary": tool_input["summary"], "type": "Task"}

        elif tool_name == "add_comment":
            err = _require(tool_input, "issue_key", "comment")
            if err:
                return {"error": err}
            success = jira.add_comment(
                tool_input["issue_key"],
                tool_input["comment"],
            )
            if success:
                return {"issue_key": tool_input["issue_key"], "comment_added": True}
            return {"error": f"Failed to add comment to {tool_input['issue_key']}."}

        else:
            return {"error": f"Unknown tool: {tool_name}"}

    except Exception as e:
        logger.exception("Tool execution failed: %s", tool_name)
        return {"error": str(e)}
