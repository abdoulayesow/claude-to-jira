"""Tests for the six workflows. Only the network is fake: the workflow and Jira code is real."""
import copy
import importlib
import json
from unittest.mock import MagicMock, patch

import pytest
import requests
from click.testing import CliRunner

from src import config
from src.jira_client import EmptyBacklogError, JiraClient, JiraError
from src.main import DEMOS, cli
from src.workflows import fill, to_number
from src.workflows.rice_scoring import rice_score

STORY = {"summary": "S", "user_story": "En tant que...", "acceptance_criteria": ["AC"], "story_points": 3, "priority": "Haute"}
SECTION = {"title": "T", "intro": "I", "changes": ["C"], "business_impact": "B", "kpis_impacted": ["K"],
           "breaking_changes": ["BC"], "known_issues": ["KI"]}
ANSWERS = {
    "personas": {"personas": [{"name": "Mamadou", "role": "Agriculteur [/docs]", "goals": ["G"], "pain_points": ["P"]}]},
    "rice": {"north_star_metric": "N", "features": [{"name": "F", "reach": 100, "impact": 2, "confidence": 0.5, "effort": 2}]},
    "stories": {"epic": {"summary": "E", "description": "D"}, "stories": [{**STORY, "summary": f"S{i}"} for i in range(1, 4)]},
    "backlog-review": {"health_score": "7", "health_label": "Bon", "improvements": [{"issue": "[/x]"}]},
    "release-notes": {"version": "0.2.0", "notes": {k: SECTION for k in ("agriculteurs", "stakeholders", "support")}},
    "retro": {"sprint": "Sprint 3", "icebreaker": {"question": "Q"}, "liked": [{"item": "L", "detail": "D", "who": "W"}],
              "discussion_topics": [{"topic": "T", "time_minutes": 5}], "action_items": [{"action": "A"}]},
}
WRITERS = sorted(set(ANSWERS) - {"backlog-review"})


class FakeJira:
    """Answer like Jira Cloud and remember what was written."""

    def __init__(self, fail_at=None, failure=None, issues=1):
        self.titles, self.bodies = [], []
        self.fail_at, self.failure, self.issues = fail_at, failure, issues

    def __call__(self, method, url, json=None, **kwargs):
        if method == "GET":
            found = [{"key": f"AC-{i}", "fields": {"summary": "[/docs]"}} for i in range(self.issues)]
            return MagicMock(ok=True, status_code=200, json=lambda: {"issues": found})
        self.bodies.append(json["fields"])
        if len(self.bodies) == self.fail_at:
            if isinstance(self.failure, Exception):
                raise self.failure
            return MagicMock(ok=False, status_code=self.failure, text="refused [/x]")
        self.titles.append(json["fields"]["summary"])
        key = f"AC-{len(self.titles)}"
        return MagicMock(ok=True, status_code=201, json=lambda: {"key": key})


@pytest.fixture(autouse=True)
def no_waiting():
    with patch("src.jira_client.time.sleep"):
        yield


def _run(name, jira=None, push=False, answer=None, **params):
    claude = MagicMock()
    claude.generate_json.return_value = copy.deepcopy(answer or ANSWERS[name])
    with patch("src.jira_client.requests.request", side_effect=jira or FakeJira()):
        result = importlib.import_module(DEMOS[name][1]).run(claude, JiraClient(), push_to_jira=push, **params)
    return result, claude.generate_json.call_args.args[0]


@pytest.mark.parametrize("name", sorted(ANSWERS))
def test_nothing_is_written_without_the_request(name):
    jira = FakeJira()
    result, _ = _run(name, jira)
    assert jira.bodies == []
    assert result["jira_result"]["jira_keys"] == []


@pytest.mark.parametrize("name", WRITERS)
def test_written_on_request(name):
    jira = FakeJira()
    written = _run(name, jira, push=True)[0]["jira_result"]
    assert len(jira.titles) == (4 if name == "stories" else 1)
    assert written["jira_success"] is True
    assert written["jira_keys"] == [f"AC-{i + 1}" for i in range(len(jira.titles))]


def test_backlog_review_never_writes():
    jira = FakeJira()
    _run("backlog-review", jira, push=True)
    assert jira.bodies == []


@pytest.mark.parametrize("name", WRITERS)
@pytest.mark.parametrize("failure", [403, requests.ConnectionError()])
def test_a_jira_failure_is_reported(name, failure):
    written = _run(name, FakeJira(1, failure), push=True)[0]["jira_result"]
    assert written["jira_success"] is False
    assert written["jira_errors"]


