# Setup Guide

## Prerequisites

- Python 3.10+
- A Jira Cloud account (free tier works)
- An Anthropic API key

## Step 1: Jira Setup

### Create the AgriConnect Project

1. Go to your Jira instance (e.g., `https://your-site.atlassian.net`)
2. Click **Projects** → **Create project**
3. Choose **Scrum** template
4. Name: `AgriConnect Guinea` | Key: `AC`
5. Click **Create**

### Generate API Token

1. Go to: https://id.atlassian.com/manage-profile/security/api-tokens
2. Click **Create API token**
3. Label: `claude-to-jira`
4. **Copy the token immediately** (you can't see it again)

## Step 2: Anthropic API Key

1. Go to: https://console.anthropic.com/
2. Sign in or create account
3. Navigate to **API Keys**
4. Create key, label `AgriConnect`
5. Copy and save securely

## Step 3: Configure

```bash
cp .env.example .env
```

Edit `.env` with your credentials:
```
JIRA_EMAIL=your-email@example.com
JIRA_API_TOKEN=your-token-here
JIRA_BASE_URL=https://your-site.atlassian.net
JIRA_PROJECT_KEY=AC
ANTHROPIC_API_KEY=sk-ant-...
```

## Step 4: Install & Run

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python -m src.main --test  # Verify connections
python -m src.main         # Launch interactive menu
```

## Troubleshooting

| Issue | Fix |
|-------|-----|
| 401 Unauthorized | Check email + API token in .env |
| 400 on issue creation | Project may not have "Story" type → script falls back to "Task" |
| Claude is slow | The model thinks before it answers. For speed, set `CLAUDE_MODEL=claude-haiku-5-5` in `.env` |
| Import errors | Make sure you're running from project root: `python -m src.main` |
