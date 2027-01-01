"""DOCUVISTA AI — Upgraded Streamlit Companion App.

Preserves the original Streamlit workspace experience while wiring EVERY feature
(auth, SQLite persistence, extraction, RuleTrace, grounded chat, Risk Inspector,
Compare Documents, Decision Assistant, multilingual explanations, and exports)
to the real shared backend modules.

For the full SaaS landing page + responsive web app, run:
    python web_server.py
"""

from __future__ import annotations

import base64
import html
from pathlib import Path

import streamlit as st

from backend.auth_service import (
    AuthError,
    authenticate_user,
    request_password_reset,
    reset_password_with_token,
    signup_user,
    update_profile,
)
from backend.chat_service import answer_document_question
from backend.comparator import compare_documents
from backend.db import (
    add_chat_message,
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
    list_documents,
    log_activity,
    new_id,
    replace_checklists,
    replace_ruletrace,
    save_analysis,
    save_comparison,
    toggle_checklist_item,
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

SAMPLES_DIR = BASE_DIR / "sample_documents"
init_db()

st.set_page_config(
    page_title="DOCUVISTA AI",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded",
)

# =====================================================
# SESSION STATE
# =====================================================

defaults = {
    "user": None,
    "page": "Dashboard",
    "language": "English",
    "selected_doc_id": None,
}
for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value

LOGO_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 160">
<defs>
<linearGradient id="logoGrad" x1="0" y1="0" x2="1" y2="1">
<stop offset="0%" stop-color="#0ea5e9"/>
<stop offset="100%" stop-color="#8b5cf6"/>
</linearGradient>
</defs>
<rect x="14" y="14" width="132" height="132" rx="34" fill="url(#logoGrad)"/>
<path d="M48 34h43l21 21v71H48z" fill="white"/>
<path d="M91 34v21h21" fill="none" stroke="#bae6fd" stroke-width="5"/>
<path d="M64 88l13 13 24-25" fill="none" stroke="#0284c7" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/>
</svg>
"""
LOGO = "data:image/svg+xml;base64," + base64.b64encode(LOGO_SVG.encode()).decode()

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
html, body, [class*="css"] { font-family: Inter, sans-serif; }
.stApp {
  background:
    radial-gradient(ellipse at 10% 10%, rgba(56,189,248,.16), transparent 38%),
    radial-gradient(ellipse at 90% 10%, rgba(167,139,250,.16), transparent 40%),
    linear-gradient(135deg,#f4fbff,#f8f6ff 55%,#f2f9ff);
  color: #11244c;
}
section[data-testid="stSidebar"] {
  background: linear-gradient(180deg,#eef8ff,#f4f0ff);
  border-right: 1px solid #d9e5f6;
}
.dv-card {
  background: rgba(255,255,255,.92); border: 1px solid #d9e5f6;
  border-radius: 16px; padding: 16px 18px; margin-bottom: 12px;
  box-shadow: 0 4px 16px rgba(17,36,76,.05);
}
.dv-hero {
  background: linear-gradient(115deg,#e7f6ff,#f3eeff,#ffffff);
  border: 1px solid #d9e5f6; border-radius: 20px; padding: 22px 24px; margin-bottom: 18px;
}
.dv-quote {
  background: #f4f8ff; border-left: 4px solid #8b5cf6; padding: 10px 13px;
  border-radius: 0 10px 10px 0; font-size: 13px; margin: 8px 0;
}
</style>
""", unsafe_allow_html=True)

LANGUAGES = [l["name"] for l in settings.SUPPORTED_LANGUAGES]
NAV_ITEMS = [
    "Dashboard",
    "Upload Documents",
    "Document Intelligence",
    "RuleTrace",
    "AI Document Chat",
    "Risk Inspector",
    "Compare Documents",
    "Decision Assistant",
    "My History",
    "My Profile",
    "Settings & Privacy",
]


def go_to(page: str) -> None:
    st.session_state.page = page
    st.rerun()