class TestStories:
    def test_a_lost_connection_keeps_what_was_created(self):
        """Regression: issues already in Jira were not reported, so a second run made duplicates."""
        jira = FakeJira(fail_at=3, failure=requests.ConnectionError())
        written = _run("stories", jira, push=True)[0]["jira_result"]
        assert written["jira_keys"] == ["AC-1", "AC-2"]
        assert "S2" in written["jira_errors"][0] and "check Jira" in written["jira_errors"][0]
        assert "S3" in written["jira_errors"][1] and "Not sent" in written["jira_errors"][1]
        assert len(jira.bodies) == 3
        assert written["jira_success"] is False

    def test_no_stories_without_their_epic(self):
        jira = FakeJira(1, 403)
        _run("stories", jira, push=True)
        assert len(jira.bodies) == 1

    def test_story_type_refused_becomes_a_task(self):
        jira = FakeJira(2, 400)
        assert _run("stories", jira, push=True)[0]["jira_result"]["jira_success"] is True
        assert [b["issuetype"]["name"] for b in jira.bodies] == ["Epic", "Story", "Task", "Story", "Story"]

    @pytest.mark.parametrize(("points", "expected"), [("5", 5), (None, None), ("?", None), (3, 3)])
    def test_points_of_any_type(self, points, expected):
        """Regression: text or missing points crashed after Jira was written."""
        answer = {"epic": {"summary": "E"}, "stories": [{**STORY, "story_points": points}]}
        assert _run("stories", answer=answer, push=True)[0]["stories"][0]["story_points"] == expected


class TestRice:
    @pytest.mark.parametrize(("effort", "expected"), [(2, 800), (0.5, 3200), ("0.5", 3200), (0, None), (None, None), ("many", None)])
    def test_formula(self, effort, expected):
        assert rice_score({"reach": 1000, "impact": 2, "confidence": 0.8, "effort": effort}) == expected

    def test_the_model_score_is_ignored(self):
        """Regression: an invented score decided the ranking."""
        small = {"name": "small", "reach": 10, "impact": 1, "confidence": 1, "effort": 1, "rice_score": 9999}
        big = {"name": "big", "reach": 1000, "impact": 1, "confidence": 1, "effort": 1, "rice_score": 1}
        features = _run("rice", answer={"features": [small, big]})[0]["features"]
        assert [(f["name"], f["rice_score"]) for f in features] == [("big", 1000), ("small", 10)]

    def test_numbers_that_are_not_numbers(self):
        assert [to_number(v) for v in ("nan", "inf", "x", [], None, True, "9" * 400)] == [None] * 7

    def test_numbers_as_people_write_them(self):
        written = ("2", 2.5, "5 000", "5\u202f000", "5,000", "0,8", "0,800", "80%", "80 %")
        assert [to_number(v) for v in written] == [2, 2.5, 5000, 5000, 5000, 0.8, 0.8, 0.8, 0.8]

    def test_a_feature_without_a_score_comes_last(self):
        unknown = {"name": "unknown", "reach": "?", "impact": 1, "confidence": 1, "effort": 1}
        known = {"name": "known", "reach": 1, "impact": 1, "confidence": 1, "effort": 9}
        features = _run("rice", answer={"features": [unknown, known]})[0]["features"]
        assert [f["name"] for f in features] == ["known", "unknown"]


def test_empty_backlog_is_said_clearly():
    with pytest.raises(EmptyBacklogError):
        _run("backlog-review", FakeJira(issues=0))


def test_parameters_reach_the_prompt():
    prompt = _run("personas", count=5, region="Senegal")[1]
    assert "5 personas" in prompt and "Senegal" in prompt and "Kindia" not in prompt
    prompt = _run("release-notes", version="v3.1.0")[1]
    assert '"version": "v3.1.0"' in prompt and "0.2.0" not in prompt
    assert "Sprint 9" in _run("retro", sprint_number=9)[1]
    assert "Paiement" in _run("stories", epic_theme="Paiement")[1]
    assert "4 fonctionnalités" in _run("rice", feature_count=4)[1]


@pytest.mark.parametrize("name", WRITERS)
def test_another_project_name_replaces_the_sample(name, monkeypatch):
    monkeypatch.setattr(config, "PROJECT_NAME", "Autre Projet")
    jira = FakeJira()
    _run(name, jira, push=True)
    assert "agriconnect" not in json.dumps(jira.bodies).lower()
    assert "autre-projet" in jira.bodies[0]["labels"]


def test_the_system_prompt_has_no_sample_rules_outside_the_context_file(monkeypatch):
    monkeypatch.setattr(config, "get_project_context", lambda: "MY PROJECT")
    prompt = config.get_system_prompt()
    assert "MY PROJECT" in prompt
    for word in ("Guinée", "guinéen", "Orange Money", "literacy"):
        assert word not in prompt


