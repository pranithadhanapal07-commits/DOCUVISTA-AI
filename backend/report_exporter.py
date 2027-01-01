"""Downloadable summary report & deadline calendar (.ics) exporter for DOCUVISTA AI."""

from __future__ import annotations

import html
import json
import re
from datetime import datetime, timezone
from typing import Any


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""))


def export_report_txt(doc: dict[str, Any], analysis: dict[str, Any], ruletrace: list[dict[str, Any]]) -> str:
    summary = analysis.get("summary", {})
    deadlines = analysis.get("deadlines", [])
    risks = analysis.get("risks", [])
    clauses = analysis.get("clauses", [])
    decision = analysis.get("decision", {})

    lines = [
        "=============================================================",
        "DOCUVISTA AI — INTELLIGENT DOCUMENT ANALYSIS REPORT",
        "=============================================================",
        f"Document: {doc.get('file_name', 'Document')}",
        f"Category: {doc.get('category', 'General')}",
        f"Pages: {doc.get('page_count', 1)} | Words: {doc.get('word_count', 0)}",
        f"Language: {analysis.get('target_language', 'English')} | Engine: {analysis.get('engine_used', 'local_evidence_engine')}",
        f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        "",
        "1. EXECUTIVE OVERVIEW",
        "---------------------",
        summary.get("overview", "No overview available."),
        "",
        "Key Points:",
    ]
    for pt in summary.get("key_points", []):
        lines.append(f"  * {pt}")

    lines.extend(["", "2. IMPORTANT DATES & DEADLINES", "------------------------------"])
    if deadlines:
        for d in deadlines:
            lines.append(f"  - {d.get('date_text')} | {d.get('label')} (Page {d.get('page_number')})")
            lines.append(f"    {d.get('context')}")
    else:
        lines.append("  No dates or deadlines detected.")

    lines.extend(["", "3. RISK INSPECTOR FLAGS (INFORMATIONAL, NOT LEGAL ADVICE)", "---------------------------------------------------------"])
    if risks:
        for r in risks:
            lines.append(f"  [{r.get('severity')}] {r.get('category')} (Page {r.get('page_number')})")
            lines.append(f"    Why flagged: {r.get('why_flagged')}")
            lines.append(f"    Source: {r.get('source_quote')}")
            lines.append(f"    Verify: {r.get('suggested_question')}")
    else:
        lines.append("  No risk flags identified.")

    lines.extend(["", "4. KEY CLAUSES & PLAIN EXPLANATIONS", "-----------------------------------"])
    for c in clauses:
        lines.append(f"  [{c.get('category')}] (Page {c.get('page_number')})")
        lines.append(f"    Original: {c.get('exact_wording')}")
        lines.append(f"    Plain:    {c.get('simple_explanation')}")
        lines.append(f"    Action:   {c.get('required_action')}")

    lines.extend(["", "5. RULETRACE VERIFIED EVIDENCE", "------------------------------"])
    for ev in ruletrace[:25]:
        lines.append(
            f"  - [{ev.get('category')}] {ev.get('label')}: {ev.get('extracted_value')} "
            f"(Page {ev.get('page_number')}, Confidence {int(float(ev.get('confidence', 0)) * 100)}%)"
        )

    lines.extend(["", "6. DECISION BRIEF — QUESTIONS TO VERIFY", "---------------------------------------"])
    for q in decision.get("what_to_verify", []):
        lines.append(f"  ? {q}")

    if analysis.get("target_language", "English").lower() != "english" and analysis.get("translation"):
        lines.extend(["", f"7. MULTILINGUAL EXPLANATION ({analysis.get('target_language')})", "-----------------------------------------", analysis["translation"]])

    lines.extend([
        "",
        "Disclaimer: Automated informational analysis only. This report does not",
        "constitute legal, financial, or professional advice.",
    ])
    return "\n".join(lines)


