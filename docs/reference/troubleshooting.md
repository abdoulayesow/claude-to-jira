# Troubleshooting

## Common Errors

### Authentication Errors

| Error | Cause | Fix |
|-------|-------|-----|
| `401 Unauthorized` from Jira | Invalid or expired API token | Regenerate token at [Atlassian API Tokens](https://id.atlassian.com/manage-profile/security/api-tokens) and update `.env` |
| `401` from Anthropic | Invalid API key | Check `ANTHROPIC_API_KEY` in `.env` |
| `403 Forbidden` from Jira | Insufficient permissions | Ensure your Jira account has project admin or write access |

### Issue Creation Errors

| Error | Cause | Fix |
|-------|-------|-----|
| `400 Bad Request` on issue creation | Issue type not available | Jira free tier may not have "Story" type -- the tool falls back to "Task" |
| `400` with "Field 'priority' ... not found" | Priority scheme mismatch | Check available priorities in your Jira project settings |
| Epic creation fails | Epic type disabled or renamed | Check Project Settings > Issue Types in Jira |

### JSON Parsing Errors

**Symptom:** `JSON parse error` in console output.

**Cause:** Claude occasionally wraps JSON in markdown fences or adds commentary.

**How the tool handles it:**
1. `ClaudeClient.generate_json()` strips markdown fences (` ```json ... ``` `)
2. Appends "Respond ONLY with valid JSON" to every prompt
3. If parsing still fails, the workflow stops and reports a failure

**Manual fix:** Run it again. If it keeps happening, try `CLAUDE_MODEL=claude-opus-5-6`.

### Windows Encoding Issues (cp1252)

**Symptom:** `UnicodeEncodeError: 'charmap' codec can't encode character` on Windows.

**Cause:** Windows terminal uses cp1252 encoding by default, which cannot render emoji characters.

**Fix:** This was resolved in v0.1.1 by removing all emoji from console output. If you see this error in custom code, avoid emoji in `console.print()` calls.

**Alternative:** Set your terminal to UTF-8:
```cmd
chcp 65001
```

### Connection Issues

| Error | Cause | Fix |
|-------|-------|-----|
| `ConnectionError` / timeout | Network issue or wrong URL | Verify `JIRA_BASE_URL` and internet connection |
| Claude is slow | The model thinks before it answers | Use `claude-haiku-5-5` for speed |
| `404` from Anthropic, or "model check failed" | The model was retired | Choose a current one in `src/config.py` or `CLAUDE_MODEL` |
| "The dashboard did not start" | Login settings are missing or unsafe | See [Hosting](../guides/hosting.md) |
| `SSLError` | Corporate proxy or firewall | Configure proxy in environment or use `REQUESTS_CA_BUNDLE` |

### Import Errors

**Symptom:** `ModuleNotFoundError: No module named 'src'`

**Fix:** Always run from the project root directory:
```bash
python -m src.main
```

Do not `cd` into `src/` and run `python main.py` -- the package imports require the project root.

---

## Diagnostic Commands

```bash
# Test API connections
python -m src.main --test

# Check Python version (needs 3.10+)
python --version

# Verify dependencies
pip list | grep -E "anthropic|requests|rich|click|python-dotenv"

# Check Jira project setup
python scripts/setup_jira_project.py
```

---

## Getting Help

If you encounter issues not covered here:
1. Check the [Jira REST API v3 docs](https://developer.atlassian.com/cloud/jira/platform/rest/v3/)
2. Check the [Anthropic API docs](https://docs.anthropic.com/en/api)
3. Open an issue on the project repository
