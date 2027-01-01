"""Secure authentication & session management for DOCUVISTA AI.

Uses per-user random-salt scrypt hashing, constant-time verification,
DB-backed revocable sessions, one-time SHA-256-hashed password reset tokens,
and light in-memory login throttling.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from config.settings import settings
from backend.db import get_conn, init_db, log_activity, new_id, utc_now_iso

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
VALID_ROLES = {
    "Student",
    "College Administrator",
    "Government User",
    "Employee",
    "Small Business",
    "General Public",
}

# Basic brute-force throttling (email -> list of failure timestamps)
_LOGIN_FAILURES: dict[str, list[float]] = {}
_MAX_FAILURES = 8
_WINDOW_SECONDS = 300


class AuthError(ValueError):
    """Safe, user-facing authentication error."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
    return f"scrypt$16384$8$1${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        parts = stored_hash.split("$")
        if len(parts) != 6 or parts[0] != "scrypt":
            return False
        _, n_s, r_s, p_s, salt_hex, digest_hex = parts
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_s),
            r=int(r_s),
            p=int(p_s),
            dklen=len(expected),
        )
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def _public_user(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "email": row["email"],
        "full_name": row["full_name"],
        "role_type": row["role_type"],
        "preferred_language": row["preferred_language"],
        "organization": row.get("organization", ""),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _check_rate_limit(email: str) -> None:
    now = time.time()
    recent = [t for t in _LOGIN_FAILURES.get(email, []) if now - t < _WINDOW_SECONDS]
    _LOGIN_FAILURES[email] = recent
    if len(recent) >= _MAX_FAILURES:
        raise AuthError("Too many failed sign-in attempts. Please wait a few minutes and try again.", 429)


def _record_failure(email: str) -> None:
    _LOGIN_FAILURES.setdefault(email, []).append(time.time())


def _clear_failures(email: str) -> None:
    _LOGIN_FAILURES.pop(email, None)


def validate_password_strength(password: str) -> None:
    if not password or len(password) < 8:
        raise AuthError("Password must be at least 8 characters long.")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise AuthError("Password must include at least one letter and one number.")


def signup_user(
    *,
    email: str,
    password: str,
    full_name: str,
    role_type: str = "General Public",
    preferred_language: str = "English",
    organization: str = "",
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    init_db(db_path)
    clean_email = (email or "").strip().lower()
    clean_name = (full_name or "").strip()

    if not EMAIL_RE.match(clean_email):
        raise AuthError("Please enter a valid email address.")
    if not clean_name or len(clean_name) < 2:
        raise AuthError("Please enter your full name (at least 2 characters).")
    validate_password_strength(password)

    role = role_type if role_type in VALID_ROLES else "General Public"
    lang = preferred_language.strip() or "English"
    org = (organization or "").strip()[:120]

    user_id = new_id()
    now = utc_now_iso()
    pw_hash = hash_password(password)

    with get_conn(db_path) as conn:
        exists = conn.execute("SELECT id FROM users WHERE email = ?", (clean_email,)).fetchone()
        if exists:
            raise AuthError("An account with this email already exists. Please sign in instead.", 409)
        conn.execute(
            """
            INSERT INTO users (id, email, password_hash, full_name, role_type, preferred_language, organization, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, clean_email, pw_hash, clean_name[:100], role, lang, org, now, now),
        )
        row = dict(conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone())

    log_activity(user_id, "Account Created", f"Signed up as {role}", db_path=db_path)
    return _public_user(row)


def authenticate_user(email: str, password: str, db_path: Path | str | None = None) -> dict[str, Any]:
    init_db(db_path)
    clean_email = (email or "").strip().lower()
    if not clean_email or not password:
        raise AuthError("Email and password are required.", 400)

    _check_rate_limit(clean_email)

    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (clean_email,)).fetchone()
        if not row or not verify_password(password, row["password_hash"]):
            _record_failure(clean_email)
            raise AuthError("Invalid email or password.", 401)
        user_dict = dict(row)

    _clear_failures(clean_email)
    log_activity(user_dict["id"], "Signed In", "User signed into workspace", db_path=db_path)
    return _public_user(user_dict)


def create_session(user_id: str, user_agent: str = "", db_path: Path | str | None = None) -> tuple[str, str]:
    """Create a DB-backed revocable session. Returns (raw_token, expires_at_iso)."""
    init_db(db_path)
    raw_token = secrets.token_urlsafe(36)
    token_hash = _hash_token(raw_token)
    now = utc_now_iso()
    expires = (datetime.now(timezone.utc) + timedelta(hours=settings.session_ttl_hours)).replace(microsecond=0).isoformat()
    with get_conn(db_path) as conn:
        # Opportunistically clean expired sessions
        conn.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
        conn.execute(
            "INSERT INTO sessions (id, user_id, token_hash, expires_at, created_at, user_agent) VALUES (?, ?, ?, ?, ?, ?)",
            (new_id(), user_id, token_hash, expires, now, user_agent[:240]),
        )
    return raw_token, expires


def get_user_by_session(raw_token: str | None, db_path: Path | str | None = None) -> dict[str, Any] | None:
    if not raw_token:
        return None
    init_db(db_path)
    token_hash = _hash_token(raw_token)
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        row = conn.execute(
            """
            SELECT u.*
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ? AND s.expires_at >= ?
            """,
            (token_hash, now),
        ).fetchone()
        return _public_user(dict(row)) if row else None


def revoke_session(raw_token: str | None, db_path: Path | str | None = None) -> None:
    if not raw_token:
        return
    init_db(db_path)
    token_hash = _hash_token(raw_token)
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT user_id FROM sessions WHERE token_hash = ?", (token_hash,)).fetchone()
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
    if row:
        log_activity(row["user_id"], "Signed Out", "Session ended", db_path=db_path)


def request_password_reset(email: str, db_path: Path | str | None = None) -> dict[str, Any]:
    """Create a one-time password reset token (30-min expiry).

    Never reveals whether an email exists in production response copy.
    In local dev without SMTP, returns `dev_reset_token` so the complete reset flow can be tested end-to-end.
    """
    init_db(db_path)
    clean_email = (email or "").strip().lower()
    if not EMAIL_RE.match(clean_email):
        raise AuthError("Please enter a valid email address.")

    raw_token: str | None = None
    reset_user_id: str | None = None
    with get_conn(db_path) as conn:
        user = conn.execute("SELECT id, email FROM users WHERE email = ?", (clean_email,)).fetchone()
        if user:
            reset_user_id = user["id"]
            # Invalidate old unused tokens
            conn.execute("DELETE FROM password_reset_tokens WHERE user_id = ? AND used_at IS NULL", (reset_user_id,))
            raw_token = secrets.token_urlsafe(32)
            now = utc_now_iso()
            expires = (datetime.now(timezone.utc) + timedelta(minutes=30)).replace(microsecond=0).isoformat()
            conn.execute(
                """
                INSERT INTO password_reset_tokens (id, user_id, token_hash, expires_at, used_at, created_at)
                VALUES (?, ?, ?, ?, NULL, ?)
                """,
                (new_id(), reset_user_id, _hash_token(raw_token), expires, now),
            )
    if reset_user_id:
        log_activity(reset_user_id, "Password Reset Requested", "One-time reset token issued", db_path=db_path)

    result: dict[str, Any] = {
        "message": "If an account exists for that email, a password reset link has been generated (valid for 30 minutes).",
        "smtp_configured": settings.smtp_configured,
    }
    if raw_token and not settings.smtp_configured and settings.env != "production":
        result["dev_reset_token"] = raw_token
        result["dev_note"] = "Local mode (SMTP not configured): use this reset token to complete password reset."
    return result


def reset_password_with_token(raw_token: str, new_password: str, db_path: Path | str | None = None) -> dict[str, Any]:
    init_db(db_path)
    token = (raw_token or "").strip()
    if not token:
        raise AuthError("Reset token is required.")
    validate_password_strength(new_password)

    token_hash = _hash_token(token)
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        row = conn.execute(
            """
            SELECT prt.id, prt.user_id, prt.expires_at, prt.used_at
            FROM password_reset_tokens prt
            WHERE prt.token_hash = ?
            """,
            (token_hash,),
        ).fetchone()
        if not row or row["used_at"] is not None or row["expires_at"] < now:
            raise AuthError("This password reset link is invalid or has expired.", 400)

        conn.execute(
            "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
            (hash_password(new_password), now, row["user_id"]),
        )
        conn.execute("UPDATE password_reset_tokens SET used_at = ? WHERE id = ?", (now, row["id"]))
        # Revoke existing sessions on password reset for security
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (row["user_id"],))

    log_activity(row["user_id"], "Password Reset", "Password updated via reset token", db_path=db_path)
    return {"message": "Password reset successful. Please sign in with your new password."}


def update_profile(
    user_id: str,
    *,
    full_name: str | None = None,
    role_type: str | None = None,
    preferred_language: str | None = None,
    organization: str | None = None,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    init_db(db_path)
    updates: list[str] = ["updated_at = ?"]
    params: list[Any] = [utc_now_iso()]

    if full_name is not None:
        clean = full_name.strip()
        if len(clean) < 2:
            raise AuthError("Full name must be at least 2 characters.")
        updates.append("full_name = ?")
        params.append(clean[:100])
    if role_type is not None:
        updates.append("role_type = ?")
        params.append(role_type if role_type in VALID_ROLES else "General Public")
    if preferred_language is not None:
        updates.append("preferred_language = ?")
        params.append(preferred_language.strip()[:40] or "English")
    if organization is not None:
        updates.append("organization = ?")
        params.append(organization.strip()[:120])

    params.append(user_id)
    with get_conn(db_path) as conn:
        conn.execute(f"UPDATE users SET {', '.join(updates)} WHERE id = ?", params)
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            raise AuthError("User not found.", 404)

    log_activity(user_id, "Profile Updated", "Updated account preferences", db_path=db_path)
    return _public_user(dict(row))


def change_password(user_id: str, current_password: str, new_password: str, db_path: Path | str | None = None) -> None:
    init_db(db_path)
    validate_password_strength(new_password)
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row or not verify_password(current_password, row["password_hash"]):
            raise AuthError("Current password is incorrect.", 401)
        conn.execute(
            "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
            (hash_password(new_password), utc_now_iso(), user_id),
        )
    log_activity(user_id, "Password Changed", "Account password updated", db_path=db_path)


def get_user_by_id(user_id: str, db_path: Path | str | None = None) -> dict[str, Any] | None:
    init_db(db_path)
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return _public_user(dict(row)) if row else None
