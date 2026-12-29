# Workflow Modules

Claude to Jira includes 6 workflow modules, each orchestrating Claude AI generation and optional Jira integration.

All workflows follow the same interface: `run(claude, jira, push_to_jira) -> dict | None`. Region, theme, version, sprint and the number of items can be chosen in the dashboard only; the command line uses the defaults.

---

## 1. Personas

**Module:** `src/workflows/personas.py`
**CLI:** `python -m src.main --demo personas`

Generates 3 contextualized user personas for AgriConnect Guinea:
- Agriculteur de riz (region Kindia)
- Restauratrice (Conakry)
- Transporteur logistique (route Kindia-Conakry)

**Output format:**
```json
{
  "personas": [
    {
      "name": "...",
      "role": "...",
      "age": 45,
      "location": "...",
      "device": "...",
      "literacy_level": "...",
      "tech_comfort": "...",
      "goals": ["..."],
      "pain_points": ["..."],
      "quote_fr": "...",
      "barriers": ["..."]
    }
  ]
}
```

**Jira push:** Creates a single Task with all personas formatted as markdown.

**Customization:** Edit the `PROMPT` constant to change persona archetypes or add more personas.

---

## 2. RICE Scoring

**Module:** `src/workflows/rice_scoring.py`
**CLI:** `python -m src.main --demo rice`

Generates a RICE prioritization matrix for 6-8 AgriConnect features, including a North Star Metric.

RICE formula: `(Reach x Impact x Confidence) / Effort`

**Output format:**
```json
{
  "north_star_metric": "...",
  "north_star_description": "...",
  "features": [
    {
      "name": "...",
      "reach": 5000,
      "impact": 2,
      "confidence": 0.8,
      "effort": 3,
      "rice_score": 2666.67,
      "rationale": "..."
    }
  ]
}
```

**Display:** Rich table sorted by RICE score (descending), plus a North Star panel.

**Jira push:** Creates a Task with the full scoring matrix.

**Note:** The code always computes `rice_score` itself and ignores the value from Claude. If a number is missing or unusable, the score is "?" and the feature comes last. The other numbers are Claude's estimates.

---

## 3. User Stories

**Module:** `src/workflows/user_stories.py`
**CLI:** `python -m src.main --demo stories --push-to-jira`

Generates 1 Epic + 5 User Stories for "Mise en vente de produits par agriculteurs" with acceptance criteria in Given/When/Then format.

**Output format:**
```json
{
  "epic": {
    "summary": "...",
    "description": "..."
  },
  "stories": [
    {
      "summary": "...",
      "user_story": "As a [persona], I want ..., So that ...",
      "acceptance_criteria": ["Given ..., When ..., Then ..."],
      "story_points": 5,
      "priority": "High"
    }
  ]
}
```

**Jira push sequence:**
1. Create Epic first
2. Create each Story as a child of the Epic (with 0.5s delay between)
3. If the Epic is not created, the stories are not sent. If Jira stops answering, the rest is not sent. Created and missing issues are listed

**Display:** Individual panels for each story + summary table with points/priority.

Story points are written to Jira only if `JIRA_STORY_POINTS_FIELD` is set.

---

## 4. Backlog Review

**Module:** `src/workflows/backlog_review.py`
**CLI:** `python -m src.main --demo backlog-review`

Reads your existing Jira backlog and sends it to Claude for AI-powered analysis. This is a **read-only** workflow -- it never modifies Jira.

**Process:**
1. Fetches the 50 newest issues, whatever their status, via `get_backlog()`
2. Formats issues as text context
3. Sends to Claude for analysis

**Output format:**
```json
{
  "health_score": 7,
  "health_label": "Bon",
  "summary": "...",
  "strengths": ["..."],
  "improvements": [{"issue": "...", "recommendation": "...", "priority": "High"}],
  "missing_stories": [{"summary": "...", "rationale": "..."}],
  "sprint_recommendation": {
    "sprint_goal": "...",
    "suggested_issues": ["AC-1", "AC-2"],
    "capacity_warning": "..."
  }
}
```

**Note:** Requires existing issues in Jira; an empty backlog is reported as such. Run `--demo stories --push-to-jira` first for best results.

**Customization:** The prompt template uses `{{` / `}}` for JSON braces (f-string escaping).

---

## 5. Release Notes

**Module:** `src/workflows/release_notes.py`
**CLI:** `python -m src.main --demo release-notes`

Takes a hardcoded technical changelog (AgriConnect v0.2.0) and generates release notes adapted for 3 different audiences:

| Audience | Tone | Focus |
|----------|------|-------|
| Agriculteurs | Simple French, warm | Practical benefits |
| Stakeholders | Business language | Impact, KPIs, ROI |
| Support | Technical detail | Breaking changes, known issues |

**Jira push:** Creates a single Task with all 3 versions combined.

**Customization:** Replace the `CHANGELOG` constant with your own changelog. The prompt uses `{{` / `}}` for JSON braces (f-string escaping).

---

## 6. Retro Assistant

**Module:** `src/workflows/retro.py`
**CLI:** `python -m src.main --demo retro`

Generates a 4L retrospective template (Liked, Learned, Lacked, Longed For) with:
- Culturally adapted icebreaker (West African context)
- 3-5 items per 4L section with team role attribution
- Discussion topics with time estimates
- Concrete action items with owners and deadlines

**Context:** Sprint 3, distributed team across Conakry/Abidjan/Dakar.

**Display:** Colored panels per section + discussion/action tables.

**Jira push:** Creates a Task with the full retrospective formatted as markdown.

---

## Running All Demos

Use the interactive menu (`python -m src.main`) and select option 7 to run all demos in sequence, or run them individually from the CLI.

## Adding a New Workflow

See [Contributing Guide](../development/contributing.md) for step-by-step instructions on adding a new workflow module.
