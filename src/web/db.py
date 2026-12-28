"""
MongoDB helper for chat session persistence.

Falls back to in-memory dicts when MONGODB_URI is not set (local dev).
"""
import logging
import os
import threading
import time
from datetime import datetime, timezone
from functools import lru_cache

logger = logging.getLogger(__name__)

# In-memory fallback stores (used when MongoDB is unavailable)
_chat_sessions: dict[str, list[dict[str, str]]] = {}
_chat_metadata: dict[str, list[dict]] = {}
_users: dict[str, dict] = {}
_daily_usage: dict[str, int] = {}  # today only
_usage_lock = threading.Lock()
_proposals: dict[str, dict] = {}  # confirmed Jira writes and their results
_proposals_lock = threading.Lock()

# Circuit breaker: skip MongoDB for a cooldown period after a failure
_mongo_down_until: float = 0.0
_MONGO_COOLDOWN: int = 30  # seconds to skip MongoDB after a failure


def _mongo_available() -> bool:
    """Return True if MongoDB is believed to be reachable."""
    return time.time() >= _mongo_down_until


def _mark_mongo_down() -> None:
    """Mark MongoDB as unreachable for the cooldown period."""
    global _mongo_down_until
    _mongo_down_until = time.time() + _MONGO_COOLDOWN


@lru_cache(maxsize=1)
def get_db():
    """Return the MongoDB database, cached per process.

    Returns None when MONGODB_URI is not configured, allowing in-memory
    fallback for local development.
    """
    uri = os.environ.get("MONGODB_URI")
    if not uri:
        return None
    import certifi
    from pymongo import MongoClient
    client = MongoClient(
        uri,
        tlsCAFile=certifi.where(),
        serverSelectionTimeoutMS=3000,
        connectTimeoutMS=3000,
        socketTimeoutMS=5000,
    )
    return client["a2ic"]


# ---------------------------------------------------------------------------
# Session CRUD (MongoDB with in-memory fallback)
# ---------------------------------------------------------------------------

def load_session(key: str) -> list[dict]:
    """Load messages for a session key from MongoDB (or in-memory fallback)."""
    db = get_db()
    if db is None or not _mongo_available():
        return _chat_sessions.get(key, [])
    try:
        doc = db.chat_sessions.find_one({"_id": key})
        return doc["messages"] if doc else []
    except Exception:
        logger.warning("MongoDB read failed for session %s, falling back to memory", key, exc_info=True)
        _mark_mongo_down()
        return _chat_sessions.get(key, [])


def save_session(key: str, messages: list[dict]) -> None:
    """Persist messages for a session key to MongoDB (or in-memory fallback)."""
    db = get_db()
    if db is None or not _mongo_available():
        _chat_sessions[key] = messages
        return
    try:
        db.chat_sessions.replace_one(
            {"_id": key},
            {"_id": key, "messages": messages},
            upsert=True,
        )
    except Exception:
        logger.warning("MongoDB write failed for session %s, falling back to memory", key, exc_info=True)
        _mark_mongo_down()
        _chat_sessions[key] = messages


def delete_session(key: str) -> None:
    """Delete a session from MongoDB (or in-memory fallback)."""
    db = get_db()
    if db is None or not _mongo_available():
        _chat_sessions.pop(key, None)
        return
    try:
        db.chat_sessions.delete_one({"_id": key})
    except Exception:
        logger.warning("MongoDB delete failed for session %s, falling back to memory", key, exc_info=True)
        _mark_mongo_down()
        _chat_sessions.pop(key, None)


# ---------------------------------------------------------------------------
# Chat metadata CRUD (MongoDB with in-memory fallback)
# ---------------------------------------------------------------------------

def load_metadata(user_id: str) -> list[dict]:
    """Load chat metadata list for a user from MongoDB (or in-memory fallback)."""
    db = get_db()
    if db is None or not _mongo_available():
        return _chat_metadata.get(user_id, [])
    try:
        doc = db.chat_metadata.find_one({"_id": user_id})
        return doc["chats"] if doc else []
    except Exception:
        logger.warning("MongoDB read failed for metadata %s, falling back to memory", user_id, exc_info=True)
        _mark_mongo_down()
        return _chat_metadata.get(user_id, [])


def save_metadata(user_id: str, chats: list[dict]) -> None:
    """Persist chat metadata list for a user to MongoDB (or in-memory fallback)."""
    db = get_db()
    if db is None or not _mongo_available():
        _chat_metadata[user_id] = chats
        return
    try:
        db.chat_metadata.replace_one(
            {"_id": user_id},
            {"_id": user_id, "chats": chats},
            upsert=True,
        )
    except Exception:
        logger.warning("MongoDB write failed for metadata %s, falling back to memory", user_id, exc_info=True)
        _mark_mongo_down()
        _chat_metadata[user_id] = chats