def _with_nulls(value):
    if isinstance(value, dict):
        return {key: _with_nulls(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_with_nulls(item) for item in value] + [None]
    return None


@pytest.mark.parametrize("name", sorted(ANSWERS))
class TestWrongShape:
    """Valid JSON that does not have the requested content."""

    @pytest.mark.parametrize("answer", [{"other": 1}, "nulls", "empty"])
    def test_no_content_is_a_failure(self, name, answer):
        """Regression: an empty answer became an empty Jira task and a success."""
        if answer == "nulls":
            answer = dict.fromkeys(ANSWERS[name])
        elif answer == "empty":
            answer = {key: type(value)() for key, value in ANSWERS[name].items()}
        jira = FakeJira()
        assert _run(name, jira, push=True, answer=answer)[0] is None
        assert jira.bodies == []

    @pytest.mark.parametrize("blank", ["", "  ", None])
    def test_items_without_a_name_are_dropped(self, name, blank):
        """Regression: a list of blank items became a Jira task titled "?"."""
        def emptied(value):
            if isinstance(value, dict):
                return {key: emptied(item) for key, item in value.items()}
            return [emptied(item) for item in value] if isinstance(value, list) else blank
        jira = FakeJira()
        assert _run(name, jira, push=True, answer=emptied(ANSWERS[name]))[0] is None
        assert jira.bodies == []

    def test_missing_details_do_not_crash(self, name):
        answer = _with_nulls(ANSWERS[name])
        if name == "stories":
            answer["epic"]["summary"] = "E"
        if name == "backlog-review":
            answer["health_score"] = 5
        result = _run(name, push=True, answer=answer)[0]
        assert result is None or not result["jira_result"]["jira_errors"]

    def test_text_instead_of_a_list(self, name):
        answer = json.loads(json.dumps(ANSWERS[name]).replace('["G"]', '"G"').replace('["AC"]', '"AC"').replace('["C"]', "3"))
        assert _run(name, push=True, answer=answer)[0]


def test_a_prompt_without_its_placeholder_is_an_error():
    """After customization, a dashboard field must not be ignored silently."""
    assert fill("Sprint [[sprint]]", sprint=4) == "Sprint 4"
    with pytest.raises(ValueError, match="sprint"):
        fill("My prompt", sprint=4)


class TestMenu:
    def _full_demo(self, answer, jira):
        with patch("src.main.ClaudeClient") as claude, patch("src.jira_client.requests.request", side_effect=jira):
            claude.return_value.generate_json.side_effect = [copy.deepcopy(ANSWERS[name]) for name in DEMOS]
            choice = str(len(DEMOS) + 1)
            return CliRunner().invoke(cli, [], input=f"{choice}\n{answer}\n" + "\n" * len(DEMOS) + "0\n").output

    def test_full_demo_writes_only_after_a_yes(self):
        jira = FakeJira()
        assert "FULL DEMO COMPLETE" in self._full_demo("n", jira) and jira.bodies == []
        jira = FakeJira()
        assert "FULL DEMO COMPLETE" in self._full_demo("y", jira)
        one_by_one = [FakeJira() for _ in DEMOS]
        for name, single in zip(DEMOS, one_by_one, strict=True):
            _run(name, single, push=True)
        assert len(jira.bodies) == sum(len(single.bodies) for single in one_by_one) > 0

    def test_full_demo_shows_failures(self):
        output = self._full_demo("y", FakeJira(1, 403))
        assert "with failures: personas" in output and "COMPLETE" not in output


class TestCommandLine:
    """The real command, from the options to the Jira request."""

    def _cli(self, *args, jira=None):
        jira = jira or FakeJira()
        with patch("src.main.ClaudeClient") as claude, patch("src.jira_client.requests.request", side_effect=jira):
            claude.return_value.generate_json.side_effect = lambda _: copy.deepcopy(ANSWERS[args[1]])
            return CliRunner().invoke(cli, args), jira

    def test_writes_only_with_the_option(self):
        result, jira = self._cli("--demo", "personas")
        assert (result.exit_code, jira.bodies) == (0, [])
        result, jira = self._cli("--demo", "personas", "--push-to-jira")
        assert result.exit_code == 0 and len(jira.bodies) == 1
        assert "AC-1" in result.output

    def test_a_refusal_is_an_error(self):
        """Regression: the command printed a green message and exited with 0."""
        result, _ = self._cli("--demo", "stories", "--push-to-jira", jira=FakeJira(2, 403))
        assert result.exit_code == 1
        assert "Not created in Jira" in result.output

    def test_empty_backlog(self):
        result, _ = self._cli("--demo", "backlog-review", jira=FakeJira(issues=0))
        assert result.exit_code == 1 and "vide" in result.output

    def test_connection_check_without_network(self):
        with patch("src.main.ClaudeClient"), \
             patch("src.jira_client.requests.request", side_effect=requests.ConnectionError):
            result = CliRunner().invoke(cli, ["--test"])
        assert result.exit_code == 1 and isinstance(result.exception, SystemExit)


def test_jira_errors_have_one_type():
    with patch("src.jira_client.requests.request", side_effect=requests.Timeout):
        with pytest.raises(JiraError):
            JiraClient().get_projects()