def export_report_html(doc: dict[str, Any], analysis: dict[str, Any], ruletrace: list[dict[str, Any]]) -> str:
    summary = analysis.get("summary", {})
    deadlines = analysis.get("deadlines", [])
    risks = analysis.get("risks", [])
    clauses = analysis.get("clauses", [])
    decision = analysis.get("decision", {})

    def badge_color(sev: str) -> str:
        s = sev.upper()
        return "#be123c" if s == "HIGH" else "#b45309" if s == "MEDIUM" else "#0369a1"

    dl_rows = "".join(
        f"<tr><td><strong>{_esc(d.get('date_text'))}</strong></td><td>{_esc(d.get('label'))}</td>"
        f"<td>Page {_esc(d.get('page_number'))}</td><td>{_esc(d.get('context'))}</td></tr>"
        for d in deadlines
    ) or "<tr><td colspan='4'>No dates or deadlines detected.</td></tr>"

    risk_cards = "".join(
        f"<div class='card'><div class='row'><span class='badge' style='background:{badge_color(r.get('severity','LOW'))}'>{_esc(r.get('severity'))}</span>"
        f"<strong>{_esc(r.get('category'))}</strong><span class='meta'>Page {_esc(r.get('page_number'))}</span></div>"
        f"<p>{_esc(r.get('concern'))}</p>"
        f"<blockquote>{_esc(r.get('source_quote'))}</blockquote>"
        f"<p class='small'><b>Question to ask:</b> {_esc(r.get('suggested_question'))}</p></div>"
        for r in risks
    ) or "<p>No automated risk flags detected.</p>"

    clause_rows = "".join(
        f"<div class='card'><strong>{_esc(c.get('category'))}</strong> <span class='meta'>Page {_esc(c.get('page_number'))}</span>"
        f"<blockquote>{_esc(c.get('exact_wording'))}</blockquote>"
        f"<p><b>Plain explanation:</b> {_esc(c.get('simple_explanation'))}</p>"
        f"<p class='small'><b>Recommended action:</b> {_esc(c.get('required_action'))}</p></div>"
        for c in clauses
    ) or "<p>No standard clauses extracted.</p>"

    ev_rows = "".join(
        f"<tr><td>{_esc(e.get('category'))}</td><td>{_esc(e.get('label'))}</td>"
        f"<td>{_esc(e.get('extracted_value'))}</td><td>Page {_esc(e.get('page_number'))}</td>"
        f"<td>{int(float(e.get('confidence', 0)) * 100)}%</td></tr>"
        for e in ruletrace[:30]
    ) or "<tr><td colspan='5'>No RuleTrace items recorded.</td></tr>"

    kp_items = "".join(f"<li>{_esc(p)}</li>" for p in summary.get("key_points", []))
    verify_items = "".join(f"<li>{_esc(q)}</li>" for q in decision.get("what_to_verify", []))

    trans_section = ""
    if analysis.get("target_language", "English").lower() != "english" and analysis.get("translation"):
        trans_section = (
            f"<h2>Multilingual Output ({_esc(analysis.get('target_language'))})</h2>"
            f"<div class='card'><pre style='white-space:pre-wrap;font-family:inherit;'>{_esc(analysis.get('translation'))}</pre></div>"
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>DOCUVISTA AI Report — {_esc(doc.get('file_name'))}</title>
<style>
  body {{ font-family: 'Segoe UI', Inter, Arial, sans-serif; color: #162447; background: #f6f9ff; margin: 0; padding: 32px; line-height: 1.55; }}
  .wrap {{ max-width: 920px; margin: auto; background: #fff; border-radius: 18px; padding: 34px 38px; box-shadow: 0 12px 32px rgba(22,36,71,.08); border: 1px solid #dbe7f6; }}
  header {{ border-bottom: 2px solid #e4eefb; padding-bottom: 18px; margin-bottom: 22px; }}
  h1 {{ margin: 0 0 6px; font-size: 26px; color: #102a56; }}
  h2 {{ font-size: 18px; color: #1e3a6e; margin: 26px 0 10px; border-left: 4px solid #38bdf8; padding-left: 10px; }}
  .meta {{ color: #607294; font-size: 13px; }}
  .card {{ background: #f8fbff; border: 1px solid #dbe7f6; border-radius: 12px; padding: 14px 16px; margin-bottom: 12px; }}
  .row {{ display: flex; gap: 10px; align-items: center; margin-bottom: 6px; flex-wrap: wrap; }}
  .badge {{ color: #fff; font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 999px; }}
  blockquote {{ margin: 8px 0; padding: 8px 12px; background: #eef4ff; border-left: 3px solid #7c8cf8; color: #243b6b; font-size: 13px; border-radius: 0 8px 8px 0; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ border: 1px solid #dbe7f6; padding: 8px 10px; text-align: left; vertical-align: top; }}
  th {{ background: #edf5ff; color: #1e3a6e; }}
  .small {{ font-size: 13px; color: #36507e; }}
  .disclaimer {{ margin-top: 26px; padding: 12px 14px; background: #fff7ed; border: 1px solid #fed7aa; border-radius: 10px; color: #9a3412; font-size: 12px; }}
  @media print {{ body {{ background: #fff; padding: 0; }} .wrap {{ box-shadow: none; border: none; }} }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div style="font-size:12px;font-weight:700;letter-spacing:.08em;color:#0284c7;">DOCUVISTA AI · DOCUMENT INTELLIGENCE REPORT</div>
    <h1>{_esc(doc.get('file_name'))}</h1>
    <div class="meta">Category: {_esc(doc.get('category'))} · Pages: {_esc(doc.get('page_count'))} · Words: {_esc(doc.get('word_count'))} · Language: {_esc(analysis.get('target_language','English'))} · Generated {_esc(datetime.now(timezone.utc).strftime('%d %b %Y, %H:%M UTC'))}</div>
  </header>
  <h2>Executive Summary</h2>
  <p>{_esc(summary.get('overview',''))}</p>
  <ul>{kp_items}</ul>
  <h2>Important Dates & Deadlines</h2>
  <table><thead><tr><th>Date</th><th>Type</th><th>Page</th><th>Source Context</th></tr></thead><tbody>{dl_rows}</tbody></table>
  <h2>Risk Inspector Flags</h2>
  {risk_cards}
  <h2>Plain-Language Clauses</h2>
  {clause_rows}
  <h2>RuleTrace Evidence Log</h2>
  <table><thead><tr><th>Category</th><th>Label</th><th>Extracted Value</th><th>Page</th><th>Confidence</th></tr></thead><tbody>{ev_rows}</tbody></table>
  <h2>Questions to Verify Before Deciding</h2>
  <ul>{verify_items}</ul>
  {trans_section}
  <div class="disclaimer"><strong>Disclaimer:</strong> This report is generated by automated document intelligence for informational understanding and does not constitute legal, tax, or financial advice. Always verify critical terms with the issuing organization or a qualified professional.</div>
</div>
</body>
</html>"""


def export_report_json(doc: dict[str, Any], analysis: dict[str, Any], ruletrace: list[dict[str, Any]]) -> str:
    safe_doc = {k: v for k, v in doc.items() if k not in {"full_text", "storage_path", "user_id"}}
    return json.dumps(
        {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "document": safe_doc,
            "analysis": analysis,
            "ruletrace": ruletrace,
        },
        indent=2,
        ensure_ascii=False,
    )


def export_deadlines_ics(doc_name: str, deadlines: list[dict[str, Any]]) -> str:
    """Export exact ISO-dated deadlines into RFC 5545 iCalendar (.ics) format."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//DOCUVISTA AI//Deadline Calendar//EN",
        "CALSCALE:GREGORIAN",
    ]
    clean_doc = re.sub(r"[\r\n]+", " ", doc_name)[:60]
    count = 0
    for idx, dl in enumerate(deadlines):
        iso = dl.get("iso_date")
        if not iso or not re.match(r"^\d{4}-\d{2}-\d{2}$", str(iso)):
            continue
        dt_str = iso.replace("-", "")
        summary = re.sub(r"[\r\n,;]+", " ", f"{dl.get('label', 'Deadline')} — {clean_doc}")[:120]
        desc = re.sub(r"[\r\n]+", " ", str(dl.get("context", "")))[:300]
        lines.extend([
            "BEGIN:VEVENT",
            f"UID:docuvista-{idx}-{dt_str}@docuvista.ai",
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{dt_str}",
            f"SUMMARY:{summary}",
            f"DESCRIPTION:{desc}",
            "END:VEVENT",
        ])
        count += 1
    lines.append("END:VCALENDAR")
    if count == 0:
        return "\r\n".join(lines) + "\r\n"
    return "\r\n".join(lines) + "\r\n"