def ingest_bytes(user: dict, data: bytes, file_name: str, target_language: str, allow_dup: bool = False) -> dict:
    extracted = extract_document_bytes(data, file_name)
    dup = find_duplicate_document(user["id"], extracted["sha256_hash"])
    if dup and not allow_dup:
        return {"status": "duplicate", "file_name": file_name, "duplicate_of": dup}

    analysis = analyze_document_pages(extracted["pages"], target_language=target_language)
    doc_id = new_id()
    user_dir = settings.upload_dir / user["id"]
    user_dir.mkdir(parents=True, exist_ok=True)
    saved_path = user_dir / f"{doc_id}{extracted['file_ext']}"
    saved_path.write_bytes(data)

    doc = create_document_record(
        user_id=user["id"],
        doc_id=doc_id,
        file_name=extracted["file_name"],
        original_file_name=extracted["file_name"],
        mime_type=extracted["mime_type"],
        file_ext=extracted["file_ext"],
        file_size=extracted["file_size"],
        sha256_hash=extracted["sha256_hash"],
        storage_path=str(saved_path),
        category=analysis["category"],
        status=analysis["status"],
        pages=extracted["pages"],
        full_text=extracted["full_text"],
        word_count=extracted["word_count"],
        char_count=extracted["char_count"],
        processing_engine=analysis["engine_used"],
    )
    save_analysis(user["id"], doc_id, analysis, target_language=target_language)
    replace_ruletrace(user["id"], doc_id, analysis["ruletrace"])
    replace_checklists(user["id"], doc_id, analysis["checklist"])
    log_activity(user["id"], "Document Processed", f"Uploaded {doc['file_name']} ({doc['category']})", document_id=doc_id)
    st.session_state.selected_doc_id = doc_id
    return {"status": "processed", "document": doc, "warnings": extracted["warnings"]}


def pick_document(user: dict, key_prefix: str) -> dict | None:
    docs = list_documents(user["id"])
    if not docs:
        st.warning("Upload a document or load sample documents first.")
        if st.button("Go to Upload Documents", key=f"{key_prefix}_go_up"):
            go_to("Upload Documents")
        return None
    id_list = [d["id"] for d in docs]
    labels = {d["id"]: f"{d['file_name']} ({d['category']})" for d in docs}
    default_idx = id_list.index(st.session_state.selected_doc_id) if st.session_state.selected_doc_id in id_list else 0
    chosen = st.selectbox("Select document", id_list, index=default_idx, format_func=lambda i: labels[i], key=f"{key_prefix}_doc")
    st.session_state.selected_doc_id = chosen
    return get_document(user["id"], chosen, include_text=True)


