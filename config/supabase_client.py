"""Optional Supabase client adapter for DOCUVISTA AI.

When SUPABASE_URL and SUPABASE_ANON_KEY / SUPABASE_SERVICE_ROLE_KEY are set
and the `supabase` package is installed, provides authenticated client access.
Otherwise reports cleanly that local SQLite persistence is active.
Never leaks secret keys to callers or frontend payloads.
"""

from __future__ import annotations

from typing import Any

from config.settings import settings

_client: Any = None
_init_error: str | None = None


def is_supabase_configured() -> bool:
    return settings.supabase_configured


def get_supabase_status() -> dict[str, Any]:
    """Return safe diagnostic status for Settings & health checks."""
    installed = False
    try:
        import supabase  # noqa: F401

        installed = True
    except ImportError:
        installed = False

    return {
        "configured": is_supabase_configured(),
        "sdk_installed": installed,
        "active_mode": "supabase" if (is_supabase_configured() and installed and _init_error is None) else "sqlite_local",
        "bucket": settings.supabase_storage_bucket,
        "note": (
            "Supabase credentials detected."
            if is_supabase_configured()
            else "Using local SQLite database. Set SUPABASE_URL and SUPABASE_ANON_KEY in .env to enable Supabase."
        ),
        "error": _init_error,
    }


def get_supabase_client(*, use_service_role: bool = False) -> Any | None:
    """Lazily create a Supabase client or return None if unconfigured."""
    global _client, _init_error

    if not is_supabase_configured():
        return None

    key = settings.supabase_service_role_key if (use_service_role and settings.supabase_service_role_key) else settings.supabase_anon_key
    if not key:
        _init_error = "Missing Supabase API key."
        return None

    try:
        from supabase import create_client  # type: ignore

        if not use_service_role and _client is not None:
            return _client
        client = create_client(settings.supabase_url, key)
        if not use_service_role:
            _client = client
        _init_error = None
        return client
    except ImportError:
        _init_error = "supabase Python package is not installed. Run: pip install supabase"
        return None
    except Exception as exc:
        _init_error = f"Supabase initialization failed: {exc}"
        return None
