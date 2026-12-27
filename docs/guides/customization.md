# Customizing for Your Project

## Quick Swap

Every request includes one context file: `prompts/agriconnect_context.md`. The six workflow prompts also name the sample project, so change both.

To adapt for your own project:

1. Copy the template:
   ```bash
   cp prompts/agriconnect_context.md prompts/my_project_context.md
   ```

2. Edit it with your project details (vision, team, stack, personas, constraints)

3. Update `src/config.py` to point to your new context file:
   ```python
   _context_path = _project_root / "prompts" / "my_project_context.md"
   ```

4. Update `.env` with your Jira project key:
   ```
   JIRA_PROJECT_KEY=YOUR_KEY
   ```

5. Edit the `PROMPT` text in each file of `src/workflows/`. They name AgriConnect, its personas and its features. The release notes workflow also has a sample `CHANGELOG` to replace.

6. Change the `agriconnect` label in `src/jira_client.py`.

## What to Include in Your Context

The richer the context, the better the AI output. Include:

- **Product vision** — What problem are you solving?
- **User context** — Who are your users? What devices, literacy, connectivity?
- **Technical stack** — Languages, frameworks, constraints
- **Team structure** — Roles, locations, timezone considerations
- **Timeline** — Sprint length, MVP deadline
- **Key personas** — 2-3 detailed user profiles
- **Constraints** — Offline support? Multi-language? Accessibility?
- **Competition** — What alternatives exist?

## Adding New Workflows

1. Create `src/workflows/your_workflow.py`
2. Follow the pattern in `src/workflows/personas.py`
3. Register it in the `DEMOS` dict of `src/main.py`
4. Describe it and its parameters in `WORKFLOW_META` of `src/web/app.py`