def auth_view() -> None:
    left, right = st.columns([1.08, 1])
    with left:
        st.markdown(f'<img src="{LOGO}" width="78">', unsafe_allow_html=True)
        st.markdown("# DOCUVISTA AI")
        st.markdown("### Understand Every Document. Make Better Decisions.")
        st.write(
            "AI-powered multilingual document intelligence with RuleTrace source citations, "
            "Risk Inspector contradiction detection, side-by-side comparison, grounded AI chat, "
            "and structured decision briefs."
        )
        caps = settings.public_capabilities()
        st.info(f"Active Engine: {caps['ai_label']} · Persistence: {caps['db_mode']}")
        st.caption("Tip: Run `python web_server.py` for the full SaaS landing page and responsive web interface.")

    with right:
        t_in, t_up, t_reset = st.tabs(["Sign In", "Create Account", "Reset Password"])
        with t_in:
            email = st.text_input("Email address", key="li_email")
            password = st.text_input("Password", type="password", key="li_pw")
            if st.button("Sign In", use_container_width=True, type="primary"):
                try:
                    st.session_state.user = authenticate_user(email, password)
                    st.session_state.language = st.session_state.user.get("preferred_language", "English")
                    st.session_state.page = "Dashboard"
                    st.rerun()
                except AuthError as exc:
                    st.error(str(exc))

        with t_up:
            su_name = st.text_input("Full name", key="su_name")
            su_email = st.text_input("Email address", key="su_email")
            su_role = st.selectbox("Role", ["Student", "College Administrator", "Government User", "Employee", "Small Business", "General Public"], key="su_role")
            su_lang = st.selectbox("Preferred language", LANGUAGES, key="su_lang")
            su_pw = st.text_input("Password (min 8 chars, letter + number)", type="password", key="su_pw")
            seed = st.checkbox("Preload 3 sample documents", value=True)
            if st.button("Create Account", use_container_width=True, type="primary"):
                try:
                    u = signup_user(email=su_email, password=su_pw, full_name=su_name, role_type=su_role, preferred_language=su_lang)
                    if seed:
                        for fname in ("rental_agreement.txt", "rental_agreement_v2.txt", "scholarship_notice.txt"):
                            p = SAMPLES_DIR / fname
                            if p.is_file():
                                ingest_bytes(u, p.read_bytes(), fname, "English")
                    st.session_state.user = u
                    st.session_state.language = su_lang
                    st.session_state.page = "Dashboard"
                    st.rerun()
                except AuthError as exc:
                    st.error(str(exc))

        with t_reset:
            fp_email = st.text_input("Registered email", key="fp_email")
            if st.button("Request Reset Token"):
                try:
                    res = request_password_reset(fp_email)
                    st.info(res["message"])
                    if res.get("dev_reset_token"):
                        st.code(res["dev_reset_token"])
                except AuthError as exc:
                    st.error(str(exc))
            rt_tok = st.text_input("Reset token", key="rt_tok")
            rt_pw = st.text_input("New password", type="password", key="rt_pw")
            if st.button("Reset Password"):
                try:
                    res = reset_password_with_token(rt_tok, rt_pw)
                    st.success(res["message"])
                except AuthError as exc:
                    st.error(str(exc))


def sidebar(user: dict) -> None:
    with st.sidebar:
        st.markdown(f'<img src="{LOGO}" width="48">', unsafe_allow_html=True)
        st.markdown("### DOCUVISTA AI")
        st.caption(f"Signed in as **{user['full_name']}** ({user['role_type']})")
        st.divider()
        for name in NAV_ITEMS:
            if st.button(name, key=f"nav_{name}", use_container_width=True, type="primary" if st.session_state.page == name else "secondary"):
                go_to(name)
        st.divider()
        if st.button("Sign Out", use_container_width=True):
            st.session_state.user = None
            st.session_state.selected_doc_id = None
            st.session_state.page = "Dashboard"
            st.rerun()


def page_dashboard(user: dict) -> None:
    stats = get_dashboard_stats(user["id"])
    st.markdown(
        f'<div class="dv-hero"><h2>Welcome back, {html.escape(user["full_name"])}! ✨</h2>'
        f'<p>Your intelligent document workspace — powered by verified RuleTrace evidence.</p></div>',
        unsafe_allow_html=True,
    )
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Documents Processed", stats["total_documents"], f"{stats['total_pages']} pages")
    c2.metric("RuleTrace Evidence", stats["evidence_count"])
    c3.metric("High-Priority Flags", stats["risk_breakdown"]["high"])
    c4.metric("Checklist Done", f"{stats['checklist_done']}/{stats['checklist_total']}")

    if stats["total_documents"] == 0:
        if st.button("Load 3 Sample Documents"):
            for fname in ("rental_agreement.txt", "rental_agreement_v2.txt", "scholarship_notice.txt"):
                p = SAMPLES_DIR / fname
                if p.is_file():
                    ingest_bytes(user, p.read_bytes(), fname, "English")
            st.rerun()

    col_l, col_r = st.columns(2)
    with col_l:
        st.markdown("#### Upcoming & Key Deadlines")
        for d in stats["upcoming_deadlines"][:6]:
            st.markdown(f'<div class="dv-card"><strong>{html.escape(d.get("date_text",""))}</strong> · {html.escape(d.get("label",""))}<br><small>{html.escape(d.get("file_name",""))} (Page {d.get("page_number",1)})</small></div>', unsafe_allow_html=True)
    with col_r:
        st.markdown("#### High-Priority Alerts")
        for a in stats["high_alerts"][:5]:
            st.markdown(f'<div class="dv-card" style="border-left:4px solid #e11d48;"><strong>{html.escape(a["title"])}</strong><br><small>{html.escape(a["file_name"])} · Page {a.get("page_number",1)}</small></div>', unsafe_allow_html=True)


