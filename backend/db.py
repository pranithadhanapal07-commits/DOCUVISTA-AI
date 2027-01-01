"""SQLite WAL persistence layer for DOCUVISTA AI.

Mirrors config/supabase_schema.sql 1:1 with strict user_id scoping on every query,
foreign key enforcement, SHA-256 duplicate detection, and JSON storage for structured analysis.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from config.settings import settings


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def new_id() -> str:
    return str(uuid.uuid4())


def _get_db_path(override_path: Path | str | None = None) -> Path:
    path = Path(override_path) if override_path else settings.db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def get_conn(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    path = _get_db_path(db_path)
    conn = sqlite3.connect(str(path), timeout=20.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | str | None = None) -> None:
    """Create all tables and indexes idempotently."""
    with get_conn(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT UNIQUE NOT NULL COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                full_name TEXT NOT NULL DEFAULT 'User',
                role_type TEXT NOT NULL DEFAULT 'General Public',
                preferred_language TEXT NOT NULL DEFAULT 'English',
                organization TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                token_hash TEXT UNIQUE NOT NULL,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                user_agent TEXT NOT NULL DEFAULT '',
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
            CREATE INDEX IF NOT EXISTS idx_sessions_token ON sessions(token_hash);

            CREATE TABLE IF NOT EXISTS password_reset_tokens (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                token_hash TEXT UNIQUE NOT NULL,
                expires_at TEXT NOT NULL,
                used_at TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                file_name TEXT NOT NULL,
                original_file_name TEXT NOT NULL,
                mime_type TEXT NOT NULL,
                file_ext TEXT NOT NULL,
                file_size INTEGER NOT NULL,
                sha256_hash TEXT NOT NULL,
                storage_path TEXT,
                category TEXT NOT NULL DEFAULT 'General',
                status TEXT NOT NULL DEFAULT 'uploaded',
                page_count INTEGER NOT NULL DEFAULT 1,
                word_count INTEGER NOT NULL DEFAULT 0,
                char_count INTEGER NOT NULL DEFAULT 0,
                full_text TEXT NOT NULL DEFAULT '',
                processing_engine TEXT NOT NULL DEFAULT 'local_evidence_engine',
                error_message TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_docs_user_created ON documents(user_id, created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_docs_user_hash ON documents(user_id, sha256_hash);
            CREATE INDEX IF NOT EXISTS idx_docs_user_cat ON documents(user_id, category);

            CREATE TABLE IF NOT EXISTS document_pages (
                id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                page_number INTEGER NOT NULL,
                text_content TEXT NOT NULL DEFAULT '',
                source_type TEXT NOT NULL DEFAULT 'text',
                UNIQUE (document_id, page_number),
                FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_pages_doc ON document_pages(document_id, page_number);

            CREATE TABLE IF NOT EXISTS document_analyses (
                id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                target_language TEXT NOT NULL DEFAULT 'English',
                engine_used TEXT NOT NULL DEFAULT 'local_evidence_engine',
                summary_json TEXT NOT NULL DEFAULT '{}',
                entities_json TEXT NOT NULL DEFAULT '{}',
                simple_explanations_json TEXT NOT NULL DEFAULT '[]',
                clauses_json TEXT NOT NULL DEFAULT '[]',
                deadlines_json TEXT NOT NULL DEFAULT '[]',
                risks_json TEXT NOT NULL DEFAULT '[]',
                decision_json TEXT NOT NULL DEFAULT '{}',
                translation_text TEXT NOT NULL DEFAULT '',
                translation_mode TEXT NOT NULL DEFAULT 'original',
                risk_high_count INTEGER NOT NULL DEFAULT 0,
                risk_medium_count INTEGER NOT NULL DEFAULT 0,
                risk_low_count INTEGER NOT NULL DEFAULT 0,
                errors_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                UNIQUE (document_id, target_language),
                FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_analyses_doc ON document_analyses(document_id);

            CREATE TABLE IF NOT EXISTS ruletrace_evidence (
                id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                category TEXT NOT NULL,
                label TEXT NOT NULL,
                extracted_value TEXT NOT NULL,
                source_quote TEXT NOT NULL,
                page_number INTEGER NOT NULL,
                start_offset INTEGER,
                end_offset INTEGER,
                confidence REAL NOT NULL,
                confidence_label TEXT NOT NULL,
                explanation TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_ruletrace_doc ON ruletrace_evidence(document_id, page_number);

            CREATE TABLE IF NOT EXISTS chat_messages (
                id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                citations_json TEXT NOT NULL DEFAULT '[]',
                follow_ups_json TEXT NOT NULL DEFAULT '[]',
                grounded INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_chat_doc ON chat_messages(document_id, created_at ASC);

            CREATE TABLE IF NOT EXISTS checklists (
                id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                title TEXT NOT NULL,
                due_date TEXT,
                priority TEXT NOT NULL DEFAULT 'medium',
                page_number INTEGER,
                is_done INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_checklists_doc ON checklists(document_id);

            CREATE TABLE IF NOT EXISTS comparisons (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                doc_a_id TEXT NOT NULL,
                doc_b_id TEXT NOT NULL,
                result_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (doc_a_id) REFERENCES documents(id) ON DELETE CASCADE,
                FOREIGN KEY (doc_b_id) REFERENCES documents(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_comp_user ON comparisons(user_id, created_at DESC);

            CREATE TABLE IF NOT EXISTS activity_logs (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                document_id TEXT,
                action TEXT NOT NULL,
                detail TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE SET NULL
            );
            CREATE INDEX IF NOT EXISTS idx_activity_user ON activity_logs(user_id, created_at DESC);
            """
        )


