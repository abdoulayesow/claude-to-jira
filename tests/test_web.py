"""Tests for the web dashboard. They use the real login packages."""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from src import config
from src.jira_client import JiraError
from src.web import app as web
from src.web import db
from src.web.app import create_app
from src.web.auth import User

from .conftest import message, text_block

SECRET = "a-long-random-value-for-tests"
OWNER = "owner@example.com"
PIN = "123456"


@pytest.fixture
def workflow():
    """Replace the workflow modules by a fake."""
    with patch("src.web.app.importlib.import_module") as load:
        load.return_value.run.return_value = {"ok": True}
        yield load.return_value.run


def _finish(app):
    app.config["CLAUDE_CLIENT"] = MagicMock()
    app.config["CLAUDE_CLIENT"].chat_with_tools.return_value = message(text_block("Bonjour"))
    app.config["JIRA_CLIENT"] = MagicMock()
    return app


@pytest.fixture
def client():
    """The local app, without login."""
    return _finish(create_app(require_login=False)).test_client()


@pytest.fixture
def login_app(monkeypatch):
    """The hosted app, with Google and guest login."""
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "fake-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "fake-secret")
    monkeypatch.setenv("ALLOWED_EMAILS", OWNER)
    monkeypatch.setenv("GUEST_PIN", PIN)
    monkeypatch.setenv("SECRET_KEY", SECRET)
    monkeypatch.setenv("FLASK_ENV", "development")
    return _finish(create_app())


def _google(app, email=OWNER, verified=True):
    """Sign in through the real callback, with a fake answer from Google."""
    client = app.test_client()
    info = {"email": email, "email_verified": verified, "name": "Test"}
    with patch.object(app.config["OAUTH"].google, "authorize_access_token", return_value={"userinfo": info}):
        client.get("/auth/callback")
    return client


def _guest(app, email="guest@example.com", pin=PIN):
    client = app.test_client()
    client.post("/auth/login/guest", data={"pin": pin, "guest_name": "Guest", "guest_email": email})
    return client


def _is_in(client):
    return client.get("/api/workflows").status_code == 200


class TestStart:
    """The app refuses to start when its login is not safe."""

    def test_no_login_method(self):
        with pytest.raises(RuntimeError, match="GUEST_PIN"):
            create_app()

    @pytest.mark.parametrize(("name", "value"), [
        ("ALLOWED_EMAILS", ""), ("SECRET_KEY", ""), ("SECRET_KEY", "change-me-to-a-random-string"), ("GUEST_PIN", "1234"),
    ])
    def test_unsafe_setting(self, login_app, monkeypatch, name, value):
        monkeypatch.setenv(name, value)
        with pytest.raises(RuntimeError, match=name):
            create_app()

    def test_local_app_answers_this_computer_only(self, client):
        assert client.get("/", headers={"Host": "attacker.example"}).status_code == 400

    def test_other_websites_cannot_send_requests(self, client, workflow):
        resp = client.post("/api/workflows/personas", headers={"Origin": "https://attacker.example"})
        assert resp.status_code == 403
        workflow.assert_not_called()
        assert client.post("/api/workflows/personas", headers={"Origin": "http://localhost"}).status_code == 200


class TestLogin:
    def test_everything_needs_a_login(self, login_app):
        client = login_app.test_client()
        for rule in login_app.url_map.iter_rules():
            if rule.endpoint.startswith("auth.") or rule.endpoint in {"static", "favicon"}:
                continue
            path = rule.rule.replace("<name>", "personas").replace("<session_id>", "x")
            for method in rule.methods - {"HEAD", "OPTIONS"}:
                resp = client.open(path, method=method)
                assert resp.status_code == 302, (method, path)
                assert "/auth/login" in resp.headers["Location"]

    def test_login_page(self, login_app):
        page = login_app.test_client().get("/auth/login").get_data(as_text=True)
        assert "Se connecter avec Google" in page

    def test_allowed_google_account(self, login_app):
        assert _is_in(_google(login_app))

    def test_other_or_unverified_google_account(self, login_app):
        assert not _is_in(_google(login_app, email="other@example.com"))
        assert not _is_in(_google(login_app, verified=False))

    def test_removed_email_loses_access(self, login_app, monkeypatch):
        client = _google(login_app)
        monkeypatch.setenv("ALLOWED_EMAILS", "someone-else@example.com")
        assert not _is_in(client)

    def test_session_survives_a_restart(self, login_app):
        client = _google(login_app)
        User._store.clear()
        db._users.clear()
        assert _is_in(client)

    def test_logout(self, login_app):
        client = _google(login_app)
        client.get("/auth/logout")
        assert not _is_in(client)

    def test_guest_pin(self, login_app):
        assert _is_in(_guest(login_app))
        assert not _is_in(_guest(login_app, pin="000000"))
        assert not _is_in(_guest(login_app, pin="é"))

    def test_pin_guessing_is_limited(self, login_app):
        client = login_app.test_client()
        codes = [client.post("/auth/login/guest", data={"pin": "0"}).status_code for _ in range(6)]
        assert codes[-1] == 429


