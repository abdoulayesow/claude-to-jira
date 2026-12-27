from typing import Any


def make_jira_result() -> dict[str, Any]:
    """Create a standard Jira result tracking dict."""
    return {"jira_success": False, "jira_keys": [], "jira_errors": []}