# ---------------------------------------------------------------------------
# User persistence (MongoDB with in-memory fallback)
# ---------------------------------------------------------------------------

def load_user(user_id: str) -> dict | None:
    """Load a user profile from MongoDB (or in-memory fallback)."""
    db = get_db()
    if db is None or not _mongo_available():
        return _users.get(user_id)
    try:
        return db.users.find_one({"_id": user_id})
    except Exception:
        logger.warning("MongoDB read failed for a user, falling back to memory", exc_info=True)
        _mark_mongo_down()
        return _users.get(user_id)


def save_user(user_id: str, email: str, name: str | None, role: str, picture: str | None) -> None:
    """Persist a user profile to MongoDB (or in-memory fallback).

    Updates last_login timestamp. Sets created_at only on first insert.
    """
    now = datetime.now(timezone.utc).isoformat()
    updates = {"email": email, "name": name, "role": role, "picture": picture, "last_login": now}

    db = get_db()
    if db is not None and _mongo_available():
        try:
            db.users.update_one(
                {"_id": user_id},
                {"$set": updates, "$setOnInsert": {"created_at": now}},
                upsert=True,
            )
            return
        except Exception:
            logger.warning("MongoDB write failed for a user, falling back to memory", exc_info=True)
            _mark_mongo_down()
    created = _users.get(user_id, {}).get("created_at", now)
    _users[user_id] = {**updates, "_id": user_id, "created_at": created}


# ---------------------------------------------------------------------------
# Usage per day (UTC), for one user or for the whole site
# ---------------------------------------------------------------------------

def _usage_key(name: str) -> str:
    return f"{datetime.now(timezone.utc).date().isoformat()}:{name}"


def count_query(name: str) -> int:
    """Count one more query today for this name and return the new total.

    Without MongoDB the count is kept per process and restarts at zero with it.
    """
    key = _usage_key(name)
    db = get_db()
    if db is not None and _mongo_available():
        try:
            doc = db.daily_usage.find_one_and_update(
                {"_id": key}, {"$inc": {"count": 1}}, upsert=True, return_document=True,
            )
            return doc["count"]
        except Exception:
            logger.warning("MongoDB usage count failed, falling back to memory", exc_info=True)
            _mark_mongo_down()
    with _usage_lock:
        for old in [k for k in _daily_usage if k[:10] != key[:10]]:
            del _daily_usage[old]
        _daily_usage[key] = _daily_usage.get(key, 0) + 1
        return _daily_usage[key]


def queries_today(name: str) -> int:
    """Return how many queries were counted today for this name."""
    key = _usage_key(name)
    db = get_db()
    if db is not None and _mongo_available():
        try:
            doc = db.daily_usage.find_one({"_id": key})
            return doc["count"] if doc else 0
        except Exception:
            logger.warning("MongoDB usage read failed, falling back to memory", exc_info=True)
            _mark_mongo_down()
    return _daily_usage.get(key, 0)


# ---------------------------------------------------------------------------
# Confirmed Jira writes: each one is carried out once
# ---------------------------------------------------------------------------

def claim_proposal(proposal_id: str) -> dict | None:
    """Reserve a Jira write. Return None if it is new, or the record of the first attempt.

    With MongoDB this holds for all server processes; without it, for this one.
    Unlike the rest of this file, a MongoDB failure is raised: memory could not
    tell whether another process already carried out the write.
    """
    record = {"_id": proposal_id, "result": None}
    db = get_db()
    if db is not None:
        from pymongo.errors import DuplicateKeyError
        try:
            db.jira_proposals.insert_one(record)
            return None
        except DuplicateKeyError:
            return db.jira_proposals.find_one({"_id": proposal_id}) or record
    with _proposals_lock:
        if proposal_id in _proposals:
            return _proposals[proposal_id]
        _proposals[proposal_id] = record
        return None


def save_proposal_result(proposal_id: str, result: dict) -> None:
    """Keep the result, so that a second click shows it again."""
    db = get_db()
    if db is not None:
        try:
            db.jira_proposals.update_one({"_id": proposal_id}, {"$set": {"result": result}})
        except Exception:
            logger.warning("MongoDB could not save a Jira result", exc_info=True)
        return
    _proposals[proposal_id]["result"] = result
