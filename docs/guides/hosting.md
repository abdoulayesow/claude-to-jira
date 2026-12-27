# Hosting

> No hosted version is online. `render.yaml`, `vercel.json` and `api/` are the original deployment files. They have not been tried since the changes in version 0.5.0.

A hosted dashboard spends your Claude credit and shows your Jira backlog to everyone who can sign in, guests included.

## Required settings

The app refuses to start if one of these is missing or unsafe.

| Setting | Rule |
|---------|------|
| `SECRET_KEY` | Random, at least 16 characters: `python -c "import secrets; print(secrets.token_urlsafe(32))"` |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | For Google login. Redirect address: `https://your-domain/auth/callback` |
| `ALLOWED_EMAILS` | Required with Google login, separated by commas. Removing an email ends its access |
| `GUEST_PIN` | For guest access, at least 6 characters |

Set Google login, a guest PIN, or both.

## Who can do what

| | Google user | Guest |
|---|---|---|
| Run workflows and chat | Yes | Yes |
| Read the Jira project | Yes | Yes |
| Write to Jira | Yes | No |

## Limits

| Setting | Default | Covers |
|---------|---------|--------|
| `MAX_QUERIES_GUEST` | 20 | One guest session |
| `MAX_QUERIES_USER` | 100 | One user session |
| `MAX_QUERIES_PER_DAY` | 200 | The whole site, per UTC day |

- A session limit restarts when someone signs in again. The daily limit does not.
- One chat message can cause up to five Claude calls, and counts once.
- Without `MONGODB_URI`, the daily count is kept in memory for each server process and restarts with it.
- PIN attempts are limited to five per minute, also per process.
- Set a spending limit in the Anthropic Console as well.

## Stored data

With `MONGODB_URI`, the database `a2ic` keeps names, emails, sign-in dates and conversations until you delete them. Nothing is deleted automatically.