def page_upload(user: dict) -> None:
    st.markdown("### Upload Documents")
    lang = st.selectbox("Default explanation language", LANGUAGES, index=LANGUAGES.index(st.session_state.language) if st.session_state.language in LANGUAGES else 0)
    allow_dup = st.checkbox("Allow duplicate uploads", value=False)
    files = st.file_uploader("Upload PDF, DOCX, TXT, MD, CSV, or image files", type=["pdf", "docx", "txt", "md", "csv", "png", "jpg", "jpeg", "webp"], accept_multiple_files=True)
    if files and st.button("Process & Analyze", type="primary"):
        for f in files:
            try:
                res = ingest_bytes(user, f.getvalue(), f.name, lang, allow_dup=allow_dup)
                if res["status"] == "duplicate":
                    st.warning(f"Duplicate skipped: {f.name}")
                else:
                    st.success(f"Processed {res['document']['file_name']} ({res['document']['category']})")
            except Exception as exc:
                st.error(f"{f.name}: {exc}")


def page_intelligence(user: dict) -> None:
    st.markdown("### Document Intelligence")
    doc = pick_document(user, "intel")
    if not doc:
        return
    lang = st.selectbox("Explanation language", LANGUAGES, index=LANGUAGES.index(st.session_state.language) if st.session_state.language in LANGUAGES else 0)
    if st.button("Run / Switch Language"):
        pages = get_document_pages(user["id"], doc["id"]) or [{"page_number": 1, "text": doc["full_text"]}]
        analysis = analyze_document_pages(pages, target_language=lang)
        save_analysis(user["id"], doc["id"], analysis, target_language=lang)
        replace_ruletrace(user["id"], doc["id"], analysis["ruletrace"])
        replace_checklists(user["id"], doc["id"], analysis["checklist"])
        st.session_state.language = lang
        st.success(f"Updated analysis in {lang}.")

    analysis = get_analysis(user["id"], doc["id"], target_language=lang) or {}
    ruletrace = get_ruletrace(user["id"], doc["id"])
    checklists = get_checklists(user["id"], doc["id"])
    t1, t2, t3, t4, t5 = st.tabs(["Summary", "Plain Explanations", "Multilingual", "Checklist", "Exports"])
    with t1:
        st.write(analysis.get("summary", {}).get("overview", ""))
        for kp in analysis.get("summary", {}).get("key_points", []):
            st.markdown(f"- {kp}")
    with t2:
        for e in analysis.get("simple_explanations", []):
            st.markdown(f'<div class="dv-card"><strong>{html.escape(e["category"])}</strong> ({html.escape(e["source_reference"])})<div class="dv-quote">{html.escape(e["original_statement"])}</div><p><b>Plain:</b> {html.escape(e["simple_explanation"])}</p><p><b>Action:</b> {html.escape(e["required_action"])}</p></div>', unsafe_allow_html=True)
    with t3:
        st.caption(f"Mode: {analysis.get('translation_mode','original')}")
        st.text_area("Localized output", value=analysis.get("translation", ""), height=260)
    with t4:
        for item in checklists:
            checked = st.checkbox(item["title"], value=item["is_done"], key=f"cl_{item['id']}")
            if checked != item["is_done"]:
                toggle_checklist_item(user["id"], item["id"], checked)
                st.rerun()
    with t5:
        st.download_button("Download HTML Report", export_report_html(doc, analysis, ruletrace), file_name=f"{Path(doc['file_name']).stem}-report.html", mime="text/html")
        st.download_button("Download TXT Report", export_report_txt(doc, analysis, ruletrace), file_name=f"{Path(doc['file_name']).stem}-report.txt", mime="text/plain")
        st.download_button("Download JSON", export_report_json(doc, analysis, ruletrace), file_name=f"{Path(doc['file_name']).stem}-report.json", mime="application/json")
        st.download_button("Download Deadlines (.ics)", export_deadlines_ics(doc["file_name"], analysis.get("deadlines", [])), file_name=f"{Path(doc['file_name']).stem}-deadlines.ics", mime="text/calendar")


