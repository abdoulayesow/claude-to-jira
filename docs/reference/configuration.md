# Configuration

Settings come from environment variables or a `.env` file in the project root. Copy `.env.example` to start. Git ignores `.env`.

| Variable | Description | Default |
|----------|-------------|---------|
| `ANTHROPIC_API_KEY` | [Anthropic API key](https://platform.claude.com/). Required | |
| `CLAUDE_MODEL` | Claude model | `claude-sonnet-5-6` |
| `JIRA_EMAIL` | Atlassian account email | |
| `JIRA_API_TOKEN` | [Jira API token](https://id.atlassian.com/manage-profile/security/api-tokens) | |
| `JIRA_BASE_URL` | Jira Cloud address, such as `https://your-site.atlassian.net` | |
| `JIRA_PROJECT_KEY` | Project to read and write | `AC` |
| `JIRA_STORY_POINTS_FIELD` | ID of the story points field, such as `customfield_10016`. It differs per site. Empty: points are not sent | |
| `PROJECT_NAME` | Used in the titles and the label of Jira issues | `AgriConnect` |
| `MONGODB_URI` | Stores chats, profiles and daily usage. Empty: kept in memory | |

The Jira settings are needed only for the backlog review, the interactive menu, `--test`, and writing to Jira. For login and limits, see [Hosting](../guides/hosting.md). `FLASK_DEBUG=true` turns on Flask's debug mode for `--web`; do not use it with real data.

## Models

`src/config.py` holds the only list of models. The web page reads it.

| Model | Use |
|-------|-----|
| `claude-sonnet-5-6` | Default |
| `claude-haiku-5-5` | Faster and cheaper |
| `claude-opus-5-6` | Not in the web menu; set `CLAUDE_MODEL` to use it. Anthropic requires 30-day data retention for it |

Requests set a thinking effort, so older models that do not accept that setting will fail. `python -m src.main --test` checks that the model still exists, at no cost.
