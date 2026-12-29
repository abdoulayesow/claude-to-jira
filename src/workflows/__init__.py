"""Helpers shared by the workflows."""
import re
from collections.abc import Callable
from typing import Any

from rich.console import Console
from rich.markup import escape

from ..claude_client import ClaudeClient
from ..jira_client import JiraClient

console = Console()


def make_jira_result() -> dict[str, Any]:
    """Create a standard Jira result tracking dict."""
    return {"jira_success": False, "jira_keys": [], "jira_errors": []}


def record_issue(jira_result: dict[str, Any], title: str, created: dict[str, Any]) -> None:
    """Add one created issue, or its error, to the result."""
    if created.get("key"):
        jira_result["jira_keys"].append(created["key"])
    else:
        jira_result["jira_errors"].append(f"{title}: {created.get('error') or 'no issue key in the answer'}")
    jira_result["jira_success"] = bool(jira_result["jira_keys"]) and not jira_result["jira_errors"]


def push_task(jira: JiraClient, title: str, description: str) -> dict[str, Any]:
    """Write one document to Jira as a task."""
    jira_result = make_jira_result()
    record_issue(jira_result, title, jira.create_task(title, description))
    return jira_result


def fill(prompt: str, **values: Any) -> str:
    """Replace [[name]] in a prompt. Other text can change without breaking the parameters.

    Raises:
        ValueError: if the prompt has no place for a value, so that it is never ignored.
    """
    for name, value in values.items():
        if f"[[{name}]]" not in prompt:
            raise ValueError(f"The prompt needs [[{name}]].")
        prompt = prompt.replace(f"[[{name}]]", str(value))
    return prompt


def tidy(value: Any, like: Any) -> Any:
    """Give an answer from Claude the expected shape. Missing text stays missing; lists become empty.

    The first field of a list item is its name. Items without a name are dropped.
    """
    if isinstance(like, dict):
        source = value if isinstance(value, dict) else {}
        clean = {key: item for key, item in source.items() if item is not None and str(item).strip()}
        for key, example in like.items():
            if key in clean or isinstance(example, (dict, list)):
                clean[key] = tidy(clean.get(key), example)
        return clean
    if isinstance(like, list):
        items = value if isinstance(value, list) else [] if value is None else [value]
        if isinstance(like[0], dict):
            name = next(iter(like[0]))
            tidied = [tidy(item, like[0]) for item in items if isinstance(item, dict)]
            return [item for item in tidied if item.get(name)]
        return [tidy(item, like[0]) for item in items if item is not None and str(item).strip()]
    if isinstance(value, list):
        return ", ".join(str(item) for item in value)
    return str(value)


def ask(
    claude: ClaudeClient, prompt: str, like: dict[str, Any], is_complete: Callable[[dict[str, Any]], Any],
) -> dict[str, Any] | None:
    """Ask Claude and return a usable answer, or None. An answer without content is a failure."""
    answer = claude.generate_json(prompt)
    if not answer:
        return None
    answer = tidy(answer, like)
    if not is_complete(answer):
        console.print("[red]Claude's answer has no usable content.[/red]")
        return None
    return answer


def to_number(value: Any, default: float | None = None) -> float | None:
    """Read a number from Claude's answer, such as 5, "5 000", "0,8" or "80%". Else the default."""
    text = re.sub(r"\s", "", str(value))
    percent = text.endswith("%")
    text = text.rstrip("%")
    if re.fullmatch(r"[1-9]\d{0,2}(,\d{3})+", text):
        text = text.replace(",", "")
    if not re.fullmatch(r"-?\d{1,15}([.,]\d{1,15})?", text):
        return default
    number = float(text.replace(",", ".")) / (100 if percent else 1)
    return int(number) if number.is_integer() else number


def for_display(value: Any) -> Any:
    """Copy an answer so that text such as [/docs] is not read as terminal formatting."""
    if isinstance(value, dict):
        return {key: for_display(item) for key, item in value.items()}
    if isinstance(value, list):
        return [for_display(item) for item in value]
    return escape(value) if isinstance(value, str) else value
