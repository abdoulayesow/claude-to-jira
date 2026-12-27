"""Unit tests for Jira client ADF conversion."""
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

import pytest
import requests

from src import config
from src.jira_client import JiraClient, JiraError


class TestTextToADF:
    """Test the text-to-ADF conversion."""

    def test_simple_paragraph(self):
        result = JiraClient._text_to_adf("Hello world")
        assert result["type"] == "doc"
        assert result["version"] == 1
        assert len(result["content"]) == 1
        assert result["content"][0]["type"] == "paragraph"

    def test_heading(self):
        result = JiraClient._text_to_adf("# My Heading\n\nSome text")
        assert result["content"][0]["type"] == "heading"
        assert result["content"][0]["attrs"]["level"] == 2

    def test_bullet_list(self):
        result = JiraClient._text_to_adf("- Item 1\n- Item 2\n- Item 3")
        assert result["content"][0]["type"] == "bulletList"
        assert len(result["content"][0]["content"]) == 3

    def test_empty_text(self):
        result = JiraClient._text_to_adf("")
        assert result["type"] == "doc"
        assert len(result["content"]) >= 1


class TestPriorityMapping:
    """Test the French→English priority normalization."""

    def test_french_haute(self):
        assert JiraClient._normalize_priority("Haute") == "High"

    def test_french_moyenne(self):
        assert JiraClient._normalize_priority("Moyenne") == "Medium"

    def test_french_basse(self):
        assert JiraClient._normalize_priority("Basse") == "Low"

    def test_french_critique(self):
        assert JiraClient._normalize_priority("Critique") == "Highest"

    def test_english_passthrough(self):
        assert JiraClient._normalize_priority("High") == "High"
        assert JiraClient._normalize_priority("Medium") == "Medium"
        assert JiraClient._normalize_priority("Low") == "Low"
        assert JiraClient._normalize_priority("Highest") == "Highest"
        assert JiraClient._normalize_priority("Lowest") == "Lowest"

    def test_case_insensitive(self):
        assert JiraClient._normalize_priority("haute") == "High"
        assert JiraClient._normalize_priority("HAUTE") == "High"
        assert JiraClient._normalize_priority("moyenne") == "Medium"
        assert JiraClient._normalize_priority("CRITIQUE") == "Highest"

    def test_unknown_defaults_to_medium(self):
        assert JiraClient._normalize_priority("Urgente") == "Medium"
        assert JiraClient._normalize_priority("???") == "Medium"
        assert JiraClient._normalize_priority("") == "Medium"


def _response(status=200, body=None):
    return MagicMock(ok=status < 400, status_code=status, text="", json=lambda: body or {})


class TestBacklog:
    """The old /rest/api/3/search address was removed by Atlassian."""

    def test_uses_the_current_address_and_asks_for_fields(self):
        page = {"issues": [{"key": "AC-1"}]}
        with patch("src.jira_client.requests.request", return_value=_response(body=page)) as call:
            assert JiraClient().get_backlog() == [{"key": "AC-1"}]
        url = urlsplit(call.call_args.args[1])
        assert url.path == "/rest/api/3/search/jql"
        query = parse_qs(url.query)
        assert "summary" in query["fields"][0]
        assert query["jql"][0].startswith('project = "AC"')

    def test_reads_the_next_page(self):
        pages = [
            _response(body={"issues": [{"key": "AC-2"}], "nextPageToken": "next"}),
            _response(body={"issues": [{"key": "AC-1"}]}),
        ]
        with patch("src.jira_client.requests.request", side_effect=pages) as call:
            assert len(JiraClient().get_backlog()) == 2
        assert "nextPageToken=next" in call.call_args.args[1]

    def test_a_refusal_is_not_an_empty_backlog(self):
        with patch("src.jira_client.requests.request", return_value=_response(410)):
            with pytest.raises(JiraError, match="410"):
                JiraClient().get_backlog()

    def test_no_answer_is_not_an_empty_backlog(self):
        with patch("src.jira_client.requests.request", side_effect=requests.ConnectionError):
            with pytest.raises(JiraError):
                JiraClient().get_backlog()


class TestIssueKeys:
    """Claude and guests choose issue keys, so they stay inside the project."""

    @pytest.mark.parametrize("key", ["OTHER-1", "AC-1/../../myself", "AC-", "../project/search"])
    def test_other_keys_are_refused(self, key):
        with patch("src.jira_client.requests.request") as call:
            with pytest.raises(ValueError):
                JiraClient().get_issue(key)
            with pytest.raises(ValueError):
                JiraClient().add_comment(key, "text")
        call.assert_not_called()

    def test_project_key_is_accepted(self):
        with patch("src.jira_client.requests.request", return_value=_response(body={"key": "AC-42"})):
            assert JiraClient().get_issue("AC-42") == {"key": "AC-42"}


def test_story_points_are_sent_only_when_the_field_is_configured(monkeypatch):
    with patch("src.jira_client.requests.request", return_value=_response(body={"key": "AC-1"})) as call:
        JiraClient().create_story("Title", "Text", story_points=5)
        assert 5 not in call.call_args.kwargs["json"]["fields"].values()
        monkeypatch.setattr(config, "JIRA_STORY_POINTS_FIELD", "customfield_10016")
        JiraClient().create_story("Title", "Text", story_points=5)
        assert call.call_args.kwargs["json"]["fields"]["customfield_10016"] == 5