def page_ruletrace(user: dict) -> None:
    st.markdown("### RuleTrace Evidence")
    doc = pick_document(user, "rt")
    if not doc:
        return
    for ev in get_ruletrace(user["id"], doc["id"]):
        st.markdown(
            f'<div class="dv-card"><strong>[{html.escape(ev["category"])}] {html.escape(ev["label"])}</strong> · Page {ev["page_number"]} · Confidence {int(ev["confidence"]*100)}% ({html.escape(ev["confidence_label"])})'
            f'<p>{html.escape(ev["extracted_value"])}</p><div class="dv-quote">{html.escape(ev["source_quote"])}</div><small>{html.escape(ev["explanation"])}</small></div>',
            unsafe_allow_html=True,
        )


def page_chat(user: dict) -> None:
    st.markdown("### AI Document Chat")
    doc = pick_document(user, "chat")
    if not doc:
        return
    if st.button("Clear Chat"):
        clear_chat_messages(user["id"], doc["id"])
        st.rerun()
    history = get_chat_messages(user["id"], doc["id"])
    for m in history:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
            for c in m.get("citations", []):
                st.caption(f"Page {c['page_number']}: {c['quote']}")
    q = st.chat_input("Ask a question grounded in your document…")
    if q:
        pages = get_document_pages(user["id"], doc["id"]) or [{"page_number": 1, "text": doc["full_text"]}]
        add_chat_message(user["id"], doc["id"], "user", q)
        res = answer_document_question(pages, q, doc_name=doc["file_name"], history=history, language=user.get("preferred_language", "English"))
        add_chat_message(user["id"], doc["id"], "assistant", res["answer"], citations=res["citations"], follow_ups=res["follow_ups"], grounded=res["grounded"])
        st.rerun()


def page_risks(user: dict) -> None:
    st.markdown("### Risk Inspector")
    st.info("Automated informational flags — not legal advice or definitive legal conclusions.")
    doc = pick_document(user, "rk")
    if not doc:
        return
    analysis = get_analysis(user["id"], doc["id"]) or {}
    for r in analysis.get("risks", []):
        color = "#e11d48" if r["severity"] == "HIGH" else "#f59e0b" if r["severity"] == "MEDIUM" else "#0ea5e9"
        st.markdown(
            f'<div class="dv-card" style="border-left:4px solid {color};"><strong>[{html.escape(r["severity"])}] {html.escape(r["category"])}</strong> · Page {r["page_number"]}'
            f'<div class="dv-quote">{html.escape(r["source_quote"])}</div>'
            f'<p><b>Why flagged:</b> {html.escape(r["why_flagged"])}</p>'
            f'<p><b>Missing info:</b> {html.escape(r["missing_info"])}</p>'
            f'<p><b>Question to ask:</b> {html.escape(r["suggested_question"])}</p></div>',
            unsafe_allow_html=True,
        )


