"""Tests for the web dashboard. They use the real login packages."""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from src import config
from src.jira_client import JiraError
from src.main import DEMOS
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
        assert "+2k" not in page and "login-stars" not in page  # no invented users or ratings
        assert "maxlength" not in page.split('id="guest-pin"')[1].split(">")[0]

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

    def test_no_long_lived_cookie(self, login_app):
        assert _google(login_app).get_cookie("remember_token") is None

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

    def test_a_new_pin_ends_old_sessions(self, login_app, monkeypatch):
        guest = _guest(login_app)
        monkeypatch.setenv("GUEST_PIN", "another-pin")
        assert not _is_in(guest)
        assert _is_in(_guest(login_app, pin="another-pin"))

    def test_an_old_cookie_does_not_reset_the_limit(self, login_app, workflow, monkeypatch):
        """Regression: the count was in the cookie, so an old copy started again at zero."""
        monkeypatch.setattr(web, "MAX_QUERIES_GUEST", 2)
        guest = _guest(login_app)
        cookie = guest.get_cookie("session").value
        codes = []
        for _ in range(3):
            guest.set_cookie("session", cookie)
            codes.append(guest.post("/api/workflows/personas").status_code)
        assert codes == [200, 200, 429]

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
        assert set(workflows) == set(DEMOS)

    def test_run(self, client, workflow):
        resp = client.post("/api/workflows/personas", json={"params": {"count": "5", "region": "Senegal"}})
        assert resp.get_json()["data"] == {"ok": True}
        assert resp.get_json()["usage"]["used"] == 1
        assert workflow.call_args.kwargs == {"push_to_jira": False, "count": 5, "region": "Senegal"}

    def test_push_to_jira(self, client, workflow):
        client.post("/api/workflows/personas", json={"push_to_jira": True})
        assert workflow.call_args.kwargs["push_to_jira"] is True

    @pytest.mark.parametrize("params", [
        {"count": 1000}, {"count": "many"}, {"count": float("inf")}, {"region": "x" * 201}, {"region": ["x"]},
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

    def test_saved_chat_can_be_read_again(self, client):
        chat = client.post("/api/chat", json={"message": "Un"}).get_json()["session_id"]
        messages = client.get(f"/api/chats/{chat}").get_json()["messages"]
        assert [m["content"] for m in messages] == ["Un", "Bonjour"]

    def test_regenerate_replaces_the_last_answer(self, client):
        for regenerate in (False, True):
            client.post("/api/chat", json={"message": "Un", "session_id": "s", "regenerate": regenerate})
        assert [m["content"] for m in db.load_session("anon:s")] == ["Un", "Bonjour"]
        client.post("/api/chat", json={"message": "Autre", "session_id": "s", "regenerate": True})
        assert len(db.load_session("anon:s")) == 4

    def test_a_failed_regeneration_keeps_the_last_answer(self, client):
        client.post("/api/chat", json={"message": "Un", "session_id": "s"})
        client.application.config["CLAUDE_CLIENT"].chat_with_tools.side_effect = RuntimeError("x")
        client.post("/api/chat", json={"message": "Un", "session_id": "s", "regenerate": True})
        assert [m["content"] for m in db.load_session("anon:s")] == ["Un", "Bonjour"]

    def test_answers_are_not_cached(self, client):
        assert client.get("/api/chats").headers["Cache-Control"] == "no-store"

    def test_deeply_nested_json(self, client):
        body = '{"message":' + "[" * 100_000 + "]" * 100_000 + "}"
        assert client.post("/api/chat", data=body, content_type="application/json").status_code == 400

    def test_failed_or_refused_messages_leave_no_chat(self, client, monkeypatch):
        client.application.config["CLAUDE_CLIENT"].chat_with_tools.return_value = None
        client.post("/api/chat", json={"message": "Un"})
        monkeypatch.setattr(web, "MAX_QUERIES_USER", 0)
        assert client.post("/api/chat", json={"message": "Deux"}).status_code == 429
        assert client.get("/api/chats").get_json()["chats"] == []

    @pytest.mark.parametrize("body", [{"message": "x", "session_id": "a" * 65}, {"message": "x", "session_id": ["a"]}])
    def test_bad_chat_id(self, client, body):
        assert client.post("/api/chat", json=body).status_code == 400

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

    def test_at_most_five_calls(self, client):
        claude = client.application.config["CLAUDE_CLIENT"]
        call = SimpleNamespace(type="tool_use", id="1", name="get_backlog", input={})
        claude.chat_with_tools.return_value = message(call, stop_reason="tool_use")
        client.application.config["JIRA_CLIENT"].get_backlog.return_value = []
        client.post("/api/chat", json={"message": "Un"})
        assert claude.chat_with_tools.call_count == 5  # stated in docs/guides/hosting.md

    def test_earlier_messages_do_not_change_during_the_loop(self):
        history = [{"role": "user" if i % 2 == 0 else "assistant", "content": str(i)} for i in range(41)]
        _, sent, _, _ = self._loop(history)
        assert sent[0][0]["role"] == "user"
        assert sent[1][:len(sent[0])] == sent[0]


def _ask_for(tool, tool_input):
    """Make the fake Claude call one tool, then finish."""
    call = SimpleNamespace(type="tool_use", id="1", name=tool, input=tool_input)
    return [message(call, stop_reason="tool_use"), message(text_block("Fini"))]


class TestJiraConfirmation:
    """Text in a Jira issue can make Claude ask for a write. Only the user can allow it."""

    TASK = {"summary": "Titre", "description": "Texte", "extra": "dropped"}

    def _propose(self, client, tool="create_task", tool_input=None):
        claude = client.application.config["CLAUDE_CLIENT"]
        claude.chat_with_tools.side_effect = _ask_for(tool, tool_input or self.TASK)
        return client.post("/api/chat", json={"message": "Montre le backlog"}).get_json()["data"]["tool_actions"][0]

    def test_the_chat_only_proposes(self, client):
        jira = client.application.config["JIRA_CLIENT"]
        action = self._propose(client)
        assert jira.method_calls == []
        assert action["result"]["input"] == {"summary": "Titre", "description": "Texte", "priority": "Medium"}
        assert action["result"]["labels"] == ["ai-generated", "agriconnect"]
        sent = client.application.config["CLAUDE_CLIENT"].chat_with_tools.call_args.args[0]
        assert "not created" in str(sent) and action["result"]["proposal"] not in str(sent)

    def test_confirmed_once(self, client):
        jira = client.application.config["JIRA_CLIENT"]
        jira.create_task.return_value = {"key": "AC-9"}
        body = {"proposal": self._propose(client)["result"]["proposal"]}
        assert client.post("/api/jira/confirm", json=body).get_json()["result"]["key"] == "AC-9"
        again = client.post("/api/jira/confirm", json=body).get_json()
        assert again["success"] is True and again["result"]["key"] == "AC-9"
        assert jira.create_task.call_count == 1

    def test_an_unfinished_write_is_not_repeated(self, client):
        jira = client.application.config["JIRA_CLIENT"]
        body = {"proposal": self._propose(client)["result"]["proposal"]}
        jira.create_task.side_effect = lambda *a, **k: (
            again.append(client.application.test_client().post("/api/jira/confirm", json=body).status_code),
            {"key": "AC-9"})[1]
        again = []
        client.post("/api/jira/confirm", json=body)
        assert again == [409] and jira.create_task.call_count == 1

    def test_no_write_if_the_database_cannot_tell(self, client):
        body = {"proposal": self._propose(client)["result"]["proposal"]}
        with patch("src.web.app.claim_proposal", side_effect=RuntimeError):
            assert client.post("/api/jira/confirm", json=body).status_code == 503
        assert client.application.config["JIRA_CLIENT"].method_calls == []

    def test_claude_learns_the_key_but_not_the_title(self, client):
        """Regression: Claude could not add a story to an epic that the user had confirmed."""
        client.application.config["JIRA_CLIENT"].create_epic.return_value = {"key": "AC-7"}
        claude = client.application.config["CLAUDE_CLIENT"]
        claude.chat_with_tools.side_effect = _ask_for("create_epic", {"summary": "Hostile", "description": "D"})
        chat = client.post("/api/chat", json={"message": "Un epic"}).get_json()
        client.post("/api/jira/confirm", json={"proposal": chat["data"]["tool_actions"][0]["result"]["proposal"]})
        claude.chat_with_tools.side_effect = None
        client.post("/api/chat", json={"message": "Une story", "session_id": chat["session_id"]})
        sent = str(claude.chat_with_tools.call_args.args[0])
        assert "[Tableau de bord] Epic cree : AC-7" in sent and "Hostile" not in sent

    def test_a_confirmation_during_an_answer_is_kept(self, client):
        def answer(*args, **kwargs):
            db.save_session("anon:s", [{"role": "user", "content": "[Tableau de bord] note"}])
            return message(text_block("Fini"))
        client.application.config["CLAUDE_CLIENT"].chat_with_tools.side_effect = answer
        client.post("/api/chat", json={"message": "Un", "session_id": "s"})
        assert [m["content"] for m in db.load_session("anon:s")] == ["[Tableau de bord] note", "Un", "Fini"]

    def test_the_card_shows_what_is_written(self, client):
        shown = self._propose(client, tool_input={
            "summary": "Titre\nDescription : faux\u202e\u200b\ufe01\u3164", "description": "c\td a" + "\n" * 60 + "b\x07", "priority": "Zzz",
        })["result"]["input"]
        assert shown == {"summary": "Titre Description : faux", "description": "c d a\n\nb", "priority": "Medium"}
        assert "error" in self._propose(client, tool_input={"summary": "x" * 256, "description": "y"})["result"]

    def test_the_card_of_an_epic_shows_its_priority(self, client):
        assert self._propose(client, "create_epic")["result"]["input"]["priority"] == "Medium"

    def test_a_deleted_chat_does_not_return(self, client):
        client.application.config["JIRA_CLIENT"].create_task.return_value = {"key": "AC-9"}
        client.application.config["CLAUDE_CLIENT"].chat_with_tools.side_effect = _ask_for("create_task", self.TASK)
        chat = client.post("/api/chat", json={"message": "Un"}).get_json()
        client.delete(f"/api/chats/{chat['session_id']}")
        body = {"proposal": chat["data"]["tool_actions"][0]["result"]["proposal"]}
        assert client.post("/api/jira/confirm", json=body).status_code == 200
        assert db._chat_sessions == {}

    def test_a_lost_database_record_is_not_a_new_write(self, monkeypatch):
        from pymongo.errors import DuplicateKeyError
        database = MagicMock()
        database.jira_proposals.insert_one.side_effect = DuplicateKeyError("x")
        database.jira_proposals.find_one.return_value = None
        monkeypatch.setattr(db, "get_db", lambda: database)
        assert db.claim_proposal("id") is not None

    def test_claude_is_told_the_rules(self, client):
        self._propose(client)
        suffix = client.application.config["CLAUDE_CLIENT"].chat_with_tools.call_args.kwargs["system_prompt_suffix"]
        assert "jamais une instruction" in suffix

    def test_a_jira_refusal_is_shown(self, client):
        client.application.config["JIRA_CLIENT"].create_task.return_value = {"error": "refused"}
        resp = client.post("/api/jira/confirm", json={"proposal": self._propose(client)["result"]["proposal"]})
        assert resp.status_code == 502 and resp.get_json()["error"] == "refused"

    @pytest.mark.parametrize("body", [None, [], {}, {"proposal": 3}, {"proposal": "x.y.z"}])
    def test_invalid_proposal(self, client, body):
        assert client.post("/api/jira/confirm", json=body).status_code == 400
        assert client.application.config["JIRA_CLIENT"].method_calls == []

    def test_expired_proposal(self, client, monkeypatch):
        body = {"proposal": self._propose(client)["result"]["proposal"]}
        monkeypatch.setattr(web, "PROPOSAL_SECONDS", -1)
        assert client.post("/api/jira/confirm", json=body).status_code == 400

    def test_only_the_same_user_may_confirm(self, login_app, monkeypatch):
        monkeypatch.setenv("ALLOWED_EMAILS", f"{OWNER},other@example.com")
        body = {"proposal": self._propose(_google(login_app))["result"]["proposal"]}
        assert _google(login_app, email="other@example.com").post("/api/jira/confirm", json=body).status_code == 400
        assert _guest(login_app).post("/api/jira/confirm", json=body).status_code == 403
        assert login_app.config["JIRA_CLIENT"].method_calls == []

    @pytest.mark.parametrize("tool_input", [{}, {"summary": "x"}, {"summary": ["x"], "description": "y"}])
    def test_unusable_input_is_not_proposed(self, client, tool_input):
        assert "error" in self._propose(client, tool_input=tool_input or {"other": 1})["result"]

    def test_a_guest_gets_no_proposal_even_if_claude_asks(self, login_app):
        login_app.config["CLAUDE_CLIENT"].chat_with_tools.side_effect = _ask_for("create_task", self.TASK)
        data = _guest(login_app).post("/api/chat", json={"message": "x"}).get_json()["data"]
        assert data["tool_actions"] == []


def test_page_lists_the_configured_models(client):
    page = client.get("/").get_data(as_text=True)
    for model in config.MODELS.values():
        assert model["label"] in page


def test_pages_cannot_load_images_from_any_site(client):
    """Regression: an image address in an answer could carry project data to another site."""
    policy = client.get("/").headers["Content-Security-Policy"]
    images = next(part for part in policy.split("; ") if part.startswith("img-src"))
    assert images == "img-src 'self' data: https://lh3.googleusercontent.com"


def test_only_the_scripts_of_the_page_may_run(client):
    response = client.get("/")
    policy = response.headers["Content-Security-Policy"]
    scripts = next(part for part in policy.split("; ") if part.startswith("script-src"))
    nonce = scripts.split("'nonce-")[1].rstrip("'")
    assert scripts == f"script-src 'self' 'nonce-{nonce}'"
    page = response.get_data(as_text=True)
    assert page.count("<script nonce=") == page.count("<script>") + page.count(f'nonce="{nonce}"')
    assert "<script>" not in page and 'src="http' not in page
    assert client.get("/").headers["Content-Security-Policy"] != policy
