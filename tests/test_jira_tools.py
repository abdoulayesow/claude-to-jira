"""Unit tests for Jira tool schemas and execution dispatcher."""
from unittest.mock import MagicMock

from src.web.jira_tools import execute_tool, get_tools


class TestGetTools:
    """Test tool schema generation."""

    def test_returns_all_tools_by_default(self):
        tools = get_tools()
        names = [t["name"] for t in tools]
        assert "get_backlog" in names
        assert "get_issue" in names
        assert "create_epic" in names
        assert "create_story" in names
        assert "create_task" in names
        assert "add_comment" in names
        assert len(tools) == 6

    def test_excludes_write_tools_for_guests(self):
        tools = get_tools(include_write=False)
        names = [t["name"] for t in tools]
        assert "get_backlog" in names
        assert "get_issue" in names
        assert "create_epic" not in names
        assert "create_story" not in names
        assert "create_task" not in names
        assert "add_comment" not in names
        assert len(tools) == 2

    def test_tool_schemas_have_required_fields(self):
        tools = get_tools()
        for tool in tools:
            assert "name" in tool, f"Tool missing 'name': {tool}"
            assert "description" in tool, f"Tool missing 'description': {tool}"
            assert "input_schema" in tool, f"Tool missing 'input_schema': {tool}"
            assert isinstance(tool["name"], str)
            assert isinstance(tool["description"], str)
            assert isinstance(tool["input_schema"], dict)


class TestExecuteTool:
    """Test tool execution dispatcher."""

    def _make_jira(self):
        """Create a mock JiraClient."""
        return MagicMock()

    def test_get_backlog(self):
        jira = self._make_jira()
        jira.get_backlog.return_value = [
            {"key": "AC-1", "fields": {"summary": "Issue 1", "status": {"name": "To Do"}, "issuetype": {"name": "Story"}}},
            {"key": "AC-2", "fields": {"summary": "Issue 2", "status": {"name": "Done"}, "issuetype": {"name": "Task"}}},
        ]
        result = execute_tool("get_backlog", {"max_results": 10}, jira)
        jira.get_backlog.assert_called_once_with(max_results=10)
        assert result["count"] == 2
        assert result["issues"][0]["key"] == "AC-1"
        assert result["issues"][1]["status"] == "Done"

    def test_get_backlog_caps_at_50(self):
        jira = self._make_jira()
        jira.get_backlog.return_value = []
        execute_tool("get_backlog", {"max_results": 100}, jira)
        jira.get_backlog.assert_called_once_with(max_results=50)

    def test_get_issue(self):
        jira = self._make_jira()
        jira.get_issue.return_value = {
            "key": "AC-42",
            "fields": {"summary": "Test issue", "status": {"name": "In Progress"}, "issuetype": {"name": "Epic"}},
        }
        result = execute_tool("get_issue", {"issue_key": "AC-42"}, jira)
        jira.get_issue.assert_called_once_with("AC-42")
        assert result["key"] == "AC-42"
        assert result["type"] == "Epic"

    def test_get_issue_not_found(self):
        jira = self._make_jira()
        jira.get_issue.return_value = None
        result = execute_tool("get_issue", {"issue_key": "AC-999"}, jira)
        assert "error" in result

    def test_create_epic(self):
        jira = self._make_jira()
        jira.create_epic.return_value = {"key": "AC-10"}
        result = execute_tool("create_epic", {"summary": "Auth epic", "description": "Auth system"}, jira)
        jira.create_epic.assert_called_once_with("Auth epic", "Auth system")
        assert result["key"] == "AC-10"
        assert result["type"] == "Epic"

    def test_create_epic_error(self):
        jira = self._make_jira()
        jira.create_epic.return_value = {"error": "Permission denied", "status_code": 403}
        result = execute_tool("create_epic", {"summary": "Epic", "description": "Desc"}, jira)
        assert "error" in result

    def test_create_story(self):
        jira = self._make_jira()
        jira.create_story.return_value = {"key": "AC-11"}
        result = execute_tool("create_story", {
            "summary": "Login story",
            "description": "As a user...",
            "parent_key": "AC-10",
            "priority": "High",
        }, jira)
        jira.create_story.assert_called_once_with(
            "Login story", "As a user...",
            parent_key="AC-10", priority="High",
        )
        assert result["key"] == "AC-11"

    def test_create_story_fallback_to_task(self):
        jira = self._make_jira()
        jira.create_story.return_value = {"error": "Story type not found", "status_code": 400}
        jira.create_task.return_value = {"key": "AC-12"}
        result = execute_tool("create_story", {
            "summary": "Fallback story",
            "description": "Desc",
        }, jira)
        jira.create_story.assert_called_once()
        jira.create_task.assert_called_once()
        assert result["key"] == "AC-12"
        assert result["type"] == "Task"

    def test_create_task(self):
        jira = self._make_jira()
        jira.create_task.return_value = {"key": "AC-13"}
        result = execute_tool("create_task", {
            "summary": "Setup CI",
            "description": "Configure pipeline",
        }, jira)
        jira.create_task.assert_called_once()
        assert result["key"] == "AC-13"
        assert result["type"] == "Task"

    def test_add_comment_success(self):
        jira = self._make_jira()
        jira.add_comment.return_value = True
        result = execute_tool("add_comment", {
            "issue_key": "AC-42",
            "comment": "Looks good!",
        }, jira)
        jira.add_comment.assert_called_once_with("AC-42", "Looks good!")
        assert result["comment_added"] is True

    def test_add_comment_failure(self):
        jira = self._make_jira()
        jira.add_comment.return_value = False
        result = execute_tool("add_comment", {
            "issue_key": "AC-42",
            "comment": "Test",
        }, jira)
        assert "error" in result

    def test_unknown_tool(self):
        jira = self._make_jira()
        result = execute_tool("nonexistent_tool", {}, jira)
        assert "error" in result
        assert "Unknown tool" in result["error"]

    def test_exception_handling(self):
        jira = self._make_jira()
        jira.get_backlog.side_effect = ConnectionError("Network error")
        result = execute_tool("get_backlog", {}, jira)
        assert "error" in result
        assert "Network error" in result["error"]
