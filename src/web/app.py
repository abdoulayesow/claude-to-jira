"""
Agile AI Companion -- Web Dashboard.

Flask application that wraps existing CLI workflows with a browser UI.
"""
import importlib
import json
import logging
import os
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlsplit

from flask import (
    Flask,
    Response,
    current_app,
    jsonify,
    make_response,
    render_template,
    request,
    session,
)
from flask_login import current_user

from .. import config
from ..claude_client import ClaudeClient, answer_text, trim_history
from ..jira_client import JiraClient, JiraError
from ..main import DEMOS
from .auth import init_auth, login_problems, maybe_login_required
from .db import (
    count_daily_query,
    delete_session,
    get_db,
    load_metadata,
    load_session,
    save_metadata,
    save_session,
)
from .jira_tools import execute_tool, get_tools

logger = logging.getLogger(__name__)

MAX_MESSAGE_LEN = 8000
MAX_TEXT_PARAM_LEN = 200
CHAT_TITLE_MAX_LEN = 120
MAX_TOOL_ITERATIONS = 5
_WRITE_TOOLS = {"create_epic", "create_story", "create_task", "add_comment"}
MAX_QUERIES_GUEST = int(os.environ.get("MAX_QUERIES_GUEST", "20"))
MAX_QUERIES_USER = int(os.environ.get("MAX_QUERIES_USER", "100"))
MAX_QUERIES_PER_DAY = int(os.environ.get("MAX_QUERIES_PER_DAY", "200"))

# Expert mode system prompt suffixes
EXPERT_MODE_PROMPTS: dict[str, str] = {
    "scrum-master": (
        "Tu es un Scrum Master certifie (PSM/CSM) avec un style de coaching direct. "
        "Adopte un ton assertif et methodique. Utilise le jargon Scrum naturellement "
        "(Sprint Goal, Definition of Done, Impediment). Concentre-toi sur: les ceremonies "
        "Scrum, le sprint planning, les retrospectives, la suppression des impediments, "
        "la facilitation d'equipe, les metriques agiles (velocity, burndown). "
        "Pose des questions de coaching puissantes plutot que de donner des reponses directes. "
        "Utilise des formats: checklists, timeboxes, et action items."
    ),
    "product-manager": (
        "Tu es un Product Manager senior avec un style strategique et data-driven. "
        "Adopte un ton structure et analytique. Utilise des frameworks produit "
        "(RICE, MoSCoW, Jobs-to-be-Done, Impact Mapping). Concentre-toi sur: la strategie "
        "produit, la priorisation, les roadmaps, la recherche utilisateur, la gestion des "
        "parties prenantes, les OKR, les metriques produit (NPS, retention, activation). "
        "Structure toujours tes reponses avec des titres, des tableaux et des metriques chiffrees. "
        "Termine par des recommandations actionnables avec priorite."
    ),
}

# Workflow metadata exposed via /api/workflows
WORKFLOW_META: dict[str, dict] = {
    "personas": {
        "title": "Personas",
        "description": "Generez des personas utilisateurs riches et contextualises pour les marches ouest-africains.",
        "number": "01",
        "supports_jira": True,
        "params": [
            {"key": "count", "label": "Nombre de personas", "type": "number", "default": 3, "min": 1, "max": 10},
            {"key": "region", "label": "Region", "type": "text", "default": "Guinea"},
        ],
    },
    "rice": {
        "title": "RICE Scoring",
        "description": "Priorisez des fonctionnalites avec les scores Reach, Impact, Confidence et Effort.",
        "number": "02",
        "supports_jira": True,
        "params": [
            {"key": "feature_count", "label": "Nombre de fonctionnalites", "type": "number", "default": 8, "min": 3, "max": 15},
        ],
    },
    "stories": {
        "title": "User Stories",
        "description": "Generez un Epic plus des User Stories avec criteres d'acceptation et poussez vers Jira.",
        "number": "03",
        "supports_jira": True,
        "params": [
            {"key": "epic_theme", "label": "Theme de l'Epic", "type": "text", "default": "Mise en vente de produits par agriculteurs"},
            {"key": "story_count", "label": "Nombre de stories", "type": "number", "default": 5, "min": 1, "max": 10},
        ],
    },
    "backlog-review": {
        "title": "Revue du Backlog",
        "description": "Lisez votre backlog Jira et obtenez un score de sante et des recommandations.",
        "number": "04",
        "supports_jira": False,
        "params": [],
    },
    "release-notes": {
        "title": "Notes de version",
        "description": "Transformez un changelog en trois versions adaptees par audience.",
        "number": "05",
        "supports_jira": True,
        "params": [
            {"key": "version", "label": "Version", "type": "text", "default": "v0.2.0"},
        ],
    },
    "retro": {
        "title": "Assistant Retro",
        "description": "Generez une retrospective 4L avec icebreaker, sujets de discussion et actions.",
        "number": "06",
        "supports_jira": True,
        "params": [
            {"key": "sprint_number", "label": "Numero de sprint", "type": "number", "default": 3, "min": 1, "max": 99},
        ],
    },
}

