"""Tests for the Claude client: JSON parsing, history and unusable answers."""
from types import SimpleNamespace

import pytest

from src.claude_client import parse_json, trim_history

from .conftest import message, text_block


@pytest.mark.parametrize("text", [
    '{"key": "value"}',
    '```json\n{"key": "value"}\n```',
    '```json{"key": "value"}```',
    '```\n{"key": "value"}\n```',
    '```json\n{"key": "value"}\n```  ',
    '  \n  {"key": "value"}  \n  ',
])
def test_json_with_or_without_fences(text):
    assert parse_json(text) == {"key": "value"}


@pytest.mark.parametrize("text", ["not json", '["a list"]', '{"cut": '])
def test_unusable_json_returns_none(text):
    assert parse_json(text) is None


def test_long_history_starts_with_a_user_message():
    """Regression: chats failed after 20 messages, because the history started with an answer."""
    history = [{"role": "user" if i % 2 == 0 else "assistant", "content": str(i)} for i in range(21)]
    trimmed = trim_history(history)
    assert trimmed[0]["role"] == "user"
    assert trimmed[-1]["content"] == "20"
    assert len(trimmed) <= 20


def test_thinking_blocks_are_skipped(claude):
    thinking = SimpleNamespace(type="thinking", thinking="", signature="x")
    claude.client.messages.create.return_value = message(thinking, text_block('{"ok": true}'))
    assert claude.generate_json("test") == {"ok": True}


def test_request_has_no_removed_parameter(claude):
    claude.client.messages.create.return_value = message(text_block("{}"))
    claude.generate_json("test")
    sent = claude.client.messages.create.call_args.kwargs
    assert set(sent) == {"model", "max_tokens", "system", "messages", "output_config"}


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
def test_refused_or_cut_off_answer_is_a_failure(claude, stop_reason):
    claude.client.messages.create.return_value = message(text_block('{"ok": true}'), stop_reason=stop_reason)
    assert claude.generate_json("test") is None


def test_model_check_uses_the_free_lookup(claude):
    assert claude.check_model() is True
    claude.client.messages.create.assert_not_called()
    claude.client.models.retrieve.side_effect = RuntimeError("404")
    assert claude.check_model() is False
