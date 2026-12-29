"""
Authentication for the web dashboard: Google OAuth 2.0 and/or a guest PIN.

create_app() refuses to start unless one of them is fully configured. The only
exception is `python -m src.main --web`, which then serves this computer only.
"""
import hashlib
import hmac
import logging
import os
import re
import uuid
from functools import wraps

from authlib.integrations.flask_client import OAuth
from flask import (
    Blueprint,
    Flask,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_login import LoginManager, UserMixin, login_required, login_user, logout_user

from .db import load_user as db_load_user
from .db import save_user

logger = logging.getLogger(__name__)

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


MIN_SECRET_KEY_LENGTH = 16
MIN_PIN_LENGTH = 6


# ---------------------------------------------------------------------------
# Configuration checks
# ---------------------------------------------------------------------------

def google_configured() -> bool:
    """Return True if the Google OAuth credentials are set."""
    return bool(os.environ.get("GOOGLE_CLIENT_ID") and os.environ.get("GOOGLE_CLIENT_SECRET"))


def guest_pin() -> str:
    """Return the configured guest PIN, or an empty string."""
    return os.environ.get("GUEST_PIN", "").strip()


def _pin_mark() -> str:
    """Return a value that changes with the PIN, without revealing it."""
    key = str(current_app.secret_key).encode()
    return hmac.new(key, b"guest-pin:" + guest_pin().encode(), hashlib.sha256).hexdigest()


def login_configured() -> bool:
    """Return True if at least one login method is set."""
    return google_configured() or bool(guest_pin())


def login_problems() -> list[str]:
    """Return the reasons why the login is not safe to use. Empty means ready."""
    problems = []
    if not login_configured():
        problems.append("Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET, or GUEST_PIN.")
    if google_configured() and not _get_allowed_emails():
        problems.append("Google login needs ALLOWED_EMAILS, or any Google account could enter.")
    if guest_pin() and len(guest_pin()) < MIN_PIN_LENGTH:
        problems.append(f"GUEST_PIN needs at least {MIN_PIN_LENGTH} characters.")
    secret = os.environ.get("SECRET_KEY", "")
    if len(secret) < MIN_SECRET_KEY_LENGTH or secret.startswith("change-me"):
        problems.append(f"SECRET_KEY needs a random value of at least {MIN_SECRET_KEY_LENGTH} characters.")
    return problems


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _sanitize_picture_url(url: str | None) -> str | None:
    """Only allow HTTPS picture URLs to prevent XSS via javascript: URIs."""
    if not url:
        return None
    if url.startswith("https://"):
        return url
    return None


def _persist_user_session(user: "User") -> None:
    """Store user metadata in session cookie for serverless cold-start recovery."""
    session.permanent = True
    session['_u_email'] = user.email
    session['_u_name'] = user.name
    session['_u_role'] = user.role
    session['_u_pic'] = user.picture
    if user.role == "guest":
        session['_pin_mark'] = _pin_mark()


# ---------------------------------------------------------------------------
# User model
# ---------------------------------------------------------------------------

class User(UserMixin):
    """A signed-in person.

    The ID of a Google user is the email that Google verified. A guest types an
    email that nobody verified, so a guest ID is random and never matches a user.
    """

    _store: dict[str, "User"] = {}  # id -> User

    def __init__(self, user_id: str, email: str, role: str, name: str | None = None, picture: str | None = None):
        self.id = user_id
        self.email = email
        self.role = role
        self.name = name or email.split("@")[0].title()
        self.picture = _sanitize_picture_url(picture)

    @classmethod
    def sign_in_google(cls, email: str, name: str | None, picture: str | None) -> "User":
        """Create or refresh the user of a verified Google email."""
        return cls(email, email, "user", name, picture)._save()

    @classmethod
    def sign_in_guest(cls, email: str, name: str) -> "User":
        """Create a new guest with a random ID."""
        return cls(f"guest-{uuid.uuid4().hex}", email, "guest", name)._save()

    def _save(self) -> "User":
        self._store[self.id] = self
        save_user(self.id, self.email, self.name, self.role, self.picture)
        return self

    def is_allowed(self) -> bool:
        """Check on each request that this login method and email are still allowed."""
        if self.role == "guest":
            # A new PIN ends the sessions that were opened with the old one.
            return bool(guest_pin()) and hmac.compare_digest(session.get("_pin_mark", ""), _pin_mark())
        return google_configured() and self.email in _get_allowed_emails()

    @classmethod
    def get(cls, user_id: str) -> "User | None":
        """Find a user in memory, then in MongoDB, then in the signed session cookie."""
        user = cls._store.get(user_id)
        if user is None:
            doc = db_load_user(user_id)
            if doc:
                user = cls(user_id, doc["email"], doc["role"], doc.get("name"), doc.get("picture"))
            elif session.get("_u_email") and session.get("_u_role"):
                user = cls(
                    user_id, session["_u_email"], session["_u_role"],
                    session.get("_u_name"), session.get("_u_pic"),
                )
            else:
                return None
            cls._store[user_id] = user
        return user if user.is_allowed() else None


# ---------------------------------------------------------------------------
# Auth initialisation
# ---------------------------------------------------------------------------

def init_auth(app: Flask) -> None:
    """Configure Flask-Login, Google OAuth and the guest PIN on the given app."""
    app.config["AUTH_ENABLED"] = True
    app.config["GUEST_ENABLED"] = bool(guest_pin())

    login_manager = LoginManager()
    login_manager.login_view = "auth.login_page"
    login_manager.login_message = "Veuillez vous connecter pour acceder au tableau de bord."
    login_manager.init_app(app)
    login_manager.user_loader(User.get)

    if google_configured():
        oauth = OAuth(app)
        oauth.register(
            name="google",
            client_id=os.environ.get("GOOGLE_CLIENT_ID"),
            client_secret=os.environ.get("GOOGLE_CLIENT_SECRET"),
            server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
            client_kwargs={"scope": "openid email profile"},
        )
        app.config["OAUTH"] = oauth

    app.register_blueprint(auth_bp)

    # Slow down PIN guessing. The count is kept in memory, per process.
    limiter = Limiter(key_func=get_remote_address, app=app, storage_uri="memory://")
    app.view_functions["auth.login_guest"] = limiter.limit("5 per minute")(
        app.view_functions["auth.login_guest"]
    )


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@auth_bp.route("/login")
def login_page():
    """Render the login page."""

    google_enabled = "OAUTH" in current_app.config
    guest_enabled = current_app.config.get("GUEST_ENABLED", False)
    return render_template(
        "login.html",
        google_enabled=google_enabled,
        guest_enabled=guest_enabled,
    )


@auth_bp.route("/login/google")
def login_google():
    """Redirect to Google OAuth consent screen."""

    oauth = current_app.config.get("OAUTH")
    if not oauth:
        flash("Google OAuth non configure.", "error")
        return redirect(url_for("auth.login_page"))
    redirect_uri = url_for("auth.callback", _external=True)
    return oauth.google.authorize_redirect(redirect_uri)


@auth_bp.route("/login/guest", methods=["POST"])
def login_guest():
    """Authenticate via PIN code with optional name/email."""
    expected_pin = guest_pin()
    if not expected_pin:
        abort(404)

    # Validate PIN first (reject unauthenticated input before processing)
    submitted_pin = request.form.get("pin", "").strip()
    if not hmac.compare_digest(submitted_pin.encode(), expected_pin.encode()):
        flash("Code PIN incorrect.", "error")
        return redirect(url_for("auth.login_page"))

    guest_name = request.form.get("guest_name", "").strip()
    guest_email = request.form.get("guest_email", "").strip()

    # Validate name (required, 2-100 chars; server-side enforcement)
    if len(guest_name) < 2 or len(guest_name) > 100:
        flash("Veuillez saisir votre nom (2 à 100 caractères).", "error")
        return redirect(url_for("auth.login_page"))

    # Validate email (required)
    if not guest_email or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", guest_email):
        flash("Veuillez saisir une adresse email valide.", "error")
        return redirect(url_for("auth.login_page"))

    user = User.sign_in_guest(guest_email.lower(), guest_name)
    login_user(user)
    _persist_user_session(user)
    return redirect(url_for("dashboard"))


@auth_bp.route("/callback")
def callback():
    """Handle OAuth callback from Google."""

    oauth = current_app.config.get("OAUTH")
    if not oauth:
        flash("Google OAuth non configure.", "error")
        return redirect(url_for("auth.login_page"))

    try:
        token = oauth.google.authorize_access_token()
    except Exception as e:
        logger.exception("OAuth token exchange failed: %s", e)
        flash("Echec de l'authentification Google. Veuillez reessayer.", "error")
        return redirect(url_for("auth.login_page"))

    userinfo = token.get("userinfo")
    if not userinfo:
        flash("Impossible de recuperer les informations utilisateur.", "error")
        return redirect(url_for("auth.login_page"))

    email = userinfo.get("email", "").lower().strip()
    if userinfo.get("email_verified") is not True or email not in _get_allowed_emails():
        flash("Acces refuse. Votre adresse e-mail n'est pas autorisee.", "error")
        return redirect(url_for("auth.login_page"))

    user = User.sign_in_google(email, userinfo.get("name"), userinfo.get("picture"))
    login_user(user)
    _persist_user_session(user)
    return redirect(url_for("dashboard"))


@auth_bp.route("/logout")
def logout():
    """Log out and redirect to login page."""
    logout_user()
    session.clear()
    return redirect(url_for("auth.login_page"))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_allowed_emails() -> set[str]:
    """Read ALLOWED_EMAILS env var (comma-separated) into a set."""
    raw = os.environ.get("ALLOWED_EMAILS", "").strip()
    if not raw:
        return set()
    return {e.lower().strip() for e in raw.split(",") if e.strip()}


def maybe_login_required(f):
    """Require a login, except when the app was started for this computer only."""
    protected = login_required(f)

    @wraps(f)
    def wrapper(*args, **kwargs):
        view = protected if current_app.config.get("AUTH_ENABLED") else f
        return view(*args, **kwargs)
    return wrapper