# ---------------------------------------------------------------------------
# Helpers (module-level, outside create_app)
# ---------------------------------------------------------------------------

def _get_user_id() -> str:
    """Return the current user's ID, or 'anon' if auth is disabled."""
    if _auth_enabled() and current_user.is_authenticated:
        return current_user.id
    return "anon"


def _auth_enabled() -> bool:
    """Return True if this app requires a login."""
    return bool(current_app.config.get("AUTH_ENABLED"))


def _is_guest() -> bool:
    """Return True for a guest, who may read Jira but never write to it."""
    return _auth_enabled() and getattr(current_user, "role", "guest") != "user"


def _session_key(session_id: str) -> str:
    """Build an ownership-scoped key for the chat session store."""
    return f"{_get_user_id()}:{session_id}"


def _get_usage_count() -> int:
    """Return the number of API queries used in this session."""
    return session.get("_usage_count", 0)


def _get_usage_limit() -> int:
    """Return the max queries allowed for the current user's role."""
    return MAX_QUERIES_GUEST if _is_guest() else MAX_QUERIES_USER


def _check_usage_limit() -> tuple[bool, dict]:
    """Check whether the user is within their usage limit.

    Returns:
        A tuple of (allowed, usage_dict) where allowed is True if
        the user has remaining queries.
    """
    used = _get_usage_count()
    limit = _get_usage_limit()
    remaining = max(0, limit - used)
    usage = {"used": used, "limit": limit, "remaining": remaining}
    return (used < limit, usage)


def _take_query() -> tuple | None:
    """Count one query. Return an error response if a limit is reached.

    Counted before the call, because a failed call can also cost money. The
    session limit is easy to reset by signing in again; the daily limit is not.
    """
    allowed, usage = _check_usage_limit()
    if not allowed or count_daily_query() > MAX_QUERIES_PER_DAY:
        return jsonify({"success": False, "error": "Limite atteinte", "usage": usage}), 429
    session["_usage_count"] = usage["used"] + 1
    return None


def _clean_params(name: str, raw: Any) -> dict[str, Any]:
    """Keep only the declared parameters of a workflow, within their limits.

    Raises:
        ValueError: if a parameter is unknown or has a value that is not allowed.
    """
    if not isinstance(raw, dict):
        raise ValueError("params doit etre un objet")
    specs = {spec["key"]: spec for spec in WORKFLOW_META[name]["params"]}
    clean: dict[str, Any] = {}
    for key, value in raw.items():
        spec = specs.get(key)
        if spec is None:
            raise ValueError(f"Parametre inconnu : {key}")
        if spec["type"] == "number":
            try:
                number = int(value)
            except (TypeError, ValueError):
                raise ValueError(f"{spec['label']} : nombre attendu") from None
            if not spec["min"] <= number <= spec["max"]:
                raise ValueError(f"{spec['label']} : entre {spec['min']} et {spec['max']}")
            clean[key] = number
        else:
            text = value.strip() if isinstance(value, str) else ""
            if not text or len(text) > MAX_TEXT_PARAM_LEN:
                raise ValueError(f"{spec['label']} : de 1 a {MAX_TEXT_PARAM_LEN} caracteres")
            clean[key] = text
    return clean


def _init_clients(app: Flask) -> None:
    """Create the Claude and Jira clients. A client that is not configured is None."""
    app.config["CLAUDE_CLIENT"] = ClaudeClient() if config.ANTHROPIC_API_KEY else None
    app.config["JIRA_CLIENT"] = None if config.missing_jira_config() else JiraClient()


# ---------------------------------------------------------------------------
# Tool-use loop helper
# ---------------------------------------------------------------------------