class TestGuest:
    def test_guest_cannot_take_over_an_account(self, login_app, workflow):
        """Regression: typing the owner's email gave a guest the owner's account."""
        owner = _google(login_app)
        owner.post("/api/chat", json={"message": "Secret plan"})
        guest = _guest(login_app, email=OWNER)
        assert guest.get("/api/chats").get_json()["chats"] == []
        guest.post("/api/workflows/personas", json={"push_to_jira": True})
        assert workflow.call_args.kwargs["push_to_jira"] is False
        assert len(owner.get("/api/chats").get_json()["chats"]) == 1

    def test_guest_chat_has_no_write_tool(self, login_app):
        claude = login_app.config["CLAUDE_CLIENT"]
        _guest(login_app).post("/api/chat", json={"message": "Bonjour"})
        assert {t["name"] for t in claude.chat_with_tools.call_args.args[1]} == {"get_backlog", "get_issue"}
        _google(login_app).post("/api/chat", json={"message": "Bonjour"})
        assert "create_epic" in {t["name"] for t in claude.chat_with_tools.call_args.args[1]}

    def test_guest_page_knows_the_role(self, login_app):
        assert 'window.userRole = "guest"' in _guest(login_app).get("/").get_data(as_text=True)


class TestLimits:
    def test_workflows_count(self, client, workflow, monkeypatch):
        """Regression: workflows ignored the limit."""
        monkeypatch.setattr(web, "MAX_QUERIES_USER", 2)
        codes = [client.post("/api/workflows/personas").status_code for _ in range(3)]
        assert codes == [200, 200, 429]
        assert workflow.call_count == 2
        assert client.post("/api/chat", json={"message": "Bonjour"}).status_code == 429

    def test_daily_limit_covers_new_sessions(self, login_app, workflow, monkeypatch):
        monkeypatch.setattr(web, "MAX_QUERIES_PER_DAY", 2)
        codes = [_guest(login_app).post("/api/workflows/personas").status_code for _ in range(3)]
        assert codes == [200, 200, 429]

    def test_status_spends_nothing(self, client):
        claude = client.application.config["CLAUDE_CLIENT"]
        claude.check_model.return_value = True
        client.application.config["JIRA_CLIENT"].get_user_name.return_value = None
        status = client.get("/api/status").get_json()
        assert (status["claude"], status["jira"]) == (True, False)
        claude.client.messages.create.assert_not_called()


class TestWorkflows:
    def test_list(self, client):
        workflows = client.get("/api/workflows").get_json()["workflows"]
        assert set(workflows) == {"personas", "rice", "stories", "backlog-review", "release-notes", "retro"}

    def test_run(self, client, workflow):
        resp = client.post("/api/workflows/personas", json={"params": {"count": "5", "region": "Senegal"}})
        assert resp.get_json() == {"success": True, "data": {"ok": True}}
        assert workflow.call_args.kwargs == {"push_to_jira": False, "count": 5, "region": "Senegal"}

    def test_push_to_jira(self, client, workflow):
        client.post("/api/workflows/personas", json={"push_to_jira": True})
        assert workflow.call_args.kwargs["push_to_jira"] is True

    @pytest.mark.parametrize("params", [
        {"count": 1000}, {"count": "many"}, {"region": "x" * 201}, {"region": ["x"]},
        {"push_to_jira": True}, {"claude": 1}, ["count"],
    ])
    def test_unexpected_parameters_are_refused(self, client, workflow, params):
        assert client.post("/api/workflows/personas", json={"params": params}).status_code == 400
        workflow.assert_not_called()

    def test_unknown_workflow(self, client):
        assert client.post("/api/workflows/unknown").status_code == 404

    def test_failures(self, client, workflow):
        workflow.return_value = None
        assert client.post("/api/workflows/personas").status_code == 500
        workflow.side_effect = RuntimeError("secret detail")
        resp = client.post("/api/workflows/personas")
        assert resp.status_code == 500
        assert "secret detail" not in resp.get_data(as_text=True)

    def test_jira_failure_is_not_an_empty_backlog(self, client):
        client.application.config["JIRA_CLIENT"].get_backlog.side_effect = JiraError("HTTP 410")
        resp = client.post("/api/workflows/backlog-review")
        assert resp.status_code == 502
        assert "410" in resp.get_json()["error"]

    def test_jira_not_configured(self, client, workflow):
        client.application.config["JIRA_CLIENT"] = None
        assert client.post("/api/workflows/personas").status_code == 200
        assert client.post("/api/workflows/personas", json={"push_to_jira": True}).status_code == 503