def page_compare(user: dict) -> None:
    st.markdown("### Compare Documents")
    docs = list_documents(user["id"])
    if len(docs) < 2:
        st.warning("Upload at least 2 documents to compare.")
        return
    labels = {d["id"]: d["file_name"] for d in docs}
    c1, c2 = st.columns(2)
    a_id = c1.selectbox("Document A", [d["id"] for d in docs], format_func=lambda i: labels[i])
    b_id = c2.selectbox("Document B", [d["id"] for d in docs], index=1, format_func=lambda i: labels[i])
    if st.button("Compare Side-by-Side", type="primary"):
        if a_id == b_id:
            st.warning("Choose two different documents.")
            return
        da = get_document(user["id"], a_id, include_text=True)
        db = get_document(user["id"], b_id, include_text=True)
        pa = get_document_pages(user["id"], a_id) or [{"page_number": 1, "text": da["full_text"]}]
        pb = get_document_pages(user["id"], b_id) or [{"page_number": 1, "text": db["full_text"]}]
        res = compare_documents(pa, da["file_name"], pb, db["file_name"])
        save_comparison(user["id"], a_id, b_id, res)
        st.metric("Similarity", f"{res['summary']['similarity_percent']}%")
        for m in res["modified"]:
            st.markdown(f"**{m['heading']}** ({m['change_type']})")
            lc, rc = st.columns(2)
            lc.error(m["before"])
            rc.success(m["after"])


def page_decision(user: dict) -> None:
    st.markdown("### Decision Assistant")
    doc = pick_document(user, "dec")
    if not doc:
        return
    priority = st.text_input("What matters most to you?", placeholder="e.g. deposit refund, penalty, deadline…")
    pages = get_document_pages(user["id"], doc["id"]) or [{"page_number": 1, "text": doc["full_text"]}]
    analysis = get_analysis(user["id"], doc["id"]) or {}
    brief = generate_decision_brief(pages, summary=analysis.get("summary"), entities=analysis.get("entities"), clauses=analysis.get("clauses"), risks=analysis.get("risks"), user_priority=priority)
    st.info(brief["guidance_note"])
    st.markdown("#### 1. What Is This Document?")
    st.write(brief["what_is_it"])
    st.markdown("#### 2. Missing Information")
    for m in brief["missing_information"]:
        st.markdown(f"- {m}")
    st.markdown("#### 3. What to Verify")
    for q in brief["what_to_verify"]:
        st.markdown(f"- {q}")


def page_history(user: dict) -> None:
    st.markdown("### My Document History")
    for d in list_documents(user["id"]):
        c1, c2 = st.columns([4, 1])
        c1.markdown(f"**{d['file_name']}** · {d['category']} · {d['page_count']}p · {d['status']}")
        if c2.button("Delete", key=f"del_{d['id']}"):
            delete_document_record(user["id"], d["id"])
            st.rerun()
    st.divider()
    st.markdown("#### Activity Log")
    for a in list_activity(user["id"], limit=30):
        st.caption(f"{a['created_at']} — **{a['action']}**: {a['detail']}")


def page_profile(user: dict) -> None:
    st.markdown("### My Profile")
    name = st.text_input("Display name", value=user["full_name"])
    lang = st.selectbox("Preferred language", LANGUAGES, index=LANGUAGES.index(user["preferred_language"]) if user["preferred_language"] in LANGUAGES else 0)
    if st.button("Save Profile"):
        st.session_state.user = update_profile(user["id"], full_name=name, preferred_language=lang)
        st.session_state.language = lang
        st.success("Profile updated.")


def page_settings(user: dict) -> None:
    st.markdown("### Settings & Privacy")
    st.json({"capabilities": settings.public_capabilities(), "supabase": get_supabase_status()})


if not st.session_state.user:
    auth_view()
else:
    user = st.session_state.user
    sidebar(user)
    pg = st.session_state.page
    if pg == "Dashboard":
        page_dashboard(user)
    elif pg == "Upload Documents":
        page_upload(user)
    elif pg == "Document Intelligence":
        page_intelligence(user)
    elif pg == "RuleTrace":
        page_ruletrace(user)
    elif pg == "AI Document Chat":
        page_chat(user)
    elif pg == "Risk Inspector":
        page_risks(user)
    elif pg == "Compare Documents":
        page_compare(user)
    elif pg == "Decision Assistant":
        page_decision(user)
    elif pg == "My History":
        page_history(user)
    elif pg == "My Profile":
        page_profile(user)
    elif pg == "Settings & Privacy":
        page_settings(user)