def _run_tool_loop(
    claude: ClaudeClient,
    jira: JiraClient,
    messages: list[dict],
    tools: list[dict],
    mode_suffix: str | None = None,
    model_override: str | None = None,
) -> tuple[str | None, list[dict]]:
    """Run Claude with tools in a loop until it produces a final text response.

    Returns:
        (response_text, tool_actions) where tool_actions is a list of
        {"tool": name, "result": result_dict} for the frontend to display.

    The history is trimmed once here and then only grows: Claude's thinking
    blocks must go back unchanged, and they are valid only if the messages
    before them have not changed.
    """
    messages = trim_history(messages)
    tool_actions: list[dict] = []

    for _ in range(MAX_TOOL_ITERATIONS):
        response = claude.chat_with_tools(
            messages, tools,
            system_prompt_suffix=mode_suffix,
            model_override=model_override,
        )
        if response is None:
            return None, tool_actions

        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason != "tool_use":
            return answer_text(response) or None, tool_actions

        # Execute each tool call and collect results
        allowed_names = {t["name"] for t in tools}
        tool_results: list[dict] = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            if block.name not in allowed_names:
                logger.warning("Unexpected tool name from Claude: %s", block.name)
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": json.dumps({"error": "Tool not permitted"}),
                    "is_error": True,
                })
                continue
            try:
                if block.name in _WRITE_TOOLS:
                    time.sleep(0.5)  # Rate limiting between Jira write calls
                result = execute_tool(block.name, block.input, jira)
                is_error = "error" in result
                tool_actions.append({
                    "tool": block.name,
                    "input": block.input,
                    "result": result,
                    "is_error": is_error,
                })
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": json.dumps(result),
                    "is_error": is_error,
                })
            except Exception as e:
                logger.exception("Tool execution error: %s", block.name)
                error_result = {"error": str(e)}
                tool_actions.append({
                    "tool": block.name,
                    "input": block.input,
                    "result": error_result,
                    "is_error": True,
                })
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": json.dumps(error_result),
                    "is_error": True,
                })

        messages.append({"role": "user", "content": tool_results})

    # Exhausted iterations — return whatever text we have
    return "Je n'ai pas pu terminer l'operation apres plusieurs tentatives.", tool_actions


# ---------------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------------

