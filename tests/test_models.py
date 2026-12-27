"""Guard against retired or invented Claude model names."""
import re
from pathlib import Path

import pytest

from src import config
from src.claude_client import ClaudeClient

ROOT = Path(__file__).parent.parent

# Active models that this project may name, checked on 2026-12-27 against Anthropic's list.
# The test cannot know about later retirements: run the integration test below for that.
ACTIVE_MODELS = {"claude-sonnet-5-6", "claude-haiku-5-5", "claude-opus-5-6"}

MODEL_NAME = re.compile(r"claude-(?:\d|sonnet|opus|haiku|fable|instant)[a-z0-9.-]*[a-z0-9]")
SKIPPED_FOLDERS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache"}


def _project_files():
    for path in ROOT.rglob("*"):
        parts = path.relative_to(ROOT).parts
        if (
            path.is_file()
            and not SKIPPED_FOLDERS.intersection(parts)
            and path.suffix in {".py", ".js", ".html", ".md", ".toml", ".yaml", ".yml", ".json", ".example"}
            and path.name not in {"test_models.py", "CHANGELOG.md"}
        ):
            yield path


def test_offered_models_are_active():
    assert config.DEFAULT_MODEL in config.MODELS
    assert set(config.MODELS) <= ACTIVE_MODELS


def test_no_retired_model_name_in_code_page_or_docs():
    wrong = {
        f"{path.relative_to(ROOT)}: {name}"
        for path in _project_files()
        for name in MODEL_NAME.findall(path.read_text(encoding="utf-8"))
        if name not in ACTIVE_MODELS
    }
    assert not wrong


def test_the_guard_recognises_the_old_names():
    for name in ("claude-sonnet-4-20250514", "claude-sonnet-4-6-20250514", "claude-3-5-haiku-20241022"):
        assert MODEL_NAME.findall(f'model="{name}"') == [name]
        assert name not in ACTIVE_MODELS


@pytest.mark.integration
@pytest.mark.parametrize("model", sorted(config.MODELS))
def test_anthropic_still_serves_the_model(model, monkeypatch):
    """Ask Anthropic. Needs a real key in the environment; costs no tokens."""
    import os
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", os.environ.get("ANTHROPIC_API_KEY", ""))
    assert ClaudeClient(model).check_model()
