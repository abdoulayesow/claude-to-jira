"""Shared fixtures. No test in this folder uses the network, except those marked integration."""
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src import config
from src.claude_client import ClaudeClient
from src.web import db
from src.web.auth import User

LOGIN_VARS = [
    "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "ALLOWED_EMAILS", "GUEST_PIN", "SECRET_KEY", "MONGODB_URI",
]


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    """Start each test without login settings, stored data or real credentials."""
    for name in LOGIN_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(config, "CLAUDE_MODEL", config.DEFAULT_MODEL)
    monkeypatch.setattr(config, "JIRA_EMAIL", "you@example.com")
    monkeypatch.setattr(config, "JIRA_API_TOKEN", "test-token")
    monkeypatch.setattr(config, "JIRA_BASE_URL", "https://your-site.atlassian.net")
    monkeypatch.setattr(config, "JIRA_PROJECT_KEY", "AC")
    db.get_db.cache_clear()
    for store in (db._chat_sessions, db._chat_metadata, db._users, db._daily_usage, db._proposals, User._store):
        store.clear()


def text_block(text):
    """Build a text block like the SDK returns."""
    return SimpleNamespace(type="text", text=text)


def message(*blocks, stop_reason="end_turn"):
    """Build a response like the SDK returns."""
    return SimpleNamespace(
        content=list(blocks), stop_reason=stop_reason,
        usage=SimpleNamespace(input_tokens=1, output_tokens=1),
    )


@pytest.fixture
def claude():
    """A real ClaudeClient whose connection to Anthropic is replaced by a fake."""
    client = ClaudeClient()
    client.client = MagicMock()
    return client
