"""
Configuration: environment variables, Claude models and project context.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env from project root
_project_root = Path(__file__).parent.parent
load_dotenv(_project_root / ".env")


# -- Jira Configuration --
JIRA_EMAIL: str = os.getenv("JIRA_EMAIL", "")
JIRA_API_TOKEN: str = os.getenv("JIRA_API_TOKEN", "")
JIRA_BASE_URL: str = os.getenv("JIRA_BASE_URL", "")
JIRA_PROJECT_KEY: str = os.getenv("JIRA_PROJECT_KEY", "AC")
# Differs per Jira site, for example customfield_10016. Empty: points are not sent.
JIRA_STORY_POINTS_FIELD: str = os.getenv("JIRA_STORY_POINTS_FIELD", "")

# -- Anthropic Configuration --
ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")

# The only list of models. The web page and the tests read it.
# Check it against https://platform.claude.com/docs/en/about-claude/model-deprecations
MODELS: dict[str, dict[str, str]] = {
    "claude-sonnet-5-6": {"label": "Sonnet 5.6", "description": "Par défaut, équilibré"},
    "claude-haiku-5-5": {"label": "Haiku 5.5", "description": "Plus rapide, moins cher"},
}
DEFAULT_MODEL = "claude-sonnet-5-6"
CLAUDE_MODEL: str = os.getenv("CLAUDE_MODEL") or DEFAULT_MODEL

# -- Project Context --
_context_path = _project_root / "prompts" / "agriconnect_context.md"


def get_project_context() -> str:
    """Load project context from markdown file."""
    if _context_path.exists():
        return _context_path.read_text(encoding="utf-8")
    return "No project context found. Create prompts/agriconnect_context.md"


def get_system_prompt() -> str:
    """Build the system prompt for Claude with full project context."""
    context = get_project_context()
    return f"""Tu es un expert Product Owner & Agile Coach spécialisé en produits 
digitaux pour l'Afrique de l'Ouest. Tu connais parfaitement le contexte guinéen, 
ivoirien et sénégalais.

{context}

Réponds toujours en français.

Règles:
- Toujours contextualiser pour la Guinée / Afrique de l'Ouest
- User stories en format: "En tant que [persona], je veux [capacité], afin de [bénéfice]"
- Critères d'acceptation en format Étant donné/Quand/Alors
- Story points en Fibonacci (1, 2, 3, 5, 8, 13)
- Penser offline-first, low bandwidth, low literacy
- Inclure considérations mobile money (Orange Money, MTN)
- Répondre UNIQUEMENT en JSON valide quand demandé
"""


def available_models() -> dict[str, dict[str, str]]:
    """Return the models offered in the web page, including the configured one."""
    if CLAUDE_MODEL in MODELS:
        return MODELS
    return {CLAUDE_MODEL: {"label": CLAUDE_MODEL, "description": "CLAUDE_MODEL"}, **MODELS}


def missing_jira_config() -> list[str]:
    """Return the names of the missing Jira variables."""
    missing = []
    if not JIRA_EMAIL:
        missing.append("JIRA_EMAIL")
    if not JIRA_API_TOKEN:
        missing.append("JIRA_API_TOKEN")
    if not JIRA_BASE_URL:
        missing.append("JIRA_BASE_URL")
    return missing


def validate_config(need_jira: bool = True) -> list[str]:
    """Return the names of the missing required variables."""
    missing = [] if ANTHROPIC_API_KEY else ["ANTHROPIC_API_KEY"]
    return missing + (missing_jira_config() if need_jira else [])
