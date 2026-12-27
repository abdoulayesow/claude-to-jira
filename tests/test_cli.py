"""Tests for the command line."""
from pathlib import Path
from unittest.mock import MagicMock, patch

from click.testing import CliRunner
from dotenv import dotenv_values

from src import config
from src.jira_client import JiraError
from src.main import cli


def _run(*args, answers=""):
    with patch("src.main.ClaudeClient"), patch("src.main.JiraClient"), \
         patch("importlib.import_module") as load:
        load.return_value.run.return_value = {"ok": True}
        result = CliRunner().invoke(cli, args, input=answers)
    return result, load.return_value.run


def test_menu_does_not_write_to_jira_by_default():
    """Regression: the menu wrote to Jira without asking."""
    _, run = _run(answers="1\n\n\n0\n")
    assert run.call_args.kwargs["push_to_jira"] is False


def test_menu_writes_to_jira_after_a_yes():
    _, run = _run(answers="1\ny\n\n0\n")
    assert run.call_args.kwargs["push_to_jira"] is True


def test_personas_do_not_need_jira_settings(monkeypatch):
    monkeypatch.setattr(config, "JIRA_API_TOKEN", "")
    assert _run("--demo", "personas")[0].exit_code == 0
    assert _run("--demo", "personas", "--push-to-jira")[0].exit_code == 1


def test_jira_failure_is_shown():
    with patch("src.main.ClaudeClient"), patch("src.main.JiraClient") as jira:
        jira.return_value.get_backlog.side_effect = JiraError("Jira refused the backlog search (HTTP 410).")
        result = CliRunner().invoke(cli, ["--demo", "backlog-review"])
    assert "410" in result.output
    assert result.exit_code == 1


def test_web_without_login_listens_on_this_computer_only():
    app = MagicMock()
    with patch("src.web.app.create_app", return_value=app) as create:
        CliRunner().invoke(cli, ["--web"])
    assert create.call_args.kwargs == {"require_login": False}
    assert app.run.call_args.kwargs["host"] == "127.0.0.1"


def test_web_refuses_a_half_configured_login(monkeypatch):
    monkeypatch.setenv("GUEST_PIN", "123456")
    result = CliRunner().invoke(cli, ["--web"])
    assert result.exit_code == 1
    assert "SECRET_KEY" in result.output


def test_example_settings_are_shipped_without_secrets():
    """Regression: .gitignore hid .env.example, so a fresh clone could not be set up."""
    example = Path(__file__).parent.parent / ".env.example"
    assert example.is_file()
    # A sample Jira address would also hide a missing one, and receive the Jira token.
    filled = {name: value for name, value in dotenv_values(example).items() if value}
    assert filled == {
        "JIRA_PROJECT_KEY": "AC",
        "MAX_QUERIES_GUEST": "20",
        "MAX_QUERIES_USER": "100",
        "MAX_QUERIES_PER_DAY": "200",
    }
