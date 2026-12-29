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

4. Update `.env` with your Jira project key and the name used in Jira titles and labels:
   ```
   JIRA_PROJECT_KEY=YOUR_KEY
   PROJECT_NAME=Your project
   ```

5. Edit the `PROMPT` text in each file of `src/workflows/`. They name AgriConnect, its personas and its features. The release notes workflow also has a sample `CHANGELOG` to replace, and its three audiences include farmers.

   Keep the `[[...]]` marks: the dashboard fields, such as region and theme, go there. A workflow stops with an error if its mark is missing. Keep the JSON structure too, because the display uses it.

   Also change `DEFAULT_REGION` in `personas.py` and `DEFAULT_THEME` in `user_stories.py`. The command line and the dashboard both use them.

6. For the dashboard, edit the audience names in `src/web/static/app.js`, and the texts of the login page (`src/web/templates/login.html`).

Run `pytest -m "not integration"` at the end. A test that names the sample project may need your own names.

The answers stay in French. To change that, edit `get_system_prompt()` in `src/config.py`.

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
