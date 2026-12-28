# CLAUDE.md

Python tool that drafts agile documents with Claude and, on request, writes them to Jira Cloud. Command line and Flask dashboard. Prompts and the web page are in French.

## Commands

```bash
python -m src.main                    # menu
python -m src.main --demo personas    # one workflow
python -m src.main --web              # dashboard on this computer
pytest -m "not integration"
ruff check .
```

## Rules

- **Models:** name them only in `src/config.py`. Before changing one, check Anthropic's deprecation page and update `tests/test_models.py`.
- **Thinking blocks:** in a tool loop, send `response.content` back unchanged and never edit earlier messages.
- **Jira writes:** never without the user's request. In the chat, Claude only proposes and the user confirms. Guests never write.
- **Jira failures:** raise or report them. They must not look like an empty result or a success.
- **Login:** `create_app()` stays closed by default. Only `--web` may pass `require_login=False`.
- **Cost:** each route that calls Claude goes through `_take_query()`.
- **Jira text:** descriptions use Atlassian Document Format, through `JiraClient._text_to_adf()`.
- Never commit `.env`, keys, or a real Jira site name.

A new workflow is a module with `run(claude, jira, push_to_jira=False, **params)`: see `docs/development/contributing.md`.
