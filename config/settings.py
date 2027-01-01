"""Centralized, safe environment configuration for DOCUVISTA AI.

Never exposes API keys or secrets to frontend responses.
Works cleanly with or without python-dotenv installed.
"""

from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv_fallback(env_path: Path) -> None:
    """Minimal .env parser used only if python-dotenv is unavailable."""
    if not env_path.is_file():
        return
    try:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val
    except OSError:
        pass


def load_environment() -> None:
    env_path = BASE_DIR / ".env"
    try:
        from dotenv import load_dotenv  # type: ignore

        load_dotenv(env_path, override=False)
    except ImportError:
        _load_dotenv_fallback(env_path)


load_environment()


def _get_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _get_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


def _resolve_path(raw: str, default_rel: str) -> Path:
    val = (raw or default_rel).strip()
    p = Path(val)
    if not p.is_absolute():
        p = BASE_DIR / p
    return p


class Settings:
    """Runtime settings read safely on demand."""

    APP_NAME: str = "DOCUVISTA AI"
    APP_TAGLINE: str = "Understand Every Document. Make Better Decisions."
    VERSION: str = "2.0.0"

    SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".csv", ".png", ".jpg", ".jpeg", ".webp"}
    TEXT_EXTENSIONS = {".txt", ".md", ".csv"}
    IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
    SUPPORTED_LANGUAGES = [
        {"code": "en", "name": "English", "native": "English"},
        {"code": "ta", "name": "Tamil", "native": "தமிழ்"},
        {"code": "hi", "name": "Hindi", "native": "हिन्दी"},
        {"code": "te", "name": "Telugu", "native": "తెలుగు"},
        {"code": "ml", "name": "Malayalam", "native": "മലയാളം"},
        {"code": "kn", "name": "Kannada", "native": "ಕನ್ನಡ"},
    ]
    DOCUMENT_CATEGORIES = [
        "Rental & Lease",
        "Employment & HR",
        "Academic & College",
        "Government & Compliance",
        "Financial & Invoice",
        "Legal & Agreement",
        "Policy & Terms",
        "Business & Proposal",
        "General",
    ]

    _ephemeral_secret: str | None = None

    @property
    def env(self) -> str:
        return os.getenv("DOCUVISTA_ENV", "development").strip().lower()

    @property
    def secret_key(self) -> str:
        val = os.getenv("DOCUVISTA_SECRET_KEY", "").strip()
        if val:
            return val
        if self._ephemeral_secret is None:
            # Persist a random local dev secret inside data/ so restarts keep sessions valid locally.
            # On serverless read-only FS (e.g. Vercel), fall back to process ephemeral secret.
            secret_file = self.db_path.parent / ".session_secret"
            try:
                secret_file.parent.mkdir(parents=True, exist_ok=True)
                if secret_file.is_file():
                    stored = secret_file.read_text(encoding="utf-8").strip()
                    if len(stored) >= 32:
                        self._ephemeral_secret = stored
                        return stored
                generated = secrets.token_urlsafe(48)
                secret_file.write_text(generated, encoding="utf-8")
                self._ephemeral_secret = generated
            except OSError:
                self._ephemeral_secret = secrets.token_urlsafe(48)
        return self._ephemeral_secret

    @property
    def max_upload_bytes(self) -> int:
        mb = max(1, min(50, _get_int("DOCUVISTA_MAX_UPLOAD_MB", 15)))
        return mb * 1024 * 1024

    @property
    def session_ttl_hours(self) -> int:
        return max(1, min(720, _get_int("DOCUVISTA_SESSION_TTL_HOURS", 72)))

    @property
    def secure_cookies(self) -> bool:
        return _get_bool("DOCUVISTA_SECURE_COOKIES", default=(self.env == "production"))

    @property
    def db_path(self) -> Path:
        # On Vercel serverless runtime, /tmp is the writable filesystem if DOCUVISTA_DB_PATH is unset.
        if os.getenv("VERCEL") and not os.getenv("DOCUVISTA_DB_PATH"):
            return Path("/tmp/docuvista.db")
        return _resolve_path(os.getenv("DOCUVISTA_DB_PATH", ""), "data/docuvista.db")

    @property
    def upload_dir(self) -> Path:
        if os.getenv("VERCEL") and not os.getenv("DOCUVISTA_UPLOAD_DIR"):
            return Path("/tmp/docuvista_uploads")
        return _resolve_path(os.getenv("DOCUVISTA_UPLOAD_DIR", ""), "data/uploads")

    @property
    def gemini_api_key(self) -> str:
        return os.getenv("GEMINI_API_KEY", "").strip()

    @property
    def gemini_model(self) -> str:
        return os.getenv("GEMINI_MODEL", "gemini-2.5-flash-lite").strip() or "gemini-2.5-flash-lite"

    @property
    def gemini_fallback_model(self) -> str:
        return os.getenv("GEMINI_FALLBACK_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key)

    @property
    def supabase_url(self) -> str:
        return os.getenv("SUPABASE_URL", "").strip()

    @property
    def supabase_anon_key(self) -> str:
        return os.getenv("SUPABASE_ANON_KEY", "").strip()

    @property
    def supabase_service_role_key(self) -> str:
        return os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()

    @property
    def supabase_storage_bucket(self) -> str:
        return os.getenv("SUPABASE_STORAGE_BUCKET", "docuvista-documents").strip() or "docuvista-documents"

    @property
    def supabase_configured(self) -> bool:
        return bool(self.supabase_url and (self.supabase_anon_key or self.supabase_service_role_key))

    @property
    def smtp_configured(self) -> bool:
        return bool(os.getenv("SMTP_HOST", "").strip() and os.getenv("SMTP_FROM", "").strip())

    def public_capabilities(self) -> dict:
        """Non-sensitive runtime capabilities safe to send to frontend."""
        return {
            "app_name": self.APP_NAME,
            "version": self.VERSION,
            "ai_mode": "gemini_live" if self.gemini_configured else "local_evidence_engine",
            "ai_label": (
                f"Gemini Live ({self.gemini_model})"
                if self.gemini_configured
                else "Local Evidence Engine (deterministic, zero-hallucination)"
            ),
            "gemini_configured": self.gemini_configured,
            "db_mode": "supabase" if self.supabase_configured else "sqlite_local",
            "supabase_configured": self.supabase_configured,
            "ocr_mode": "gemini_vision" if self.gemini_configured else "limited_local",
            "max_upload_mb": self.max_upload_bytes // (1024 * 1024),
            "supported_extensions": sorted(self.SUPPORTED_EXTENSIONS),
            "supported_languages": self.SUPPORTED_LANGUAGES,
            "categories": self.DOCUMENT_CATEGORIES,
        }


settings = Settings()