def _row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


# =========================================================
# ACTIVITY LOGS
# =========================================================

def log_activity(user_id: str, action: str, detail: str = "", document_id: str | None = None, db_path: Path | str | None = None) -> None:
    with get_conn(db_path) as conn:
        conn.execute(
            "INSERT INTO activity_logs (id, user_id, document_id, action, detail, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (new_id(), user_id, document_id, action, detail[:500], utc_now_iso()),
        )


def list_activity(user_id: str, limit: int = 50, search: str = "", db_path: Path | str | None = None) -> list[dict[str, Any]]:
    limit = max(1, min(200, limit))
    with get_conn(db_path) as conn:
        if search.strip():
            like = f"%{search.strip()}%"
            rows = conn.execute(
                """
                SELECT a.*, d.file_name
                FROM activity_logs a
                LEFT JOIN documents d ON d.id = a.document_id
                WHERE a.user_id = ? AND (a.action LIKE ? OR a.detail LIKE ? OR COALESCE(d.file_name, '') LIKE ?)
                ORDER BY a.created_at DESC
                LIMIT ?
                """,
                (user_id, like, like, like, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT a.*, d.file_name
                FROM activity_logs a
                LEFT JOIN documents d ON d.id = a.document_id
                WHERE a.user_id = ?
                ORDER BY a.created_at DESC
                LIMIT ?
                """,
                (user_id, limit),
            ).fetchall()
        return [dict(r) for r in rows]


# =========================================================
# DOCUMENTS & PAGES
# =========================================================

def find_duplicate_document(user_id: str, sha256_hash: str, db_path: Path | str | None = None) -> dict[str, Any] | None:
    with get_conn(db_path) as conn:
        row = conn.execute(
            """
            SELECT id, file_name, category, status, file_size, created_at
            FROM documents
            WHERE user_id = ? AND sha256_hash = ?
            ORDER BY created_at DESC LIMIT 1
            """,
            (user_id, sha256_hash),
        ).fetchone()
        return _row_to_dict(row)


def create_document_record(
    *,
    user_id: str,
    file_name: str,
    original_file_name: str,
    mime_type: str,
    file_ext: str,
    file_size: int,
    sha256_hash: str,
    storage_path: str | None,
    category: str,
    status: str,
    pages: list[dict[str, Any]],
    full_text: str,
    word_count: int,
    char_count: int,
    processing_engine: str = "local_evidence_engine",
    error_message: str | None = None,
    doc_id: str | None = None,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    doc_id = doc_id or new_id()
    now = utc_now_iso()
    page_count = max(1, len(pages)) if pages else 1
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO documents (
                id, user_id, file_name, original_file_name, mime_type, file_ext,
                file_size, sha256_hash, storage_path, category, status,
                page_count, word_count, char_count, full_text, processing_engine,
                error_message, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                doc_id, user_id, file_name, original_file_name, mime_type, file_ext,
                file_size, sha256_hash, storage_path, category, status,
                page_count, word_count, char_count, full_text, processing_engine,
                error_message, now, now,
            ),
        )
        for pg in pages:
            conn.execute(
                """
                INSERT INTO document_pages (id, document_id, user_id, page_number, text_content, source_type)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (new_id(), doc_id, user_id, int(pg["page_number"]), pg.get("text", ""), pg.get("source_type", "text")),
            )
    doc = get_document(user_id, doc_id, include_text=True, db_path=db_path)
    assert doc is not None
    return doc


def list_documents(
    user_id: str,
    *,
    search: str = "",
    category: str = "",
    status: str = "",
    sort_by: str = "created_desc",
    db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    order_map = {
        "created_desc": "d.created_at DESC",
        "created_asc": "d.created_at ASC",
        "name_asc": "d.file_name COLLATE NOCASE ASC",
        "name_desc": "d.file_name COLLATE NOCASE DESC",
        "size_desc": "d.file_size DESC",
        "risk_desc": "COALESCE(a.risk_high_count, 0) DESC, d.created_at DESC",
    }
    order_sql = order_map.get(sort_by, "d.created_at DESC")

    clauses = ["d.user_id = ?"]
    params: list[Any] = [user_id]

    if search.strip():
        like = f"%{search.strip()}%"
        clauses.append("(d.file_name LIKE ? OR d.category LIKE ? OR d.full_text LIKE ?)")
        params.extend([like, like, like])
    if category.strip() and category != "All":
        clauses.append("d.category = ?")
        params.append(category.strip())
    if status.strip() and status != "All":
        clauses.append("d.status = ?")
        params.append(status.strip())

    where_sql = " AND ".join(clauses)
    with get_conn(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT d.id, d.user_id, d.file_name, d.original_file_name, d.mime_type, d.file_ext,
                   d.file_size, d.sha256_hash, d.category, d.status, d.page_count,
                   d.word_count, d.char_count, d.processing_engine, d.error_message,
                   d.created_at, d.updated_at,
                   COALESCE(a.risk_high_count, 0) AS risk_high_count,
                   COALESCE(a.risk_medium_count, 0) AS risk_medium_count,
                   COALESCE(a.risk_low_count, 0) AS risk_low_count,
                   a.target_language AS latest_language
            FROM documents d
            LEFT JOIN (
                SELECT da.document_id, da.risk_high_count, da.risk_medium_count, da.risk_low_count, da.target_language
                FROM document_analyses da
                INNER JOIN (
                    SELECT document_id, MAX(created_at) AS max_created
                    FROM document_analyses
                    GROUP BY document_id
                ) latest ON latest.document_id = da.document_id AND latest.max_created = da.created_at
            ) a ON a.document_id = d.id
            WHERE {where_sql}
            ORDER BY {order_sql}
            """,
            params,
        ).fetchall()
        return [dict(r) for r in rows]


def get_document(
    user_id: str,
    doc_id: str,
    *,
    include_text: bool = True,
    db_path: Path | str | None = None,
) -> dict[str, Any] | None:
    cols = (
        "*"
        if include_text
        else (
            "id, user_id, file_name, original_file_name, mime_type, file_ext, file_size, "
            "sha256_hash, storage_path, category, status, page_count, word_count, char_count, "
            "processing_engine, error_message, created_at, updated_at"
        )
    )
    with get_conn(db_path) as conn:
        row = conn.execute(
            f"SELECT {cols} FROM documents WHERE id = ? AND user_id = ?",
            (doc_id, user_id),
        ).fetchone()
        return _row_to_dict(row)


def get_document_pages(user_id: str, doc_id: str, db_path: Path | str | None = None) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute(
            """
            SELECT page_number, text_content AS text, source_type
            FROM document_pages
            WHERE document_id = ? AND user_id = ?
            ORDER BY page_number ASC
            """,
            (doc_id, user_id),
        ).fetchall()
        return [dict(r) for r in rows]


def update_document_meta(
    user_id: str,
    doc_id: str,
    *,
    file_name: str | None = None,
    category: str | None = None,
    status: str | None = None,
    processing_engine: str | None = None,
    error_message: str | None = None,
    db_path: Path | str | None = None,
) -> dict[str, Any] | None:
    updates: list[str] = ["updated_at = ?"]
    params: list[Any] = [utc_now_iso()]
    if file_name is not None:
        updates.append("file_name = ?")
        params.append(file_name.strip()[:200])
    if category is not None:
        updates.append("category = ?")
        params.append(category.strip()[:80])
    if status is not None:
        updates.append("status = ?")
        params.append(status.strip())
    if processing_engine is not None:
        updates.append("processing_engine = ?")
        params.append(processing_engine.strip())
    if error_message is not None:
        updates.append("error_message = ?")
        params.append(error_message[:1000])
    params.extend([doc_id, user_id])
    with get_conn(db_path) as conn:
        cur = conn.execute(
            f"UPDATE documents SET {', '.join(updates)} WHERE id = ? AND user_id = ?",
            params,
        )
        if cur.rowcount == 0:
            return None
    return get_document(user_id, doc_id, include_text=False, db_path=db_path)


def delete_document_record(user_id: str, doc_id: str, db_path: Path | str | None = None) -> dict[str, Any] | None:
    doc = get_document(user_id, doc_id, include_text=False, db_path=db_path)
    if not doc:
        return None
    with get_conn(db_path) as conn:
        conn.execute("DELETE FROM documents WHERE id = ? AND user_id = ?", (doc_id, user_id))
    return doc


# =========================================================
# ANALYSES & RULETRACE
# =========================================================

def save_analysis(
    user_id: str,
    doc_id: str,
    analysis: dict[str, Any],
    *,
    target_language: str = "English",
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    now = utc_now_iso()
    risks = analysis.get("risks", [])
    high_c = sum(1 for r in risks if str(r.get("severity", "")).upper() == "HIGH")
    med_c = sum(1 for r in risks if str(r.get("severity", "")).upper() == "MEDIUM")
    low_c = sum(1 for r in risks if str(r.get("severity", "")).upper() == "LOW")

    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO document_analyses (
                id, document_id, user_id, target_language, engine_used,
                summary_json, entities_json, simple_explanations_json, clauses_json,
                deadlines_json, risks_json, decision_json, translation_text,
                translation_mode, risk_high_count, risk_medium_count, risk_low_count,
                errors_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(document_id, target_language) DO UPDATE SET
                engine_used = excluded.engine_used,
                summary_json = excluded.summary_json,
                entities_json = excluded.entities_json,
                simple_explanations_json = excluded.simple_explanations_json,
                clauses_json = excluded.clauses_json,
                deadlines_json = excluded.deadlines_json,
                risks_json = excluded.risks_json,
                decision_json = excluded.decision_json,
                translation_text = excluded.translation_text,
                translation_mode = excluded.translation_mode,
                risk_high_count = excluded.risk_high_count,
                risk_medium_count = excluded.risk_medium_count,
                risk_low_count = excluded.risk_low_count,
                errors_json = excluded.errors_json,
                created_at = excluded.created_at
            """,
            (
                new_id(), doc_id, user_id, target_language,
                analysis.get("engine_used", "local_evidence_engine"),
                json.dumps(analysis.get("summary", {}), ensure_ascii=False),
                json.dumps(analysis.get("entities", {}), ensure_ascii=False),
                json.dumps(analysis.get("simple_explanations", []), ensure_ascii=False),
                json.dumps(analysis.get("clauses", []), ensure_ascii=False),
                json.dumps(analysis.get("deadlines", []), ensure_ascii=False),
                json.dumps(risks, ensure_ascii=False),
                json.dumps(analysis.get("decision", {}), ensure_ascii=False),
                analysis.get("translation", ""),
                analysis.get("translation_mode", "original"),
                high_c, med_c, low_c,
                json.dumps(analysis.get("errors", []), ensure_ascii=False),
                now,
            ),
        )
    return get_analysis(user_id, doc_id, target_language=target_language, db_path=db_path) or {}


def _hydrate_analysis(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    return {
        "id": d["id"],
        "document_id": d["document_id"],
        "target_language": d["target_language"],
        "engine_used": d["engine_used"],
        "summary": json.loads(d["summary_json"] or "{}"),
        "entities": json.loads(d["entities_json"] or "{}"),
        "simple_explanations": json.loads(d["simple_explanations_json"] or "[]"),
        "clauses": json.loads(d["clauses_json"] or "[]"),
        "deadlines": json.loads(d["deadlines_json"] or "[]"),
        "risks": json.loads(d["risks_json"] or "[]"),
        "decision": json.loads(d["decision_json"] or "{}"),
        "translation": d["translation_text"] or "",
        "translation_mode": d["translation_mode"] or "original",
        "risk_high_count": d["risk_high_count"],
        "risk_medium_count": d["risk_medium_count"],
        "risk_low_count": d["risk_low_count"],
        "errors": json.loads(d["errors_json"] or "[]"),
        "created_at": d["created_at"],
    }


def get_analysis(
    user_id: str,
    doc_id: str,
    *,
    target_language: str | None = None,
    db_path: Path | str | None = None,
) -> dict[str, Any] | None:
    with get_conn(db_path) as conn:
        if target_language:
            row = conn.execute(
                "SELECT * FROM document_analyses WHERE document_id = ? AND user_id = ? AND target_language = ?",
                (doc_id, user_id, target_language),
            ).fetchone()
            if row:
                return _hydrate_analysis(row)
        row = conn.execute(
            "SELECT * FROM document_analyses WHERE document_id = ? AND user_id = ? ORDER BY created_at DESC LIMIT 1",
            (doc_id, user_id),
        ).fetchone()
        return _hydrate_analysis(row) if row else None


def list_analysis_languages(user_id: str, doc_id: str, db_path: Path | str | None = None) -> list[str]:
    with get_conn(db_path) as conn:
        rows = conn.execute(
            "SELECT target_language FROM document_analyses WHERE document_id = ? AND user_id = ? ORDER BY created_at DESC",
            (doc_id, user_id),
        ).fetchall()
        return [r["target_language"] for r in rows]


def replace_ruletrace(user_id: str, doc_id: str, items: list[dict[str, Any]], db_path: Path | str | None = None) -> list[dict[str, Any]]:
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        conn.execute("DELETE FROM ruletrace_evidence WHERE document_id = ? AND user_id = ?", (doc_id, user_id))
        for item in items:
            conn.execute(
                """
                INSERT INTO ruletrace_evidence (
                    id, document_id, user_id, category, label, extracted_value,
                    source_quote, page_number, start_offset, end_offset,
                    confidence, confidence_label, explanation, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_id(), doc_id, user_id,
                    str(item.get("category", "General")),
                    str(item.get("label", "Evidence")),
                    str(item.get("extracted_value", "")),
                    str(item.get("source_quote", "")),
                    max(1, int(item.get("page_number", 1))),
                    item.get("start_offset"),
                    item.get("end_offset"),
                    float(item.get("confidence", 0.5)),
                    str(item.get("confidence_label", "Medium")),
                    str(item.get("explanation", "")),
                    now,
                ),
            )
    return get_ruletrace(user_id, doc_id, db_path=db_path)


def get_ruletrace(user_id: str, doc_id: str, db_path: Path | str | None = None) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute(
            """
            SELECT * FROM ruletrace_evidence
            WHERE document_id = ? AND user_id = ?
            ORDER BY page_number ASC, confidence DESC, created_at ASC
            """,
            (doc_id, user_id),
        ).fetchall()
        return [dict(r) for r in rows]


# =========================================================
# CHAT
# =========================================================

def add_chat_message(
    user_id: str,
    doc_id: str,
    role: str,
    content: str,
    *,
    citations: list[dict[str, Any]] | None = None,
    follow_ups: list[str] | None = None,
    grounded: bool = True,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    msg_id = new_id()
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO chat_messages (id, document_id, user_id, role, content, citations_json, follow_ups_json, grounded, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                msg_id, doc_id, user_id, role, content,
                json.dumps(citations or [], ensure_ascii=False),
                json.dumps(follow_ups or [], ensure_ascii=False),
                1 if grounded else 0, now,
            ),
        )
    return {
        "id": msg_id,
        "document_id": doc_id,
        "role": role,
        "content": content,
        "citations": citations or [],
        "follow_ups": follow_ups or [],
        "grounded": grounded,
        "created_at": now,
    }


def get_chat_messages(user_id: str, doc_id: str, db_path: Path | str | None = None) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM chat_messages WHERE document_id = ? AND user_id = ? ORDER BY created_at ASC, rowid ASC",
            (doc_id, user_id),
        ).fetchall()
        return [
            {
                "id": r["id"],
                "document_id": r["document_id"],
                "role": r["role"],
                "content": r["content"],
                "citations": json.loads(r["citations_json"] or "[]"),
                "follow_ups": json.loads(r["follow_ups_json"] or "[]"),
                "grounded": bool(r["grounded"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]


def clear_chat_messages(user_id: str, doc_id: str, db_path: Path | str | None = None) -> int:
    with get_conn(db_path) as conn:
        cur = conn.execute("DELETE FROM chat_messages WHERE document_id = ? AND user_id = ?", (doc_id, user_id))
        return cur.rowcount


# =========================================================
# CHECKLISTS
# =========================================================

def replace_checklists(user_id: str, doc_id: str, items: list[dict[str, Any]], db_path: Path | str | None = None) -> list[dict[str, Any]]:
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        existing_done = {
            r["title"]: bool(r["is_done"])
            for r in conn.execute(
                "SELECT title, is_done FROM checklists WHERE document_id = ? AND user_id = ?",
                (doc_id, user_id),
            ).fetchall()
        }
        conn.execute("DELETE FROM checklists WHERE document_id = ? AND user_id = ?", (doc_id, user_id))
        for item in items:
            title = str(item.get("title", "")).strip()
            if not title:
                continue
            conn.execute(
                """
                INSERT INTO checklists (id, document_id, user_id, title, due_date, priority, page_number, is_done, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_id(), doc_id, user_id, title[:300],
                    item.get("due_date"),
                    str(item.get("priority", "medium")).lower(),
                    item.get("page_number"),
                    1 if existing_done.get(title, False) or item.get("is_done") else 0,
                    now,
                ),
            )
    return get_checklists(user_id, doc_id, db_path=db_path)


def get_checklists(user_id: str, doc_id: str, db_path: Path | str | None = None) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, document_id, title, due_date, priority, page_number, is_done, created_at
            FROM checklists
            WHERE document_id = ? AND user_id = ?
            ORDER BY is_done ASC,
                CASE priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END,
                created_at ASC
            """,
            (doc_id, user_id),
        ).fetchall()
        return [{**dict(r), "is_done": bool(r["is_done"])} for r in rows]


def toggle_checklist_item(user_id: str, item_id: str, is_done: bool, db_path: Path | str | None = None) -> dict[str, Any] | None:
    with get_conn(db_path) as conn:
        cur = conn.execute(
            "UPDATE checklists SET is_done = ? WHERE id = ? AND user_id = ?",
            (1 if is_done else 0, item_id, user_id),
        )
        if cur.rowcount == 0:
            return None
        row = conn.execute("SELECT * FROM checklists WHERE id = ? AND user_id = ?", (item_id, user_id)).fetchone()
        return {**dict(row), "is_done": bool(row["is_done"])} if row else None


def add_checklist_item(user_id: str, doc_id: str, title: str, priority: str = "medium", due_date: str | None = None, db_path: Path | str | None = None) -> dict[str, Any]:
    cid = new_id()
    now = utc_now_iso()
    pri = priority.lower() if priority.lower() in {"high", "medium", "low"} else "medium"
    with get_conn(db_path) as conn:
        conn.execute(
            "INSERT INTO checklists (id, document_id, user_id, title, due_date, priority, page_number, is_done, created_at) VALUES (?, ?, ?, ?, ?, ?, NULL, 0, ?)",
            (cid, doc_id, user_id, title.strip()[:300], due_date, pri, now),
        )
    return {"id": cid, "document_id": doc_id, "title": title.strip()[:300], "due_date": due_date, "priority": pri, "page_number": None, "is_done": False, "created_at": now}


# =========================================================
# COMPARISONS
# =========================================================

def save_comparison(user_id: str, doc_a_id: str, doc_b_id: str, result: dict[str, Any], db_path: Path | str | None = None) -> dict[str, Any]:
    cid = new_id()
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        conn.execute(
            "INSERT INTO comparisons (id, user_id, doc_a_id, doc_b_id, result_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (cid, user_id, doc_a_id, doc_b_id, json.dumps(result, ensure_ascii=False), now),
        )
    return {"id": cid, "doc_a_id": doc_a_id, "doc_b_id": doc_b_id, "result": result, "created_at": now}


def list_comparisons(user_id: str, limit: int = 20, db_path: Path | str | None = None) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute(
            """
            SELECT c.id, c.doc_a_id, c.doc_b_id, c.result_json, c.created_at,
                   da.file_name AS doc_a_name, db.file_name AS doc_b_name
            FROM comparisons c
            JOIN documents da ON da.id = c.doc_a_id
            JOIN documents db ON db.id = c.doc_b_id
            WHERE c.user_id = ?
            ORDER BY c.created_at DESC
            LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()
        out = []
        for r in rows:
            res = json.loads(r["result_json"] or "{}")
            out.append({
                "id": r["id"],
                "doc_a_id": r["doc_a_id"],
                "doc_b_id": r["doc_b_id"],
                "doc_a_name": r["doc_a_name"],
                "doc_b_name": r["doc_b_name"],
                "summary": res.get("summary", {}),
                "created_at": r["created_at"],
            })
        return out


# =========================================================
# DASHBOARD STATS
# =========================================================

def get_dashboard_stats(user_id: str, db_path: Path | str | None = None) -> dict[str, Any]:
    with get_conn(db_path) as conn:
        totals = conn.execute(
            """
            SELECT COUNT(*) AS total_docs,
                   COALESCE(SUM(page_count), 0) AS total_pages,
                   COALESCE(SUM(word_count), 0) AS total_words,
                   SUM(CASE WHEN status IN ('completed', 'completed_with_errors') THEN 1 ELSE 0 END) AS processed_docs
            FROM documents WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()

        categories = conn.execute(
            "SELECT category, COUNT(*) AS count FROM documents WHERE user_id = ? GROUP BY category ORDER BY count DESC",
            (user_id,),
        ).fetchall()

        risk_sums = conn.execute(
            """
            SELECT COALESCE(SUM(da.risk_high_count), 0) AS high_risks,
                   COALESCE(SUM(da.risk_medium_count), 0) AS medium_risks,
                   COALESCE(SUM(da.risk_low_count), 0) AS low_risks
            FROM document_analyses da
            INNER JOIN (
                SELECT document_id, MAX(created_at) AS max_created
                FROM document_analyses WHERE user_id = ? GROUP BY document_id
            ) latest ON latest.document_id = da.document_id AND latest.max_created = da.created_at
            WHERE da.user_id = ?
            """,
            (user_id, user_id),
        ).fetchone()

        evidence_count = conn.execute(
            "SELECT COUNT(*) AS cnt FROM ruletrace_evidence WHERE user_id = ?",
            (user_id,),
        ).fetchone()["cnt"]

        checklist_stats = conn.execute(
            """
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN is_done = 1 THEN 1 ELSE 0 END) AS done
            FROM checklists WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()

        # Gather deadlines & high-priority alerts from latest analysis of each doc
        latest_analyses = conn.execute(
            """
            SELECT da.document_id, d.file_name, da.deadlines_json, da.risks_json, da.created_at
            FROM document_analyses da
            JOIN documents d ON d.id = da.document_id
            INNER JOIN (
                SELECT document_id, MAX(created_at) AS max_created
                FROM document_analyses WHERE user_id = ? GROUP BY document_id
            ) latest ON latest.document_id = da.document_id AND latest.max_created = da.created_at
            WHERE da.user_id = ?
            ORDER BY da.created_at DESC
            """,
            (user_id, user_id),
        ).fetchall()

        upcoming_deadlines: list[dict[str, Any]] = []
        high_alerts: list[dict[str, Any]] = []
        for row in latest_analyses:
            dls = json.loads(row["deadlines_json"] or "[]")
            for dl in dls:
                upcoming_deadlines.append({
                    **dl,
                    "document_id": row["document_id"],
                    "file_name": row["file_name"],
                })
            rks = json.loads(row["risks_json"] or "[]")
            for rk in rks:
                if str(rk.get("severity", "")).upper() == "HIGH":
                    high_alerts.append({
                        "title": rk.get("category", "High Priority Item"),
                        "summary": rk.get("why_flagged", rk.get("concern", "")),
                        "page_number": rk.get("page_number"),
                        "document_id": row["document_id"],
                        "file_name": row["file_name"],
                        "severity": "HIGH",
                    })

        # Activity over last 7 days
        daily_rows = conn.execute(
            """
            SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS count
            FROM activity_logs
            WHERE user_id = ?
            GROUP BY day
            ORDER BY day DESC
            LIMIT 14
            """,
            (user_id,),
        ).fetchall()

        chat_count = conn.execute(
            "SELECT COUNT(*) AS cnt FROM chat_messages WHERE user_id = ? AND role = 'user'",
            (user_id,),
        ).fetchone()["cnt"]

        comparison_count = conn.execute(
            "SELECT COUNT(*) AS cnt FROM comparisons WHERE user_id = ?",
            (user_id,),
        ).fetchone()["cnt"]

    # Sort deadlines chronologically when iso_date available
    upcoming_deadlines.sort(key=lambda x: (x.get("iso_date") is None, x.get("iso_date") or "9999-99-99"))

    return {
        "total_documents": int(totals["total_docs"] or 0),
        "processed_documents": int(totals["processed_docs"] or 0),
        "total_pages": int(totals["total_pages"] or 0),
        "total_words": int(totals["total_words"] or 0),
        "evidence_count": int(evidence_count or 0),
        "chat_questions": int(chat_count or 0),
        "comparisons_count": int(comparison_count or 0),
        "checklist_total": int(checklist_stats["total"] or 0),
        "checklist_done": int(checklist_stats["done"] or 0),
        "risk_breakdown": {
            "high": int(risk_sums["high_risks"] or 0),
            "medium": int(risk_sums["medium_risks"] or 0),
            "low": int(risk_sums["low_risks"] or 0),
        },
        "categories": [dict(c) for c in categories],
        "upcoming_deadlines": upcoming_deadlines[:8],
        "high_alerts": high_alerts[:6],
        "activity_series": [dict(r) for r in reversed(daily_rows)],
    }
