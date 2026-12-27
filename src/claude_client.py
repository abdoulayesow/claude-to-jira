"""
Claude AI client: wraps the Anthropic Messages API for structured JSON generation.
"""
import json
import logging
import re
from typing import Any

from anthropic import Anthropic
from rich.console import Console

from . import config

logger = logging.getLogger(__name__)
console = Console()

# The model thinks before it answers, and thinking counts toward max_tokens.
MAX_TOKENS = 16_000
EFFORT = "medium"
TIMEOUT_SECONDS = 180.0
MAX_HISTORY = 20


class ClaudeAnswerError(Exception):
    """Claude replied, but the reply cannot be used (refused or cut off)."""


def trim_history(messages: list[dict[str, Any]], limit: int = MAX_HISTORY) -> list[dict[str, Any]]:
    """Keep the most recent messages, always starting at a user message.

    The API rejects a conversation that starts with an assistant message.
    Trim once, before a tool loop: thinking blocks become invalid if earlier
    messages change between two requests of the same loop.
    """
    recent = messages[-limit:]
    while recent and recent[0].get("role") != "user":
        recent = recent[1:]
    return recent


def parse_json(text: str) -> dict[str, Any] | None:
    """Parse a JSON object, with or without markdown fences around it."""
    cleaned = text.strip()
    cleaned = re.sub(r"^```\w*\s*\n?", "", cleaned)
    cleaned = re.sub(r"\n?```\s*$", "", cleaned)
    try:
        parsed = json.loads(cleaned.strip())
    except json.JSONDecodeError as e:
        console.print(f"[yellow]JSON parse error: {e}[/yellow]")
        return None
    return parsed if isinstance(parsed, dict) else None


def answer_text(message: Any) -> str:
    """Join the text blocks of a response. Thinking blocks are skipped."""
    return "".join(block.text for block in message.content if block.type == "text")


class ClaudeClient:
    """Anthropic Claude API client for agile content generation."""

    def __init__(self, model: str | None = None):
        self.client = Anthropic(
            api_key=config.ANTHROPIC_API_KEY or None,
            timeout=TIMEOUT_SECONDS,
            max_retries=1,
        )
        self.model = model or config.CLAUDE_MODEL
        self.system_prompt = config.get_system_prompt()

    def check_model(self) -> bool:
        """Check the API key and that the model still exists. Costs no tokens."""
        try:
            self.client.models.retrieve(self.model, timeout=10.0)
        except Exception as e:
            console.print(f"[red]Claude model check failed for {self.model}: {e}[/red]")
            logger.warning("Claude model check failed for %s: %s", self.model, e)
            return False
        return True

    def _create(
        self,
        messages: list[dict[str, Any]],
        system_prompt_suffix: str | None = None,
        model_override: str | None = None,
        tools: list[dict[str, Any]] | None = None,
    ) -> Any:
        """Call the API once. Raise ClaudeAnswerError if the answer is unusable."""
        system = self.system_prompt
        if system_prompt_suffix:
            system = f"{system}\n\n{system_prompt_suffix}"
        params: dict[str, Any] = {
            "model": model_override or self.model,
            "max_tokens": MAX_TOKENS,
            "system": system,
            "messages": messages,
            "output_config": {"effort": EFFORT},
        }
        if tools:
            params["tools"] = tools
        message = self.client.messages.create(**params)
        logger.info(
            "Claude %s: %s input tokens, %s output tokens",
            params["model"], message.usage.input_tokens, message.usage.output_tokens,
        )
        if message.stop_reason == "refusal":
            raise ClaudeAnswerError("Claude declined this request.")
        if message.stop_reason == "max_tokens":
            raise ClaudeAnswerError(f"The answer was cut off at {MAX_TOKENS} tokens.")
        return message

    def chat(
        self,
        messages: list[dict[str, Any]],
        system_prompt_suffix: str | None = None,
        model_override: str | None = None,
    ) -> str | None:
        """Send a conversation and return the text of the answer, or None on failure."""
        try:
            message = self._create(trim_history(messages), system_prompt_suffix, model_override)
        except Exception as e:
            console.print(f"[red]Claude API error: {e}[/red]")
            logger.exception("Claude API call failed")
            return None
        return answer_text(message) or None

    def chat_with_tools(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        system_prompt_suffix: str | None = None,
        model_override: str | None = None,
    ) -> Any | None:
        """Send a conversation with tools and return the raw message, or None on failure.

        The messages are sent unchanged: the caller trims the history before its loop.
        """
        try:
            return self._create(messages, system_prompt_suffix, model_override, tools)
        except Exception as e:
            console.print(f"[red]Claude API error: {e}[/red]")
            logger.exception("Claude API call with tools failed")
            return None

    def generate_json(self, prompt: str) -> dict[str, Any] | None:
        """Generate and parse a JSON object."""
        text = self.chat([{
            "role": "user",
            "content": prompt
            + "\n\nRespond ONLY with valid JSON. No markdown backticks, no explanation, no preamble.",
        }])
        return parse_json(text) if text else None
