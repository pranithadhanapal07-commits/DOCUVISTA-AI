"""DOCUVISTA AI — Starlette ASGI web application & REST API.

Serves both the JSON REST API (/api/*) and the responsive SaaS frontend (public/).
Compatible with both local Uvicorn (`python web_server.py`) and Vercel Python runtime.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote

from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from backend.auth_service import (
    AuthError,
    authenticate_user,
    change_password,
    create_session,
    get_user_by_session,
    request_password_reset,
    reset_password_with_token,
    revoke_session,
    signup_user,
    update_profile,
)
from backend.chat_service import answer_document_question
from backend.comparator import compare_documents
from backend.db import (
    add_chat_message,
    add_checklist_item,
    clear_chat_messages,
    create_document_record,
    delete_document_record,
    find_duplicate_document,
    get_analysis,
    get_chat_messages,
    get_checklists,
    get_dashboard_stats,
    get_document,
    get_document_pages,
    get_ruletrace,
    init_db,
    list_activity,
    list_analysis_languages,
    list_comparisons,
    list_documents,
    log_activity,
    replace_checklists,
    replace_ruletrace,
    save_analysis,
    save_comparison,
    toggle_checklist_item,
    update_document_meta,
)
from backend.decision_engine import generate_decision_brief
from backend.document_extractor import extract_document_bytes
from backend.document_processor import analyze_document_pages
from backend.local_analyzer import suggest_questions
from backend.report_exporter import (
    export_deadlines_ics,
    export_report_html,
    export_report_json,
    export_report_txt,
)
from config.settings import BASE_DIR, settings
from config.supabase_client import get_supabase_status

PUBLIC_DIR = BASE_DIR / "public"
# Note: `sample_documents/` is bundled for instant demo seeding when present.
SAMPLES_DIR = BASE_DIR / "sample_documents"
SESSION_COOKIE = "docuvista_session"

init_db()


# =========================================================
# MIDDLEWARE & HELPERS
# =========================================================

class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response


def _safe_filename(name: str) -> str:
    base = Path(name or "document").name
    cleaned = re.sub(r"[^A-Za-z0-9._ -]", "_", base).strip()
    return cleaned[:160] or "document"


def _set_session_cookie(response: Response, raw_token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE,
        value=raw_token,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,
        samesite="lax",
        secure=settings.secure_cookies,
        path="/",
    )


def _clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=SESSION_COOKIE, path="/")


def _get_current_user(request: Request) -> dict[str, Any] | None:
    token = request.cookies.get(SESSION_COOKIE)
    return get_user_by_session(token)


def _require_user(request: Request) -> tuple[dict[str, Any] | None, JSONResponse | None]:
    user = _get_current_user(request)
    if not user:
        return None, JSONResponse({"error": "Authentication required. Please sign in."}, status_code=401)
    return user, None


async def _read_json(request: Request) -> dict[str, Any]:
    try:
        data = await request.json()
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_upload_file(user_id: str, doc_id: str, ext: str, content: bytes) -> str | None:
    try:
        user_dir = (settings.upload_dir / user_id).resolve()
        user_dir.mkdir(parents=True, exist_ok=True)
        target = (user_dir / f"{doc_id}{ext}").resolve()
        if not str(target).startswith(str(user_dir)):
            return None
        target.write_bytes(content)
        return str(target)
    except OSError:
        return None


def _ingest_and_analyze_bytes(
    *,
    user: dict[str, Any],
    data: bytes,
    file_name: str,
    target_language: str = "English",
    allow_duplicate: bool = False,
) -> dict[str, Any]:
    extracted = extract_document_bytes(data, file_name)
    dup = find_duplicate_document(user["id"], extracted["sha256_hash"])
    if dup and not allow_duplicate:
        return {
            "status": "duplicate",
            "duplicate_of": dup,
            "file_name": extracted["file_name"],
            "message": f"This exact file matches '{dup['file_name']}' already in your library.",
        }

    # Run full analysis pipeline
    analysis = analyze_document_pages(extracted["pages"], target_language=target_language)

    from backend.db import new_id

    doc_id = new_id()
    storage_path = _save_upload_file(user["id"], doc_id, extracted["file_ext"], data)
    doc = create_document_record(
        user_id=user["id"],
        doc_id=doc_id,
        file_name=extracted["file_name"],
        original_file_name=extracted["file_name"],
        mime_type=extracted["mime_type"],
        file_ext=extracted["file_ext"],
        file_size=extracted["file_size"],
        sha256_hash=extracted["sha256_hash"],
        storage_path=storage_path,
        category=analysis["category"],
        status=analysis["status"],
        pages=extracted["pages"],
        full_text=extracted["full_text"],
        word_count=extracted["word_count"],
        char_count=extracted["char_count"],
        processing_engine=analysis["engine_used"],
    )
    saved_analysis = save_analysis(user["id"], doc_id, analysis, target_language=target_language)
    # Also save English base if initial language was different so switching back is instant
    if target_language.lower() != "english":
        eng_copy = {**analysis, "target_language": "English", "translation": extracted["full_text"], "translation_mode": "original"}
        save_analysis(user["id"], doc_id, eng_copy, target_language="English")

    replace_ruletrace(user["id"], doc_id, analysis["ruletrace"])
    replace_checklists(user["id"], doc_id, analysis["checklist"])
    log_activity(
        user["id"],
        "Document Processed",
        f"Uploaded & analyzed {doc['file_name']} ({doc['category']}, {doc['page_count']} page(s))",
        document_id=doc_id,
    )
    safe_doc = {k: v for k, v in doc.items() if k not in {"full_text", "storage_path", "user_id"}}
    return {
        "status": "processed",
        "document": safe_doc,
        "warnings": extracted["warnings"],
        "risk_high_count": saved_analysis.get("risk_high_count", 0),
        "risk_medium_count": saved_analysis.get("risk_medium_count", 0),
    }


def _seed_sample_docs_for_user(user: dict[str, Any]) -> list[dict[str, Any]]:
    samples = [
        ("rental_agreement.txt", "English"),
        ("rental_agreement_v2.txt", "English"),
        ("scholarship_notice.txt", "English"),
    ]
    results = []
    for fname, lang in samples:
        p = SAMPLES_DIR / fname
        if p.is_file():
            try:
                res = _ingest_and_analyze_bytes(
                    user=user,
                    data=p.read_bytes(),
                    file_name=fname,
                    target_language=lang,
                    allow_duplicate=False,
                )
                results.append(res)
            except Exception as exc:
                results.append({"status": "error", "file_name": fname, "error": str(exc)})
    return results


# =========================================================
# PUBLIC & AUTH ENDPOINTS
# =========================================================

async def api_health(request: Request) -> JSONResponse:
    return JSONResponse({
        "status": "ok",
        "capabilities": settings.public_capabilities(),
        "supabase": get_supabase_status(),
    })


async def api_auth_me(request: Request) -> JSONResponse:
    user = _get_current_user(request)
    if not user:
        return JSONResponse({"authenticated": False, "user": None}, status_code=200)
    return JSONResponse({
        "authenticated": True,
        "user": user,
        "capabilities": settings.public_capabilities(),
    })


async def api_auth_signup(request: Request) -> JSONResponse:
    body = await _read_json(request)
    try:
        user = signup_user(
            email=str(body.get("email", "")),
            password=str(body.get("password", "")),
            full_name=str(body.get("full_name", "")),
            role_type=str(body.get("role_type", "General Public")),
            preferred_language=str(body.get("preferred_language", "English")),
            organization=str(body.get("organization", "")),
        )
        if body.get("seed_samples"):
            _seed_sample_docs_for_user(user)
        raw_token, _ = create_session(user["id"], user_agent=request.headers.get("user-agent", ""))
        resp = JSONResponse({"user": user, "capabilities": settings.public_capabilities()}, status_code=201)
        _set_session_cookie(resp, raw_token)
        return resp
    except AuthError as exc:
        return JSONResponse({"error": str(exc)}, status_code=exc.status_code)


async def api_auth_login(request: Request) -> JSONResponse:
    body = await _read_json(request)
    try:
        user = authenticate_user(str(body.get("email", "")), str(body.get("password", "")))
        raw_token, _ = create_session(user["id"], user_agent=request.headers.get("user-agent", ""))
        resp = JSONResponse({"user": user, "capabilities": settings.public_capabilities()})
        _set_session_cookie(resp, raw_token)
        return resp
    except AuthError as exc:
        return JSONResponse({"error": str(exc)}, status_code=exc.status_code)


async def api_auth_logout(request: Request) -> JSONResponse:
    revoke_session(request.cookies.get(SESSION_COOKIE))
    resp = JSONResponse({"message": "Signed out successfully."})
    _clear_session_cookie(resp)
    return resp


async def api_auth_forgot(request: Request) -> JSONResponse:
    body = await _read_json(request)
    try:
        res = request_password_reset(str(body.get("email", "")))
        return JSONResponse(res)
    except AuthError as exc:
        return JSONResponse({"error": str(exc)}, status_code=exc.status_code)


async def api_auth_reset(request: Request) -> JSONResponse:
    body = await _read_json(request)
    try:
        res = reset_password_with_token(str(body.get("token", "")), str(body.get("new_password", "")))
        return JSONResponse(res)
    except AuthError as exc:
        return JSONResponse({"error": str(exc)}, status_code=exc.status_code)


# =========================================================
# DASHBOARD, PROFILE, SETTINGS & ACTIVITY
# =========================================================

async def api_dashboard(request: Request) -> JSONResponse:
    user, err = _require_user(request)
    if err:
        return err
    stats = get_dashboard_stats(user["id"])
    recent = list_documents(user["id"])[:6]
    activity = list_activity(user["id"], limit=10)
    return JSONResponse({
        "user": user,
        "stats": stats,
        "recent_documents": recent,
        "recent_activity": activity,
        "capabilities": settings.public_capabilities(),
    })


async def api_profile_update(request: Request) -> JSONResponse:
    user, err = _require_user(request)
    if err:
        return err
    body = await _read_json(request)
    try:
        updated = update_profile(
            user["id"],
            full_name=body.get("full_name"),
            role_type=body.get("role_type"),
            preferred_language=body.get("preferred_language"),
            organization=body.get("organization"),
        )
        return JSONResponse({"user": updated, "message": "Profile updated."})
    except AuthError as exc:
        return JSONResponse({"error": str(exc)}, status_code=exc.status_code)


async def api_profile_password(request: Request) -> JSONResponse:
    user, err = _require_user(request)
    if err:
        return err
    body = await _read_json(request)
    try:
        change_password(user["id"], str(body.get("current_password", "")), str(body.get("new_password", "")))
        return JSONResponse({"message": "Password changed successfully."})
    except AuthError as exc:
        return JSONResponse({"error": str(exc)}, status_code=exc.status_code)


async def api_settings_get(request: Request) -> JSONResponse:
    user, err = _require_user(request)
    if err:
        return err
    return JSONResponse({
        "capabilities": settings.public_capabilities(),
        "supabase": get_supabase_status(),
        "user": user,
    })


async def api_activity(request: Request) -> JSONResponse:
    user, err = _require_user(request)
    if err:
        return err
    q = request.query_params.get("q", "")
    items = list_activity(user["id"], limit=100, search=q)
    return JSONResponse({"activity": items})


async def api_account_export(request: Request) -> JSONResponse:
    user, err = _require_user(request)
    if err:
        return err
    docs = list_documents(user["id"])
    activity = list_activity(user["id"], limit=200)
    comparisons = list_comparisons(user["id"], limit=50)
    payload = json.dumps(
        {
            "exported_at": __import__("datetime").datetime.utcnow().isoformat() + "Z",
            "profile": user,
            "documents": docs,
            "comparisons": comparisons,
            "activity": activity,
        },
        indent=2,
        ensure_ascii=False,
    )
    return Response(
        content=payload,
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="docuvista-account-export.json"'},
    )


# =========================================================
# DOCUMENTS CRUD, UPLOAD, ANALYSIS & REPORTS
# =========================================================

async def api_documents_list(request: Request) -> JSONResponse:
    user, err = _require_user(request)
    if err:
        return err
    docs = list_documents(
        user["id"],
        search=request.query_params.get("q", ""),
        category=request.query_params.get("category", ""),
        status=request.query_params.get("status", ""),
        sort_by=request.query_params.get("sort", "created_desc"),
    )
    return JSONResponse({"documents": docs})


async def api_documents_seed(request: Request) -> JSONResponse:
    user, err = _require_user(request)
    if err:
        return err
    results = _seed_sample_docs_for_user(user)
    added = sum(1 for r in results if r.get("status") == "processed")
    return JSONResponse({"results": results, "added": added, "message": f"Loaded {added} sample document(s)."})


async def api_documents_upload(request: Request) -> JSONResponse:
    user, err = _require_user(request)
    if err:
        return err
    try:
        form = await request.form()
    except Exception:
        return JSONResponse({"error": "Invalid multipart upload request."}, status_code=400)

    target_language = str(form.get("language") or user.get("preferred_language") or "English")
    allow_duplicate = str(form.get("allow_duplicate", "false")).lower() == "true"

    files = form.getlist("files")
    if not files:
        single = form.get("file")
        if single is not None:
            files = [single]
    if not files:
        return JSONResponse({"error": "Please attach at least one document."}, status_code=400)

    results = []
    errors = []
    for item in files:
        if not hasattr(item, "read"):
            continue
        raw_name = getattr(item, "filename", "") or "document.txt"
        try:
            data = await item.read()
        finally:
            if hasattr(item, "close"):
                try:
                    await item.close()
                except Exception:
                    pass
        try:
            res = _ingest_and_analyze_bytes(
                user=user,
                data=data,
                file_name=raw_name,
                target_language=target_language,
                allow_duplicate=allow_duplicate,
            )
            results.append(res)
        except ValueError as exc:
            errors.append({"file_name": raw_name, "error": str(exc)})
        except Exception as exc:
            errors.append({"file_name": raw_name, "error": f"Processing failed: {exc}"})

    status_code = 201 if any(r.get("status") == "processed" for r in results) else 200 if results else 400
    return JSONResponse({"results": results, "errors": errors}, status_code=status_code)


async def api_document_detail(request: Request) -> JSONResponse:
    user, err = _require_user(request)
    if err:
        return err
    doc_id = request.path_params["doc_id"]
    doc = get_document(user["id"], doc_id, include_text=True)
    if not doc:
        return JSONResponse({"error": "Document not found."}, status_code=404)

    lang = request.query_params.get("language")
    pages = get_document_pages(user["id"], doc_id)
    if not pages and doc.get("full_text"):
        pages = [{"page_number": 1, "text": doc["full_text"], "source_type": "text"}]

    analysis = get_analysis(user["id"], doc_id, target_language=lang)
    ruletrace = get_ruletrace(user["id"], doc_id)
    checklists = get_checklists(user["id"], doc_id)
    chat_history = get_chat_messages(user["id"], doc_id)
    languages = list_analysis_languages(user["id"], doc_id)
    safe_doc = {k: v for k, v in doc.items() if k not in {"storage_path", "user_id"}}
    return JSONResponse({
        "document": safe_doc,
        "pages": pages,
        "analysis": analysis,
        "available_languages": languages,
        "ruletrace": ruletrace,
        "checklists": checklists,
        "chat_messages": chat_history,
        "suggested_questions": suggest_questions(pages),
    })


async def api_document_update(request: Request) -> JSONResponse:
    user, err = _require_user(request)
    if err:
        return err
    doc_id = request.path_params["doc_id"]
    body = await _read_json(request)
    new_name = body.get("file_name")
    new_cat = body.get("category")
    if new_name is not None and len(str(new_name).strip()) < 2:
        return JSONResponse({"error": "Document name must be at least 2 characters."}, status_code=400)
    updated = update_document_meta(
        user["id"],
        doc_id,
        file_name=_safe_filename(str(new_name)) if new_name is not None else None,
        category=str(new_cat).strip() if new_cat is not None else None,
    )
    if not updated:
        return JSONResponse({"error": "Document not found."}, status_code=404)
    log_activity(user["id"], "Document Updated", f"Updated {updated['file_name']}", document_id=doc_id)
    safe_doc = {k: v for k, v in updated.items() if k not in {"storage_path", "user_id"}}
    return JSONResponse({"document": safe_doc})


async def api_document_delete(request: Request) -> JSONResponse:
    user, err = _require_user(request)
    if err:
        return err
    doc_id = request.path_params["doc_id"]
    deleted = delete_document_record(user["id"], doc_id)
    if not deleted:
        return JSONResponse({"error": "Document not found."}, status_code=404)
    sp = deleted.get("storage_path")
    if sp:
        try:
            Path(sp).unlink(missing_ok=True)
        except OSError:
            pass
    log_activity(user["id"], "Document Deleted", f"Removed {deleted['file_name']}")
    return JSONResponse({"message": f"Deleted '{deleted['file_name']}'."})


async def api_document_download(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    doc_id = request.path_params["doc_id"]
    doc = get_document(user["id"], doc_id, include_text=True)
    if not doc:
        return JSONResponse({"error": "Document not found."}, status_code=404)
    safe_name = _safe_filename(doc["file_name"])
    sp = doc.get("storage_path")
    if sp and Path(sp).is_file():
        return FileResponse(
            sp,
            media_type=doc.get("mime_type") or "application/octet-stream",
            filename=safe_name,
        )
    # Fallback download extracted text when original binary unavailable
    txt_name = Path(safe_name).stem + ".txt"
    return Response(
        content=doc.get("full_text", ""),
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(txt_name)}"},
    )


async def api_document_analyze(request: Request) -> JSONResponse:
    user, err = _require_user(request)
    if err:
        return err
    doc_id = request.path_params["doc_id"]
    doc = get_document(user["id"], doc_id, include_text=True)
    if not doc:
        return JSONResponse({"error": "Document not found."}, status_code=404)
    body = await _read_json(request)
    target_language = str(body.get("language") or user.get("preferred_language") or "English").strip()
    pages = get_document_pages(user["id"], doc_id)
    if not pages:
        pages = [{"page_number": 1, "text": doc.get("full_text", ""), "source_type": "text"}]

    analysis = analyze_document_pages(pages, target_language=target_language)
    saved = save_analysis(user["id"], doc_id, analysis, target_language=target_language)
    ruletrace = replace_ruletrace(user["id"], doc_id, analysis["ruletrace"])
    checklists = replace_checklists(user["id"], doc_id, analysis["checklist"])
    update_document_meta(
        user["id"],
        doc_id,
        category=analysis["category"],
        status=analysis["status"],
        processing_engine=analysis["engine_used"],
    )
    log_activity(user["id"], "Document Re-Analyzed", f"Analyzed {doc['file_name']} in {target_language}", document_id=doc_id)
    return JSONResponse({
        "analysis": saved,
        "ruletrace": ruletrace,
        "checklists": checklists,
        "available_languages": list_analysis_languages(user["id"], doc_id),
    })


async def api_document_report(request: Request) -> Response:
    user, err = _require_user(request)
    if err:
        return err
    doc_id = request.path_params["doc_id"]
    doc = get_document(user["id"], doc_id, include_text=False)
    if not doc:
        return JSONResponse({"error": "Document not found."}, status_code=404)
    lang = request.query_params.get("language")
    fmt = request.query_params.get("format", "html").lower()
    analysis = get_analysis(user["id"], doc_id, target_language=lang) or {}
    ruletrace = get_ruletrace(user["id"], doc_id)
    stem = _safe_filename(Path(doc["file_name"]).stem)

    if fmt == "txt":
        body = export_report_txt(doc, analysis, ruletrace)
        return Response(body, media_type="text/plain; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{stem}-report.txt"'})
    if fmt == "json":
        body = export_report_json(doc, analysis, ruletrace)
        return Response(body, media_type="application/json; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{stem}-report.json"'})
    if fmt == "ics":
        body = export_deadlines_ics(doc["file_name"], analysis.get("deadlines", []))
        return Response(body, media_type="text/calendar; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{stem}-deadlines.ics"'})
    body = export_report_html(doc, analysis, ruletrace)
    return Response(body, media_type="text/html; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{stem}-report.html"'})


# =========================================================
# CHAT, CHECKLISTS, COMPARE, DECISION
# =========================================================

async def api_chat_get(request: Request) -> JSONResponse:
    user, err = _require_user(request)
    if err:
        return err
    doc_id = request.path_params["doc_id"]
    doc = get_document(user["id"], doc_id, include_text=False)
    if not doc:
        return JSONResponse({"error": "Document not found."}, status_code=404)
    pages = get_document_pages(user["id"], doc_id)
    return JSONResponse({
        "messages": get_chat_messages(user["id"], doc_id),
        "suggested_questions": suggest_questions(pages),
    })


async def api_chat_post(request: Request) -> JSONResponse:
    user, err = _require_user(request)
    if err:
        return err
    doc_id = request.path_params["doc_id"]
    doc = get_document(user["id"], doc_id, include_text=True)
    if not doc:
        return JSONResponse({"error": "Document not found."}, status_code=404)
    body = await _read_json(request)
    question = str(body.get("question", "")).strip()
    if not question:
        return JSONResponse({"error": "Please enter a question."}, status_code=400)
    language = str(body.get("language") or user.get("preferred_language") or "English")
    pages = get_document_pages(user["id"], doc_id)
    if not pages:
        pages = [{"page_number": 1, "text": doc.get("full_text", ""), "source_type": "text"}]

    history = get_chat_messages(user["id"], doc_id)
    user_msg = add_chat_message(user["id"], doc_id, "user", question)
    res = answer_document_question(pages, question, doc_name=doc["file_name"], history=history, language=language)
    assistant_msg = add_chat_message(
        user["id"],
        doc_id,
        "assistant",
        res["answer"],
        citations=res.get("citations", []),
        follow_ups=res.get("follow_ups", []),
        grounded=bool(res.get("grounded", True)),
    )
    log_activity(user["id"], "Chat Question", f"Asked about {doc['file_name']}: {question[:80]}", document_id=doc_id)
    return JSONResponse({"user_message": user_msg, "assistant_message": assistant_msg, "engine": res.get("engine")})


async def api_chat_clear(request: Request) -> JSONResponse:
    user, err = _require_user(request)
    if err:
        return err
    doc_id = request.path_params["doc_id"]
    doc = get_document(user["id"], doc_id, include_text=False)
    if not doc:
        return JSONResponse({"error": "Document not found."}, status_code=404)
    count = clear_chat_messages(user["id"], doc_id)
    return JSONResponse({"cleared": count})


async def api_checklist_add(request: Request) -> JSONResponse:
    user, err = _require_user(request)
    if err:
        return err
    doc_id = request.path_params["doc_id"]
    doc = get_document(user["id"], doc_id, include_text=False)
    if not doc:
        return JSONResponse({"error": "Document not found."}, status_code=404)
    body = await _read_json(request)
    title = str(body.get("title", "")).strip()
    if not title:
        return JSONResponse({"error": "Checklist item title is required."}, status_code=400)
    item = add_checklist_item(user["id"], doc_id, title, str(body.get("priority", "medium")), body.get("due_date"))
    return JSONResponse({"item": item}, status_code=201)


async def api_checklist_toggle(request: Request) -> JSONResponse:
    user, err = _require_user(request)
    if err:
        return err
    item_id = request.path_params["item_id"]
    body = await _read_json(request)
    item = toggle_checklist_item(user["id"], item_id, bool(body.get("is_done", False)))
    if not item:
        return JSONResponse({"error": "Checklist item not found."}, status_code=404)
    return JSONResponse({"item": item})


async def api_compare(request: Request) -> JSONResponse:
    user, err = _require_user(request)
    if err:
        return err
    body = await _read_json(request)
    doc_a_id = str(body.get("doc_a_id", "")).strip()
    doc_b_id = str(body.get("doc_b_id", "")).strip()
    if not doc_a_id or not doc_b_id or doc_a_id == doc_b_id:
        return JSONResponse({"error": "Please select two different documents to compare."}, status_code=400)

    doc_a = get_document(user["id"], doc_a_id, include_text=True)
    doc_b = get_document(user["id"], doc_b_id, include_text=True)
    if not doc_a or not doc_b:
        return JSONResponse({"error": "One or both selected documents were not found."}, status_code=404)

    pages_a = get_document_pages(user["id"], doc_a_id) or [{"page_number": 1, "text": doc_a["full_text"]}]
    pages_b = get_document_pages(user["id"], doc_b_id) or [{"page_number": 1, "text": doc_b["full_text"]}]
    result = compare_documents(pages_a, doc_a["file_name"], pages_b, doc_b["file_name"])
    saved = save_comparison(user["id"], doc_a_id, doc_b_id, result)
    log_activity(user["id"], "Documents Compared", f"Compared {doc_a['file_name']} vs {doc_b['file_name']}", document_id=doc_a_id)
    return JSONResponse({"comparison_id": saved["id"], "result": result})


async def api_comparisons_list(request: Request) -> JSONResponse:
    user, err = _require_user(request)
    if err:
        return err
    return JSONResponse({"comparisons": list_comparisons(user["id"])})


async def api_decision(request: Request) -> JSONResponse:
    user, err = _require_user(request)
    if err:
        return err
    body = await _read_json(request)
    doc_id = str(body.get("doc_id", "")).strip()
    priority = str(body.get("priority", "")).strip()
    doc = get_document(user["id"], doc_id, include_text=True)
    if not doc:
        return JSONResponse({"error": "Document not found."}, status_code=404)
    pages = get_document_pages(user["id"], doc_id) or [{"page_number": 1, "text": doc["full_text"]}]
    analysis = get_analysis(user["id"], doc_id) or {}
    brief = generate_decision_brief(
        pages,
        summary=analysis.get("summary"),
        entities=analysis.get("entities"),
        clauses=analysis.get("clauses"),
        risks=analysis.get("risks"),
        user_priority=priority,
    )
    log_activity(user["id"], "Decision Brief Generated", f"Reviewed options for {doc['file_name']}", document_id=doc_id)
    return JSONResponse({"decision": brief, "file_name": doc["file_name"]})


# =========================================================
# SPA CATCH-ALL
# =========================================================

async def serve_spa(request: Request) -> Response:
    index_path = PUBLIC_DIR / "index.html"
    if index_path.is_file():
        return FileResponse(index_path, media_type="text/html; charset=utf-8")
    return JSONResponse({"error": "Frontend assets not found."}, status_code=500)


routes = [
    Route("/api/health", api_health, methods=["GET"]),
    Route("/api/auth/me", api_auth_me, methods=["GET"]),
    Route("/api/auth/signup", api_auth_signup, methods=["POST"]),
    Route("/api/auth/login", api_auth_login, methods=["POST"]),
    Route("/api/auth/logout", api_auth_logout, methods=["POST"]),
    Route("/api/auth/forgot-password", api_auth_forgot, methods=["POST"]),
    Route("/api/auth/reset-password", api_auth_reset, methods=["POST"]),
    Route("/api/dashboard", api_dashboard, methods=["GET"]),
    Route("/api/profile", api_profile_update, methods=["PATCH"]),
    Route("/api/profile/password", api_profile_password, methods=["POST"]),
    Route("/api/settings", api_settings_get, methods=["GET"]),
    Route("/api/activity", api_activity, methods=["GET"]),
    Route("/api/account/export", api_account_export, methods=["GET"]),
    Route("/api/documents", api_documents_list, methods=["GET"]),
    Route("/api/documents/upload", api_documents_upload, methods=["POST"]),
    Route("/api/documents/seed-samples", api_documents_seed, methods=["POST"]),
    Route("/api/documents/{doc_id}", api_document_detail, methods=["GET"]),
    Route("/api/documents/{doc_id}", api_document_update, methods=["PATCH"]),
    Route("/api/documents/{doc_id}", api_document_delete, methods=["DELETE"]),
    Route("/api/documents/{doc_id}/download", api_document_download, methods=["GET"]),
    Route("/api/documents/{doc_id}/analyze", api_document_analyze, methods=["POST"]),
    Route("/api/documents/{doc_id}/report", api_document_report, methods=["GET"]),
    Route("/api/documents/{doc_id}/chat", api_chat_get, methods=["GET"]),
    Route("/api/documents/{doc_id}/chat", api_chat_post, methods=["POST"]),
    Route("/api/documents/{doc_id}/chat", api_chat_clear, methods=["DELETE"]),
    Route("/api/documents/{doc_id}/checklists", api_checklist_add, methods=["POST"]),
    Route("/api/checklists/{item_id}", api_checklist_toggle, methods=["PATCH"]),
    Route("/api/compare", api_compare, methods=["POST"]),
    Route("/api/comparisons", api_comparisons_list, methods=["GET"]),
    Route("/api/decision", api_decision, methods=["POST"]),
    Mount("/assets", app=StaticFiles(directory=str(PUBLIC_DIR)), name="assets"),
    Route("/", serve_spa, methods=["GET"]),
    Route("/{path:path}", serve_spa, methods=["GET"]),
]

app = Starlette(debug=False, routes=routes)
app.add_middleware(SecurityHeadersMiddleware)