class TestChat:
    def test_round_trip(self, client):
        first = client.post("/api/chat", json={"message": "Un"}).get_json()
        assert first["data"]["response"] == "Bonjour"
        client.post("/api/chat", json={"message": "Deux", "session_id": first["session_id"]})
        sent = client.application.config["CLAUDE_CLIENT"].chat_with_tools.call_args.args[0]
        assert [m["content"] for m in sent[:3]] == ["Un", "Bonjour", "Deux"]

    def test_failed_message_is_not_kept(self, client):
        claude = client.application.config["CLAUDE_CLIENT"]
        claude.chat_with_tools.return_value = None
        resp = client.post("/api/chat", json={"message": "Perdu", "session_id": "s"})
        assert resp.status_code == 500
        assert db.load_session("anon:s") == []

    @pytest.mark.parametrize("body", [{}, {"message": " "}, {"message": 3}, {"message": "x" * 8001}, ["x"]])
    def test_bad_message(self, client, body):
        assert client.post("/api/chat", json=body).status_code == 400

    def test_old_saved_model_uses_the_default(self, client):
        claude = client.application.config["CLAUDE_CLIENT"]
        client.post("/api/chat", json={"message": "Un", "model": "a-retired-model"})
        assert claude.chat_with_tools.call_args.kwargs["model_override"] is None
        client.post("/api/chat", json={"message": "Un", "model": "claude-haiku-5-5"})
        assert claude.chat_with_tools.call_args.kwargs["model_override"] == "claude-haiku-5-5"

    def test_rename_and_delete(self, client):
        chat = client.post("/api/chat", json={"message": "Un"}).get_json()["session_id"]
        assert client.patch(f"/api/chats/{chat}", json={"title": "Titre"}).get_json()["title"] == "Titre"
        assert client.patch(f"/api/chats/{chat}", json={}).status_code == 400
        assert client.delete(f"/api/chats/{chat}").status_code == 200
        assert client.get("/api/chats").get_json()["chats"] == []


class TestToolLoop:
    def _loop(self, history):
        thinking = SimpleNamespace(type="thinking", thinking="", signature="signed")
        call = SimpleNamespace(type="tool_use", id="1", name="get_backlog", input={})
        first = message(thinking, call, stop_reason="tool_use")
        sent = []
        answers = iter([first, message(text_block("Fini"))])
        claude = MagicMock()
        claude.chat_with_tools.side_effect = lambda messages, *a, **k: (sent.append(list(messages)), next(answers))[1]
        jira = MagicMock()
        jira.get_backlog.return_value = []
        text, actions = web._run_tool_loop(claude, jira, history, web.get_tools())
        return first, sent, text, actions

    def test_thinking_blocks_go_back_unchanged(self):
        history = [{"role": "user", "content": "Backlog ?"}]
        first, sent, text, actions = self._loop(history)
        assert sent[1][1] == {"role": "assistant", "content": first.content}
        assert text == "Fini"
        assert actions[0]["tool"] == "get_backlog"
        assert history == [{"role": "user", "content": "Backlog ?"}]

    def test_earlier_messages_do_not_change_during_the_loop(self):
        history = [{"role": "user" if i % 2 == 0 else "assistant", "content": str(i)} for i in range(41)]
        _, sent, _, _ = self._loop(history)
        assert sent[0][0]["role"] == "user"
        assert sent[1][:len(sent[0])] == sent[0]


def test_page_lists_the_configured_models(client):
    page = client.get("/").get_data(as_text=True)
    for model in config.MODELS.values():
        assert model["label"] in page


def test_pages_cannot_load_images_from_any_site(client):
    """Regression: an image address in an answer could carry project data to another site."""
    policy = client.get("/").headers["Content-Security-Policy"]
    images = next(part for part in policy.split("; ") if part.startswith("img-src"))
    assert images == "img-src 'self' data: https://lh3.googleusercontent.com"