def create_app(require_login: bool = True) -> Flask:
    """Create and configure the Flask application.

    Args:
        require_login: Only the local `--web` command passes False. The app then
            answers requests for this computer only.

    Raises:
        RuntimeError: if a login is required but not fully configured.
    """
    if require_login:
        problems = login_problems()
        if problems:
            raise RuntimeError("The dashboard did not start. " + " ".join(problems))

    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
    )
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=2)
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_HTTPONLY"] = True

    if require_login:
        app.secret_key = os.environ["SECRET_KEY"]
        app.config["SESSION_COOKIE_SECURE"] = os.environ.get("FLASK_ENV") != "development"
        init_auth(app)
    else:
        app.secret_key = secrets.token_urlsafe(32)
        app.config["TRUSTED_HOSTS"] = ["localhost", "127.0.0.1"]

    @app.before_request
    def refuse_other_sites() -> tuple | None:
        """Stop another website from sending requests through the user's browser."""
        origin = request.headers.get("Origin")
        if request.method != "GET" and origin and urlsplit(origin).netloc != request.host:
            return jsonify({"success": False, "error": "Origin refused"}), 403
        return None

    # -- Security headers --
    @app.after_request
    def set_security_headers(response: Response) -> Response:
        """Add security headers to every response."""
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' cdn.jsdelivr.net fonts.googleapis.com; "
            "font-src 'self' fonts.gstatic.com cdn.jsdelivr.net; "
            # Google profile photos only: an image address could carry project data away
            "img-src 'self' data: https://lh3.googleusercontent.com; "
            "connect-src 'self' cdn.jsdelivr.net"
        )
        return response

    # -- Error pages --
    @app.errorhandler(404)
    def page_not_found(e: Exception) -> tuple:
        """Render a 404 error page or JSON response for API clients."""
        if request.accept_mimetypes.best_match(["application/json", "text/html"]) == "application/json":
            return jsonify({"success": False, "error": "Not found"}), 404
        return render_template("error.html",
            error_code=404, error_icon="search_off",
            error_title="Page introuvable",
            error_message="La page demandée n'existe pas ou a été déplacée."
        ), 404

    @app.errorhandler(500)
    def internal_error(e: Exception) -> tuple:
        """Render a 500 error page or JSON response for API clients."""
        if request.accept_mimetypes.best_match(["application/json", "text/html"]) == "application/json":
            return jsonify({"success": False, "error": "Internal server error"}), 500
        return render_template("error.html",
            error_code=500, error_icon="error",
            error_title="Erreur serveur",
            error_message="Une erreur interne est survenue. Veuillez réessayer."
        ), 500

    # -- Client singletons stored on app config --
    _init_clients(app)

    # -- Routes --

    @app.route("/favicon.ico")
    def favicon():
        return "", 204

    @app.route("/")
    @maybe_login_required
    def dashboard():
        """Serve the main dashboard page."""
        return render_template(
            "index.html",
            user_role="guest" if _is_guest() else "user",
            current_user_id=_get_user_id(),
            auth_enabled=_auth_enabled(),
            models=config.available_models(),
            default_model=config.CLAUDE_MODEL,
        )

    @app.route("/api/status")
    @maybe_login_required
    def api_status() -> Response:
        """Check Claude and Jira connectivity. Spends no Claude tokens."""
        claude: ClaudeClient | None = app.config["CLAUDE_CLIENT"]
        claude_ok = claude is not None and claude.check_model()

        jira: JiraClient | None = app.config["JIRA_CLIENT"]
        jira_user = None
        if jira is not None:
            try:
                jira_user = jira.get_user_name()
            except Exception as e:
                logger.warning("Jira status check failed: %s", e)

        mongo_ok = False
        db = get_db()
        if db is not None:
            try:
                db.command("ping")
                mongo_ok = True
            except Exception as e:
                logger.warning("MongoDB health check failed: %s", e)

        return jsonify({
            "claude": claude_ok,
            "jira": jira_user is not None,
            "jira_user": jira_user,
            "project_key": config.JIRA_PROJECT_KEY,
            "mongo": mongo_ok,
        })

    @app.route("/api/workflows")
    @maybe_login_required
    def api_workflows() -> Response:
        """List available workflows with metadata."""
        return jsonify({"workflows": WORKFLOW_META})

    def _parse_chat_request() -> tuple[str, str, str | None, str | None] | Response:
        """Validate chat request and set up session."""
        body = request.get_json(silent=True)
        message = body.get("message") if isinstance(body, dict) else None
        if not isinstance(message, str) or not message.strip():
            return make_response(jsonify({"success": False, "error": "Message vide"}), 400)
        if len(message) > MAX_MESSAGE_LEN:
            return make_response(jsonify({"success": False, "error": "Message trop long"}), 400)

        claude_client = app.config["CLAUDE_CLIENT"]
        if not claude_client:
            return make_response(jsonify({"success": False, "error": "Claude non configure"}), 503)

        user_message = message.strip()
        session_id = body.get("session_id") or str(uuid.uuid4())
        mode_suffix = EXPERT_MODE_PROMPTS.get(body.get("mode", "general"))
        key = _session_key(session_id)

        # Validate model override
        requested_model = body.get("model")
        model_override = requested_model if requested_model in config.available_models() else None

        messages = load_session(key)
        messages.append({"role": "user", "content": user_message})
        save_session(key, messages)

        # Update chat metadata
        user_id = _get_user_id()
        chats = load_metadata(user_id)
        now = datetime.now(timezone.utc).isoformat()
        existing = next((c for c in chats if c["id"] == session_id), None)
        if existing:
            existing["updated_at"] = now
        else:
            chats.append({
                "id": session_id,
                "title": user_message[:50],
                "created_at": now,
                "updated_at": now,
            })
        save_metadata(user_id, chats)

        return session_id, key, mode_suffix, model_override

    @app.route("/api/chat", methods=["POST"])
    @maybe_login_required
    def api_chat() -> Response | tuple:
        """Free-form chat with Claude AI, with conversation memory."""
        result = _parse_chat_request()
        if isinstance(result, Response):
            return result
        session_id, key, mode_suffix, model_override = result

        claude: ClaudeClient = app.config["CLAUDE_CLIENT"]
        jira: JiraClient | None = app.config["JIRA_CLIENT"]
        messages = load_session(key)
        tool_actions: list[dict] = []
        response_text: str | None = None

        error = _take_query()
        if error is None:
            try:
                if jira is None:
                    response_text = claude.chat(
                        messages, system_prompt_suffix=mode_suffix, model_override=model_override,
                    )
                else:
                    response_text, tool_actions = _run_tool_loop(
                        claude, jira, messages, get_tools(include_write=not _is_guest()),
                        mode_suffix=mode_suffix, model_override=model_override,
                    )
            except Exception:
                logger.exception("Chat request failed")
            if response_text is None:
                error = jsonify({
                    "success": False,
                    "error": "Claude n'a pas pu repondre. Veuillez reessayer.",
                    "tool_actions": tool_actions,
                }), 500

        if error is not None:
            save_session(key, messages[:-1])  # drop the unanswered user message
            return error

        # Only text is stored, never tool calls or thinking blocks.
        save_session(key, [*messages, {"role": "assistant", "content": response_text}])
        _, usage = _check_usage_limit()
        return jsonify({
            "success": True,
            "session_id": session_id,
            "data": {"response": response_text, "tool_actions": tool_actions},
            "usage": usage,
        })

    @app.route("/api/chat", methods=["DELETE"])
    @maybe_login_required
    def api_chat_clear() -> Response:
        """Clear a chat session's history."""
        body = request.get_json(silent=True)
        session_id = body.get("session_id") if body else None
        if session_id:
            key = _session_key(session_id)
            delete_session(key)
        return jsonify({"success": True})

    @app.route("/api/usage", methods=["GET"])
    @maybe_login_required
    def api_usage() -> Response:
        """Return the current user's API usage stats."""
        _, usage = _check_usage_limit()
        return jsonify({"success": True, "usage": usage})

    @app.route("/api/chats")
    @maybe_login_required
    def api_chats() -> Response:
        """List chat sessions for the current user."""
        user_id = _get_user_id()
        chats = load_metadata(user_id)
        sorted_chats = sorted(chats, key=lambda c: c.get("updated_at", ""), reverse=True)
        return jsonify({"chats": sorted_chats})

    @app.route("/api/chats/<session_id>", methods=["DELETE"])
    @maybe_login_required
    def api_chat_delete(session_id: str) -> Response:
        """Delete a specific chat session."""
        user_id = _get_user_id()
        key = _session_key(session_id)
        delete_session(key)
        chats = load_metadata(user_id)
        chats = [c for c in chats if c["id"] != session_id]
        save_metadata(user_id, chats)
        return jsonify({"success": True})

    @app.route("/api/chats/<session_id>", methods=["PATCH"])
    @maybe_login_required
    def api_chat_rename(session_id: str) -> Response | tuple:
        """Rename a chat session's title."""
        body = request.get_json(silent=True) or {}
        new_title = (body.get("title") or "").strip()[:CHAT_TITLE_MAX_LEN]
        if not new_title:
            return jsonify({"success": False, "error": "title required"}), 400
        user_id = _get_user_id()
        chats = load_metadata(user_id)
        chat = next((c for c in chats if c["id"] == session_id), None)
        if chat is None:
            return jsonify({"success": False, "error": "not found"}), 404
        chat["title"] = new_title
        save_metadata(user_id, chats)
        return jsonify({"success": True, "chat_id": session_id, "title": new_title})

    @app.route("/api/workflows/<name>", methods=["POST"])
    @maybe_login_required
    def api_run_workflow(name: str) -> Response | tuple:
        """Run a workflow and return JSON results."""
        if name not in DEMOS:
            return jsonify({"success": False, "error": f"Unknown workflow: {name}"}), 404

        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            body = {}
        try:
            params = _clean_params(name, body.get("params") or {})
        except ValueError as e:
            return jsonify({"success": False, "error": str(e)}), 400

        claude: ClaudeClient | None = app.config["CLAUDE_CLIENT"]
        jira: JiraClient | None = app.config["JIRA_CLIENT"]
        push_to_jira = body.get("push_to_jira") is True and not _is_guest()
        if claude is None:
            return jsonify({"success": False, "error": "Claude non configure"}), 503
        if jira is None and (push_to_jira or name == "backlog-review"):
            return jsonify({"success": False, "error": "Jira non configure"}), 503

        error = _take_query()
        if error is not None:
            return error

        try:
            _label, module_path = DEMOS[name]
            mod = importlib.import_module(module_path)
            result = mod.run(claude, jira, push_to_jira=push_to_jira, **params)
        except JiraError as e:
            return jsonify({"success": False, "error": str(e)}), 502
        except Exception:
            logger.exception("Workflow '%s' failed", name)
            return jsonify({
                "success": False,
                "error": "An internal error occurred. Please try again.",
            }), 500

        if result is None:
            return jsonify({
                "success": False,
                "error": "Workflow returned no data. Check server logs for details.",
            }), 500
        return jsonify({"success": True, "data": result})

    return app
