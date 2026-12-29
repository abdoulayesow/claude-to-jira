"""
Jira Cloud REST API v3 client: create, read, update issues with ADF support.
"""
import re
import time
from typing import Any
from urllib.parse import urlencode

import requests
from rich.console import Console
from rich.markup import escape

from . import config

console = Console()

# French → Jira English priority mapping
PRIORITY_MAP: dict[str, str] = {
    "critique": "Highest",
    "haute": "High",
    "moyenne": "Medium",
    "basse": "Low",
    "highest": "Highest",
    "high": "High",
    "medium": "Medium",
    "low": "Low",
    "lowest": "Lowest",
}


# The search endpoint returns only issue IDs unless fields are requested.
BACKLOG_FIELDS = "summary,status,issuetype,priority,labels"


class JiraError(Exception):
    """Jira refused a request or did not answer."""


class EmptyBacklogError(JiraError):
    """Jira answered, and the project has no issues."""


class JiraClient:
    """Jira Cloud REST API v3 client."""

    def __init__(self):
        self.base_url = config.JIRA_BASE_URL.rstrip("/")
        self.auth = (config.JIRA_EMAIL, config.JIRA_API_TOKEN)
        self.project_key = config.JIRA_PROJECT_KEY
        self.headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def _request(self, method: str, endpoint: str, data: dict | None = None) -> requests.Response:
        """Make an authenticated request to the Jira API.

        Raises:
            JiraError: if Jira does not answer.
        """
        url = f"{self.base_url}/rest/api/3/{endpoint}"
        try:
            resp = requests.request(
                method, url,
                auth=self.auth,
                headers=self.headers,
                json=data,
                timeout=30,
            )
        except requests.RequestException as e:
            raise JiraError(f"Jira did not answer: {type(e).__name__}") from e
        if not resp.ok:
            console.print(f"[red]Jira API [{resp.status_code}]: {escape(resp.text[:300])}[/red]")
        return resp

    def _agile_request(self, method: str, endpoint: str) -> requests.Response:
        """Make request to Jira Software (Agile) API."""
        url = f"{self.base_url}/rest/agile/1.0/{endpoint}"
        try:
            return requests.request(
                method, url,
                auth=self.auth,
                headers=self.headers,
                timeout=30,
            )
        except requests.RequestException as e:
            raise JiraError(f"Jira did not answer: {type(e).__name__}") from e

    @staticmethod
    def normalize_priority(priority: str) -> str:
        """Map French or English priority names to Jira's English names.

        Falls back to "Medium" for unrecognized values.
        """
        return PRIORITY_MAP.get(str(priority or "").lower().strip(), "Medium")

    def _check_key(self, key: str) -> str:
        """Accept only issue keys of the configured project, such as AC-42."""
        if not re.fullmatch(rf"{re.escape(self.project_key)}-[0-9]+", str(key)):
            raise ValueError(f"Not an issue of project {self.project_key}: {key!r}")
        return key

    @staticmethod
    def labels() -> list[str]:
        """Label the issues with the project name, without spaces, as Jira requires."""
        return ["ai-generated", "-".join(config.PROJECT_NAME.lower().split())]

    # -- Connection --
    def get_user_name(self) -> str | None:
        """Return the name of the connected Jira user, or None if refused."""
        resp = self._request("GET", "myself")
        return resp.json().get("displayName", "?") if resp.ok else None

    def test_connection(self) -> bool:
        """Test Jira connectivity and print user info."""
        try:
            resp = self._request("GET", "myself")
        except JiraError as e:
            console.print(f"[red]{e}[/red]")
            return False
        if resp.ok:
            user = resp.json()
            console.print(f"[green]Connected as: {escape(user.get('displayName', '?'))}[/green]")
            console.print(f"   Email: {user.get('emailAddress', 'N/A')}")
            return True
        console.print("[red]Failed to connect to Jira. Check credentials.[/red]")
        return False

    # -- Projects --
    def get_projects(self) -> list[dict]:
        """List all accessible projects."""
        resp = self._request("GET", "project/search")
        return resp.json().get("values", []) if resp.ok else []

    def get_issue_types(self) -> list[dict]:
        """List available issue types."""
        resp = self._request("GET", "issuetype")
        return resp.json() if resp.ok else []

    # -- Create Issues --
    def create_issue(
        self,
        summary: str,
        description: str,
        issue_type: str = "Story",
        priority: str = "Medium",
        labels: list[str] | None = None,
        parent_key: str | None = None,
        story_points: int | None = None,
    ) -> dict:
        """Create a Jira issue with ADF description.

        Returns:
            Dict with 'key' on success, or {'error': ..., 'status_code': ...} on failure.
            The status code is None if Jira did not answer.
        """
        fields: dict[str, Any] = {
            "project": {"key": self.project_key},
            "summary": summary,
            "description": self._text_to_adf(description),
            "issuetype": {"name": issue_type},
        }
        if labels:
            fields["labels"] = labels
        if priority:
            fields["priority"] = {"name": self.normalize_priority(priority)}
        if parent_key:
            fields["parent"] = {"key": self._check_key(parent_key)}
        if story_points is not None and config.JIRA_STORY_POINTS_FIELD:
            fields[config.JIRA_STORY_POINTS_FIELD] = story_points

        try:
            resp = self._request("POST", "issue", {"fields": fields})
        except JiraError as e:
            return {"error": f"{e}. The issue may exist: check Jira before trying again.", "status_code": None}
        if resp.ok:
            result = resp.json()
            console.print(f"  [green]Created: {result['key']}[/green] -- {escape(str(summary))}")
            return result
        return {
            "error": resp.text[:300],
            "status_code": resp.status_code,
        }

    def create_epic(self, summary: str, description: str) -> dict | None:
        """Create an Epic."""
        return self.create_issue(
            summary, description,
            issue_type="Epic",
            labels=self.labels(),
        )

    def create_story(
        self, summary: str, description: str,
        parent_key: str | None = None,
        priority: str = "Medium",
        story_points: int | None = None,
    ) -> dict | None:
        """Create a Story, optionally under an Epic."""
        return self.create_issue(
            summary, description,
            issue_type="Story",
            priority=priority,
            labels=self.labels(),
            parent_key=parent_key,
            story_points=story_points,
        )

    def create_task(
        self, summary: str, description: str,
        parent_key: str | None = None,
        priority: str = "Medium",
        story_points: int | None = None,
    ) -> dict | None:
        """Create a Task (fallback if Story type unavailable)."""
        return self.create_issue(
            summary, description,
            issue_type="Task",
            priority=priority,
            labels=self.labels(),
            parent_key=parent_key,
            story_points=story_points,
        )

    def create_issues_batch(
        self, issues: list[dict], parent_key: str | None = None
    ) -> list[dict]:
        """Create multiple issues with rate limiting and Story→Task fallback.

        Stops when Jira does not answer, so that the rest is not sent blindly.

        Returns:
            One result per issue. Successful items have 'key'; failed items have 'error'.
        """
        results: list[dict] = []
        for issue in issues:
            priority = issue.get("priority", "Medium")
            story_points = issue.get("story_points")
            result = self.create_story(
                issue.get("summary", "Untitled"),
                issue.get("description", ""),
                parent_key=parent_key,
                priority=priority,
                story_points=story_points,
            )
            # Fallback: if Story type fails with 400, retry as Task
            if "error" in result and result.get("status_code") == 400:
                console.print("  [yellow]Story type failed, retrying as Task...[/yellow]")
                result = self.create_task(
                    issue.get("summary", "Untitled"),
                    issue.get("description", ""),
                    parent_key=parent_key,
                    priority=priority,
                    story_points=story_points,
                )
            results.append(result)
            if "error" in result and result.get("status_code") is None:
                results += [{"error": "Not sent, because Jira stopped answering."}
                            for _ in issues[len(results):]]
                break
            time.sleep(0.5)  # Rate limit
        return results

    # -- Read Issues --
    def get_backlog(self, max_results: int = 50) -> list[dict]:
        """Fetch the newest issues of the project.

        Raises:
            JiraError: if Jira does not answer or refuses the request. An empty
                list therefore always means an empty backlog.
        """
        issues: list[dict] = []
        params: dict[str, Any] = {
            "jql": f'project = "{self.project_key}" ORDER BY created DESC',
            "fields": BACKLOG_FIELDS,
        }
        while len(issues) < max_results:
            params["maxResults"] = max_results - len(issues)
            resp = self._request("GET", f"search/jql?{urlencode(params)}")
            if not resp.ok:
                raise JiraError(f"Jira refused the backlog search (HTTP {resp.status_code}).")
            page = resp.json()
            issues.extend(page.get("issues", []))
            if not page.get("nextPageToken"):
                break
            params["nextPageToken"] = page["nextPageToken"]
        return issues[:max_results]

    def get_issue(self, key: str) -> dict | None:
        """Get a single issue by key."""
        resp = self._request("GET", f"issue/{self._check_key(key)}")
        return resp.json() if resp.ok else None

    # -- Comments --
    def add_comment(self, key: str, comment: str) -> bool:
        """Add a comment to an issue."""
        try:
            resp = self._request(
                "POST",
                f"issue/{self._check_key(key)}/comment",
                {"body": self._text_to_adf(comment)},
            )
        except JiraError as e:
            raise JiraError(f"{e}. The comment may exist: check Jira before trying again.") from e
        if resp.ok:
            console.print(f"  [green]Comment added to {key}[/green]")
        return resp.ok

    # -- Boards & Sprints --
    def get_boards(self) -> list[dict]:
        """List Scrum/Kanban boards."""
        resp = self._agile_request("GET", "board")
        return resp.json().get("values", []) if resp.ok else []

    # -- ADF Helpers --
    @staticmethod
    def _inline(text: str) -> list[dict]:
        """Convert one line of text, with **bold** parts, to ADF text nodes."""
        nodes = []
        for part in re.split(r"(\*\*[^*]+\*\*)", text):
            if len(part) > 4 and part.startswith("**") and part.endswith("**"):
                nodes.append({"type": "text", "text": part[2:-2], "marks": [{"type": "strong"}]})
            elif part:
                nodes.append({"type": "text", "text": part})
        return nodes

    @classmethod
    def _text_to_adf(cls, text: str) -> dict:
        """Convert headings, bullets, bold text and paragraphs to Atlassian Document Format."""
        content: list[dict] = []
        paragraph: list[str] = []

        def end_paragraph() -> None:
            if paragraph:
                content.append({"type": "paragraph", "content": cls._inline(" ".join(paragraph))})
                paragraph.clear()

        in_list = False
        for line in str(text or "").split("\n"):
            line = line.strip()
            heading = re.match(r"(#{1,3}) +(.+)", line)
            bullet = re.match(r"[-*] +(.+)", line)
            if heading or bullet or not line:
                end_paragraph()
            if heading:
                content.append({
                    "type": "heading",
                    "attrs": {"level": len(heading[1]) + 1},
                    "content": cls._inline(heading[2]),
                })
            elif bullet:
                if not in_list:
                    content.append({"type": "bulletList", "content": []})
                content[-1]["content"].append({
                    "type": "listItem",
                    "content": [{"type": "paragraph", "content": cls._inline(bullet[1])}],
                })
            elif line:
                paragraph.append(line)
            in_list = bool(bullet)
        end_paragraph()

        return {
            "type": "doc",
            "version": 1,
            "content": content or [{"type": "paragraph", "content": cls._inline("(no description)")}],
        }
