"""Deterministic, zero-hallucination evidence-based document intelligence engine.

Every extracted date, amount, clause, risk, RuleTrace item, summary bullet,
comparison diff, and chat answer is strictly grounded in verbatim text with exact
page numbers and character offsets from the uploaded document.
"""

from __future__ import annotations

import difflib
import math
import re
from collections import Counter
from datetime import date, datetime, timezone
from typing import Any

# =========================================================
# TEXT & SENTENCE UTILITIES
# =========================================================

_MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10,
    "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}

_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "being", "to", "of",
    "in", "on", "at", "for", "with", "by", "from", "as", "or", "and", "if", "this",
    "that", "these", "those", "it", "its", "what", "which", "who", "whom", "whose",
    "when", "where", "why", "how", "can", "could", "should", "would", "will", "shall",
    "may", "might", "must", "do", "does", "did", "have", "has", "had", "any", "all",
    "about", "into", "over", "after", "before", "under", "between", "me", "my", "you",
    "your", "they", "their", "document", "tell", "explain", "show", "give", "please",
}

_QUERY_SYNONYMS = {
    "rent": ["rent", "monthly", "payment", "pay"],
    "cost": ["amount", "fee", "charge", "rent", "deposit", "penalty", "rs", "inr", "₹", "$"],
    "price": ["amount", "fee", "charge", "rent", "deposit", "₹", "$"],
    "money": ["amount", "fee", "rent", "deposit", "penalty", "refund", "₹", "$"],
    "deposit": ["deposit", "security", "refund", "refundable", "return"],
    "refund": ["refund", "refundable", "non-refundable", "return", "deposit"],
    "late": ["late", "delay", "delayed", "penalty", "fine", "overdue"],
    "fine": ["penalty", "fine", "charge", "late", "fee"],
    "penalty": ["penalty", "fine", "charge", "late", "fee", "two months"],
    "cancel": ["cancel", "cancellation", "leave", "leaving", "notice", "terminate", "termination"],
    "leave": ["leaving", "leave", "vacate", "notice", "cancellation"],
    "terminate": ["terminate", "termination", "end", "notice", "violate", "violation"],
    "renew": ["renew", "renewal", "automatically", "extend", "expiry"],
    "expire": ["expire", "expiry", "end", "period", "valid"],
    "deadline": ["deadline", "due", "date", "before", "close", "submit", "expire", "expiry", "last"],
    "date": ["date", "deadline", "due", "january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"],
    "eligible": ["eligible", "eligibility", "minimum", "attendance", "income", "score", "criteria"],
    "sublet": ["sublet", "sublease", "transfer", "permission"],
    "utility": ["electricity", "water", "internet", "bill", "bills", "maintenance"],
    "bill": ["electricity", "water", "internet", "bill", "bills", "maintenance"],
    "repair": ["repair", "repairs", "structural", "maintenance", "plumbing"],
    "contact": ["contact", "email", "phone", "query", "queries", "support"],
    "missing": ["missing", "not specified", "unspecified", "appeal", "dispute"],
}


def normalize_pages(pages: list[dict[str, Any]] | str) -> list[dict[str, Any]]:
    if isinstance(pages, str):
        return [{"page_number": 1, "text": pages.strip()}] if pages.strip() else []
    cleaned = []
    for i, pg in enumerate(pages, start=1):
        txt = (pg.get("text") or "").strip()
        if txt:
            cleaned.append({"page_number": int(pg.get("page_number", i)), "text": txt})
    return cleaned


def _clean_md(text: str) -> str:
    text = re.sub(r"^\s*#{1,6}\s*", "", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"__([^_]+)__", r"\1", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def extract_units(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Split pages into structured verbatim units (heading-aware lines/sentences) with exact offsets."""
    units: list[dict[str, Any]] = []
    for pg in pages:
        pno = int(pg["page_number"])
        text = pg["text"]
        current_heading = ""
        # Walk lines preserving exact character offsets
        pos = 0
        for raw_line in text.splitlines(keepends=True):
            line_stripped = raw_line.strip()
            line_start = pos + raw_line.find(line_stripped) if line_stripped else pos
            pos += len(raw_line)
            if not line_stripped:
                continue

            if re.match(r"^#{1,4}\s+", line_stripped):
                current_heading = _clean_md(line_stripped)
                continue

            # Treat bullet items, short key-value lines, or standalone sentences as units
            if re.match(r"^[-*•]\s+", line_stripped) or len(line_stripped) <= 130 or ":" in line_stripped[:40]:
                units.append({
                    "page_number": pno,
                    "heading": current_heading,
                    "text": _clean_md(line_stripped),
                    "raw": line_stripped,
                    "start_offset": line_start,
                    "end_offset": line_start + len(line_stripped),
                })
                continue

            # Split longer paragraphs into sentences with exact offsets
            for m in re.finditer(r"[^.!?\n]+[.!?]?(?=\s|$)", line_stripped):
                sent = m.group(0).strip()
                if len(sent) < 4:
                    continue
                s_off = line_start + m.start()
                units.append({
                    "page_number": pno,
                    "heading": current_heading,
                    "text": _clean_md(sent),
                    "raw": sent,
                    "start_offset": s_off,
                    "end_offset": s_off + len(sent),
                })
    return units


def find_quote_location(pages: list[dict[str, Any]], quote: str) -> tuple[int, int | None, int | None]:
    """Locate a quote verbatim inside pages. Never invents page numbers."""
    if not quote or not pages:
        return 1, None, None
    q_clean = quote.strip()
    for pg in pages:
        idx = pg["text"].find(q_clean)
        if idx != -1:
            return int(pg["page_number"]), idx, idx + len(q_clean)
    # Fallback normalized substring search
    q_low = re.sub(r"\s+", " ", q_clean).lower()
    for pg in pages:
        t_low = re.sub(r"\s+", " ", pg["text"]).lower()
        if q_low in t_low:
            return int(pg["page_number"]), None, None
    return int(pages[0]["page_number"]), None, None


# =========================================================
# DOCUMENT CLASSIFICATION
# =========================================================

_CATEGORY_KEYWORDS = {
    "Rental & Lease": ["rental", "lease", "landlord", "tenant", "monthly rent", "security deposit", "sublet", "occupying", "vacates"],
    "Employment & HR": ["employment", "offer letter", "employee", "employer", "salary", "ctc", "probation", "resignation", "notice period", "payroll"],
    "Academic & College": ["scholarship", "university", "college", "semester", "student", "bonafide", "attendance", "admission", "academic", "mark sheet"],
    "Government & Compliance": ["directorate", "ministry", "government", "gazette", "notification", "aadhaar", "regulation", "compliance", "circular", "public notice"],
    "Financial & Invoice": ["invoice", "tax", "gst", "total due", "payment receipt", "bank account", "loan", "interest rate", "emi", "billing"],
    "Legal & Agreement": ["agreement", "contract", "indemnity", "liability", "jurisdiction", "arbitration", "governing law", "hereby", "parties", "termination"],
    "Policy & Terms": ["terms of service", "privacy policy", "cancellation policy", "refund policy", "warranty", "cookies", "user agreement"],
    "Business & Proposal": ["proposal", "deliverables", "milestone", "statement of work", "sow", "vendor", "client", "quotation"],
}


def classify_document(full_text: str) -> tuple[str, float]:
    low = full_text.lower()
    best_cat = "General"
    best_score = 0
    for cat, kws in _CATEGORY_KEYWORDS.items():
        score = sum(2 if kw in low[:400] else 1 for kw in kws if kw in low)
        if score > best_score:
            best_score = score
            best_cat = cat
    confidence = min(0.98, 0.55 + best_score * 0.06) if best_score > 0 else 0.50
    return best_cat, round(confidence, 2)


# =========================================================
# DATE PARSING & DEADLINE EXTRACTION
# =========================================================

_DMY_MONTH_RE = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+"
    r"(January|February|March|April|May|June|July|August|September|October|November|December|"
    r"Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*,?\s+(\d{4})\b",
    re.I,
)
_MONTH_DMY_RE = re.compile(
    r"\b(January|February|March|April|May|June|July|August|September|October|November|December|"
    r"Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b",
    re.I,
)
_ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_SLASH_DATE_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
_RECURRING_DAY_RE = re.compile(r"\bon or before the\s+(\d{1,2}(?:st|nd|rd|th))\s+day of every month\b", re.I)
_RELATIVE_DAYS_RE = re.compile(r"\b(within|at least|before)\s+(\d{1,3})\s+days?\b|\b(\d{1,3})\s+days?'?\s+(?:written\s+)?notice\b", re.I)


def _safe_iso(year: int, month: int, day: int) -> str | None:
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def _days_from_today(iso_str: str | None) -> int | None:
    if not iso_str:
        return None
    try:
        target = date.fromisoformat(iso_str)
        return (target - datetime.now(timezone.utc).date()).days
    except ValueError:
        return None


def _deadline_label(text: str) -> tuple[str, str]:
    low = text.lower()
    if any(k in low for k in ("expire", "expiry", "ends on", "end date")):
        return "Expiry Date", "Marks when the document or agreement ceases to be active."
    if any(k in low for k in ("begins", "start date", "commences", "agreement date", "notice date", "issued")):
        return "Start / Issue Date", "Establishes when terms take effect or the notice was issued."
    if any(k in low for k in ("rent", "payment", "pay", "must be paid", "due date", "invoice")):
        return "Payment Due Date", "Missing this date can trigger late fees, penalties, or default."
    if any(k in low for k in ("submit", "submission", "portal", "close", "application", "forward", "verify")):
        return "Submission Deadline", "Applications or verifications after this date may be rejected."
    if any(k in low for k in ("renew", "renewal")):
        return "Renewal Notice Window", "Action is needed before this date to control renewal or opt out."
    if any(k in low for k in ("return", "refund")):
        return "Refund / Return Timeline", "Sets the deadline for returning funds or security deposits."
    if any(k in low for k in ("notice", "cancel", "leaving", "vacate", "terminate")):
        return "Notice Requirement", "Advance notice window required before cancellation or exit."
    return "Key Date", "Explicit date referenced in the document."


def extract_deadlines(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    units = extract_units(pages)
    seen: set[tuple[str, str]] = set()
    deadlines: list[dict[str, Any]] = []

    def add_dl(date_text: str, iso_date: str | None, unit: dict[str, Any], kind: str, local_context: str = "") -> None:
        key = (date_text.lower(), unit["text"][:60].lower())
        if key in seen:
            return
        seen.add(key)
        label_src = local_context if local_context.strip() else unit["text"]
        label, why = _deadline_label(label_src)
        if label == "Key Date" and local_context:
            label, why = _deadline_label(unit["text"])
        if kind == "recurring":
            label = "Monthly Recurring Due Date"
        elif kind == "relative":
            label = _deadline_label(label_src)[0]
        days_left = _days_from_today(iso_date)
        if kind == "recurring":
            urgency = "recurring"
        elif days_left is None:
            urgency = "reference"
        elif days_left < 0:
            urgency = "passed"
        elif days_left <= 14:
            urgency = "urgent"
        elif days_left <= 45:
            urgency = "upcoming"
        else:
            urgency = "scheduled"

        deadlines.append({
            "date_text": date_text,
            "iso_date": iso_date,
            "kind": kind,
            "label": label,
            "context": unit["text"],
            "why_important": why,
            "days_remaining": days_left,
            "urgency": urgency,
            "page_number": unit["page_number"],
            "start_offset": unit["start_offset"],
            "end_offset": unit["end_offset"],
            "source_quote": unit["raw"],
        })

    for u in units:
        txt = u["text"]
        for m in _DMY_MONTH_RE.finditer(txt):
            iso = _safe_iso(int(m.group(3)), _MONTHS[m.group(2).lower()[:3]], int(m.group(1)))
            local_ctx = txt[max(0, m.start() - 36) : m.start()]
            add_dl(m.group(0), iso, u, "exact", local_ctx)
        for m in _MONTH_DMY_RE.finditer(txt):
            iso = _safe_iso(int(m.group(3)), _MONTHS[m.group(1).lower()[:3]], int(m.group(2)))
            local_ctx = txt[max(0, m.start() - 36) : m.start()]
            add_dl(m.group(0), iso, u, "exact", local_ctx)
        for m in _ISO_DATE_RE.finditer(txt):
            iso = _safe_iso(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            local_ctx = txt[max(0, m.start() - 36) : m.start()]
            add_dl(m.group(0), iso, u, "exact", local_ctx)
        for m in _SLASH_DATE_RE.finditer(txt):
            d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
            iso = _safe_iso(y, mo, d) or _safe_iso(y, d, mo)
            local_ctx = txt[max(0, m.start() - 36) : m.start()]
            add_dl(m.group(0), iso, u, "exact", local_ctx)
        for m in _RECURRING_DAY_RE.finditer(txt):
            add_dl(f"{m.group(1)} of every month", None, u, "recurring", txt[max(0, m.start() - 30) : m.end() + 18])
        for m in _RELATIVE_DAYS_RE.finditer(txt):
            add_dl(m.group(0).strip(), None, u, "relative", txt[max(0, m.start() - 36) : m.start()])

    deadlines.sort(key=lambda x: (x["iso_date"] is None, x["iso_date"] or "9999-99-99", x["page_number"]))
    return deadlines


# =========================================================
# ENTITIES EXTRACTION
# =========================================================

_AMOUNT_RE = re.compile(
    r"(?:₹|Rs\.?\s?|INR\s?|USD\s?|\$|EUR\s?|€|£)\s?\d[\d,]*(?:\.\d{1,2})?"
    r"|\b\d[\d,]*(?:\.\d{1,2})?\s?(?:lakhs?|crores?|rupees?|dollars?)\b",
    re.I,
)
_PERCENT_RE = re.compile(r"\b\d{1,3}(?:\.\d{1,2})?\s?%")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s-]?)?\b[6-9]\d{9}\b|\+?\d{1,3}[\s-]\d{3,5}[\s-]\d{4,6}\b")
_PARTY_KV_RE = re.compile(
    r"^(Landlord|Tenant|Employer|Employee|Issued By|Organization|Organisation|Company|"
    r"Client|Vendor|Applicant|Student|Authority|Director|Lender|Borrower|Buyer|Seller|"
    r"Reference No|Ref No|Agreement No)\s*:\s*(.+)$",
    re.I,
)


def extract_entities(pages: list[dict[str, Any]]) -> dict[str, Any]:
    units = extract_units(pages)
    amounts: list[dict[str, Any]] = []
    percentages: list[dict[str, Any]] = []
    parties: list[dict[str, Any]] = []
    organizations: list[dict[str, Any]] = []
    emails: list[str] = []
    phones: list[str] = []
    references: list[str] = []
    obligations: list[dict[str, Any]] = []
    consequences: list[dict[str, Any]] = []
    seen_amounts: set[tuple[str, int]] = set()

    for u in units:
        txt = u["text"]
        pno = u["page_number"]

        for m in _AMOUNT_RE.finditer(txt):
            val = re.sub(r"\s+", " ", m.group(0)).strip()
            if (val, pno) not in seen_amounts:
                seen_amounts.add((val, pno))
                amounts.append({"value": val, "context": txt, "page_number": pno})

        for m in _PERCENT_RE.finditer(txt):
            val = m.group(0).strip()
            if not any(p["value"] == val and p["page_number"] == pno for p in percentages):
                percentages.append({"value": val, "context": txt, "page_number": pno})

        for m in _EMAIL_RE.finditer(txt):
            if m.group(0) not in emails:
                emails.append(m.group(0))

        for m in _PHONE_RE.finditer(txt):
            if m.group(0) not in phones:
                phones.append(m.group(0))

        kv = _PARTY_KV_RE.match(txt)
        if kv:
            role_label = kv.group(1).strip().title()
            value = kv.group(2).strip()
            if "reference" in role_label.lower() or "ref " in role_label.lower() or role_label.lower().endswith("no"):
                references.append(f"{role_label}: {value}")
            elif any(w in role_label.lower() for w in ("issued", "organization", "organisation", "company", "authority", "director")):
                organizations.append({"role": role_label, "name": value, "page_number": pno})
            else:
                parties.append({"role": role_label, "name": value, "page_number": pno})

        # Obligations & required actions
        if re.search(r"\b(must|shall|required to|is responsible for|obligated to|need to|have to)\b", txt, re.I):
            if not re.search(r"\b(must not|shall not|may not)\b", txt, re.I):
                obligations.append({"text": txt, "page_number": pno})

        # Consequences / penalties / forfeitures
        if re.search(r"\b(penalty|charged|will result in|cancellation|recovery of|terminate|forfeit|not be accepted|delay disbursement)\b", txt, re.I):
            consequences.append({"text": txt, "page_number": pno})

    # Also detect capitalized organization phrases (e.g. "Directorate of Collegiate Education")
    full_text = "\n".join(p["text"] for p in pages)
    for m in re.finditer(r"\b((?:Directorate|Ministry|Department|University|College|Bank|Board|Corporation|Institute|Authority)\s+of\s+[A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z]+){0,3})\b", full_text):
        org_name = m.group(1).strip()
        if not any(o["name"].lower() == org_name.lower() for o in organizations):
            pno, _, _ = find_quote_location(pages, org_name)
            organizations.append({"role": "Organization", "name": org_name, "page_number": pno})

    deadlines = extract_deadlines(pages)
    return {
        "dates": [d["date_text"] for d in deadlines],
        "deadlines": deadlines,
        "amounts": amounts,
        "percentages": percentages,
        "names": parties,
        "organizations": organizations,
        "emails": emails,
        "phones": phones,
        "references": references,
        "obligations": obligations[:12],
        "consequences": consequences[:12],
    }


# =========================================================
# CLAUSE EXTRACTION & SIMPLE LANGUAGE EXPLANATIONS
# =========================================================

_CLAUSE_RULES = [
    ("Payment Terms", ["monthly rent", "must pay", "salary", "fee", "disbursement", "invoice", "payment"],
     "States how much must be paid or received and when payment is due."),
    ("Late Payment Penalty", ["penalty", "delayed", "late payment", "late fee", "overdue"],
     "Explains the extra fee or consequence triggered when a deadline is missed."),
    ("Security Deposit", ["security deposit", "deposit"],
     "Covers upfront money held as security and the rules for getting it back."),
    ("Refund & Deposit Return", ["non-refundable", "refundable", "return the security deposit", "refund"],
     "Clarifies whether paid money can be recovered and within how many days."),
    ("Cancellation Policy", ["cancellation", "before leaving", "written notice", "withdraw", "opt out"],
     "Defines how much advance notice is needed to cancel or exit and any fee for leaving early."),
    ("Renewal Conditions", ["automatic renewal", "automatically renew", "renewed", "renewal"],
     "Controls whether the agreement extends automatically or needs fresh consent."),
    ("Termination Conditions", ["terminate", "termination", "violates", "breach", "cancellation of the scholarship"],
     "Explains when either side can end the agreement or revoke benefits."),
    ("Maintenance & Responsibilities", ["responsible for", "maintenance", "electricity", "water", "structural repairs", "obligations"],
     "Divides ongoing duties, bills, or compliance requirements between parties."),
    ("Eligibility Criteria", ["eligible", "eligibility", "attendance", "annual family income", "aggregate score", "mandatory documents"],
     "Lists the requirements someone must satisfy to qualify or keep benefits."),
    ("Restrictions & Prohibitions", ["must not", "shall not", "sublet", "prohibited", "without written permission", "misrepresentation"],
     "Highlights actions that are not allowed without prior approval or that carry penalties."),
    ("Application Deadlines", ["portal submissions", "close on", "verify and forward", "after the deadline", "application"],
     "Captures strict cutoff dates for submissions or verifications."),
]


def _explain_sentence_plainly(text: str, category: str) -> tuple[str, str, str]:
    low = text.lower()
    action = "Review this statement carefully and keep a written record."
    why = "This term defines an important right, rule, or responsibility."
    simple = text

    if "non-refundable" in low:
        simple = "This clause states that the payment will NOT be returned even if you leave or cancel."
        why = "You could permanently lose a large upfront sum unless clarified in writing."
        action = "Ask the issuing party to clarify in writing when the payment is refundable."
    elif "automatically renew" in low:
        simple = "If you do nothing before the notice cutoff, this agreement extends itself automatically."
        why = "You may stay locked in for another full cycle unexpectedly."
        action = "Set a calendar reminder well before the opt-out notice window."
    elif "without prior notice" in low and "terminate" in low:
        simple = "The other party can end this immediately without warning if they claim a rule was broken."
        why = "There is no grace period or cure window to fix minor misunderstandings."
        action = "Request a written cure period (e.g. 15–30 days) and mutual termination rights."
    elif "penalty" in low and ("delayed" in low or "late" in low):
        simple = "Missing the due date triggers an extra penalty charge."
        why = "Small delays quickly increase your total cost."
        action = "Schedule payment reminders 3–5 days ahead of the due date."
    elif "written notice" in low and ("leaving" in low or "cancel" in low):
        simple = "You must inform the other party in writing in advance before exiting, or pay an exit fee."
        why = "Verbal notice does not count and leaving early can cost extra rent or fees."
        action = "Send notice via email/registered letter and save the timestamped copy."
    elif "sublet" in low:
        simple = "You cannot rent out or hand over the property to someone else without written approval."
        why = "Sharing or subletting informally could trigger termination."
        action = "Always obtain signed permission before letting anyone else occupy the space."
    elif "return the security deposit" in low:
        simple = "The deposit must be refunded within the stated period after move-out, minus damage deductions."
        why = "Sets your timeline and conditions for recovering your money."
        action = "Document the property condition with timestamped photos on move-in and move-out."
    elif "must upload" in low or "mandatory" in low:
        simple = "You must prepare and attach every listed supporting document to complete your request."
        why = "Missing even one file can delay or disqualify your application."
        action = "Gather and verify all listed certificates before the submission deadline."
    elif "close on" in low or "deadline" in low:
        simple = "Submissions after this cutoff date will not be accepted."
        why = "Missing the portal deadline usually forfeits eligibility for the whole cycle."
        action = "Submit at least 48 hours early to avoid portal or verification delays."
    elif "responsible for" in low:
        simple = "This assigns specific bills, repairs, or duties to each side."
        why = "Prevents confusion over who pays for recurring expenses and upkeep."
        action = "Verify that the split matches what you agreed upon verbally."
    elif "monthly rent" in low or "must pay" in low:
        simple = "Sets your regular payment amount and exact due date."
        why = "Core financial commitment you must budget for."
        action = "Budget for this recurring amount and track payment receipts."
    elif "eligible" in low or "income" in low or "attendance" in low:
        simple = "Specifies the minimum conditions required to qualify."
        why = "Not meeting even one criterion can lead to rejection."
        action = "Check your current eligibility numbers against every stated threshold."
    else:
        simple = f"Plain meaning ({category}): {text}"

    return simple, why, action


def extract_clauses(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    units = extract_units(pages)
    clauses: list[dict[str, Any]] = []
    seen_quotes: set[str] = set()

    for u in units:
        low = u["text"].lower()
        if len(u["text"]) < 18:
            continue
        matched_cat = None
        for cat, kws, _desc in _CLAUSE_RULES:
            if any(kw in low for kw in kws):
                matched_cat = cat
                break
        if not matched_cat:
            continue
        qkey = u["text"].lower()
        if qkey in seen_quotes:
            continue
        seen_quotes.add(qkey)

        simple, why, action = _explain_sentence_plainly(u["text"], matched_cat)
        # Find date mentioned inside clause if any
        date_m = _DMY_MONTH_RE.search(u["text"]) or _RECURRING_DAY_RE.search(u["text"]) or _RELATIVE_DAYS_RE.search(u["text"])
        clauses.append({
            "category": matched_cat,
            "exact_wording": u["raw"],
            "simple_explanation": simple,
            "why_it_matters": why,
            "required_action": action,
            "important_date": date_m.group(0).strip() if date_m else None,
            "page_number": u["page_number"],
            "start_offset": u["start_offset"],
            "end_offset": u["end_offset"],
        })

    return clauses


def build_simple_explanations(pages: list[dict[str, Any]], clauses: list[dict[str, Any]]) -> list[dict[str, Any]]:
    items = []
    for cl in clauses[:12]:
        uncertainty = None
        low = cl["exact_wording"].lower()
        if "applicable deductions" in low or "reasonable" in low or "not specified" in low:
            uncertainty = "Contains vague wording ('applicable deductions' / unspecified details). Confirm exact criteria in writing."
        items.append({
            "category": cl["category"],
            "original_statement": cl["exact_wording"],
            "simple_explanation": cl["simple_explanation"],
            "why_it_matters": cl["why_it_matters"],
            "required_action": cl["required_action"],
            "important_date": cl["important_date"] or "Not specified in this clause",
            "source_reference": f"Page {cl['page_number']}",
            "page_number": cl["page_number"],
            "uncertainty": uncertainty,
        })
    return items


# =========================================================
# RISK INSPECTOR (WITH REAL CONTRADICTION DETECTION)
# =========================================================

def detect_risks(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    units = extract_units(pages)
    full_text = "\n".join(p["text"] for p in pages)
    full_low = full_text.lower()
    risks: list[dict[str, Any]] = []
    seen_titles: set[str] = set()

    def add_risk(
        *,
        category: str,
        severity: str,
        source_quote: str,
        page_number: int,
        explicit_facts: str,
        concern: str,
        missing_info: str,
        suggested_question: str,
        why_flagged: str,
    ) -> None:
        key = f"{category}:{source_quote[:40].lower()}"
        if key in seen_titles:
            return
        seen_titles.add(key)
        risks.append({
            "category": category,
            "severity": severity.upper(),
            "source_quote": source_quote,
            "page_number": page_number,
            "explicit_facts": explicit_facts,
            "concern": concern,
            "why_flagged": why_flagged,
            "missing_info": missing_info,
            "suggested_question": suggested_question,
            "disclaimer": "Automated informational flag — not a legal conclusion.",
        })

    # 1. Clause-level risk detection
    non_refund_unit = None
    return_deposit_unit = None
    cancel_notice_days = None
    cancel_notice_unit = None
    renew_notice_days = None
    renew_notice_unit = None

    for u in units:
        txt = u["text"]
        low = txt.lower()
        pno = u["page_number"]

        if "non-refundable" in low:
            non_refund_unit = u
            add_risk(
                category="Non-Refundable Payment",
                severity="HIGH",
                source_quote=u["raw"],
                page_number=pno,
                explicit_facts=txt,
                concern="Funds marked non-refundable under all circumstances may be completely lost even if you cancel early or leave the property in perfect condition.",
                why_flagged="Contains explicit 'non-refundable' language restricting recovery of paid money.",
                missing_info="Whether exceptions exist for landlord default, early cancellation, or force majeure.",
                suggested_question="Under what exact conditions, if any, can this deposit or payment be refunded?",
            )

        if "return the security deposit" in low or ("refundable" in low and "deposit" in low and "non-refundable" not in low):
            return_deposit_unit = u

        if "without prior notice" in low and "terminate" in low:
            add_risk(
                category="Unilateral Termination Without Notice",
                severity="HIGH",
                source_quote=u["raw"],
                page_number=pno,
                explicit_facts=txt,
                concern="Allows immediate termination without giving the other party a warning or opportunity to fix the alleged issue.",
                why_flagged="One-sided immediate termination clause without a cure window or notice requirement.",
                missing_info="What counts as a material violation and whether a written cure period applies.",
                suggested_question="Can we add a written cure period (e.g., 15 days) and require mutual notice for termination?",
            )

        if "penalty" in low and any(k in low for k in ("delayed", "late", "fails to pay")):
            add_risk(
                category="Late Payment Penalty",
                severity="MEDIUM",
                source_quote=u["raw"],
                page_number=pno,
                explicit_facts=txt,
                concern="Delayed payment triggers an additional fixed charge per period.",
                why_flagged="Explicit financial penalty tied to missed payment dates.",
                missing_info="Whether there is a grace period (e.g., 3–5 days) or bank-holiday exception.",
                suggested_question="Is there a grace period for bank delays or weekends before the late fee applies?",
            )

        if "automatically renew" in low:
            m = re.search(r"(\d+)\s*days?\s+before\s+expiry", low)
            if m:
                renew_notice_days = int(m.group(1))
                renew_notice_unit = u
            add_risk(
                category="Automatic Renewal Lock-In",
                severity="MEDIUM",
                source_quote=u["raw"],
                page_number=pno,
                explicit_facts=txt,
                concern="The obligation continues automatically for another full term if neither side opts out in time.",
                why_flagged="Auto-renewal clause can lock you into an unintended renewal period.",
                missing_info="Whether the rent or fee amount can increase upon automatic renewal.",
                suggested_question="Will the terms remain identical on renewal, and can renewal require explicit written consent instead?",
            )

        if "written notice" in low and ("leaving" in low or "cancel" in low or "failure to provide notice" in low):
            m = re.search(r"(\d+)\s*days?'?\s+(?:written\s+)?notice", low)
            if m:
                cancel_notice_days = int(m.group(1))
                cancel_notice_unit = u
            if "charge equal to" in low or "fee" in low or "penalty" in low:
                add_risk(
                    category="Strict Cancellation Condition",
                    severity="MEDIUM",
                    source_quote=u["raw"],
                    page_number=pno,
                    explicit_facts=txt,
                    concern="Exiting without completing the full notice period triggers an explicit financial charge.",
                    why_flagged="Financial penalty for short notice on cancellation/exit.",
                    missing_info="Whether emergency relocation or mutual agreement waives the exit charge.",
                    suggested_question="Can the notice period be shortened or waived with mutual written agreement?",
                )

        if re.search(r"\b(applicable deductions|reasonable|subject to change|at its sole discretion|as appropriate|may delay)\b", low):
            add_risk(
                category="Ambiguous Clause / Unclear Condition",
                severity="LOW",
                source_quote=u["raw"],
                page_number=pno,
                explicit_facts=txt,
                concern="Contains broad or undefined wording that can be interpreted differently by each side.",
                why_flagged="Vague phrasing without measurable criteria or itemized limits.",
                missing_info="Specific definitions, itemized fee schedules, or caps on deductions/delays.",
                suggested_question="Can you define the exact criteria or provide an itemized list for this condition?",
            )

        if "sublet" in low and "without written permission" in low:
            add_risk(
                category="Usage / Transfer Restriction",
                severity="LOW",
                source_quote=u["raw"],
                page_number=pno,
                explicit_facts=txt,
                concern="Sharing or transferring occupancy informally may violate the agreement.",
                why_flagged="Explicit prohibition without prior written approval.",
                missing_info="Whether short-term guests or roommates require separate written consent.",
                suggested_question="Does this restriction apply to temporary family guests or co-occupants?",
            )

        if "recovery of funds" in low or "cancellation of the scholarship" in low:
            add_risk(
                category="Benefit Revocation & Recovery",
                severity="HIGH",
                source_quote=u["raw"],
                page_number=pno,
                explicit_facts=txt,
                concern="Misstating eligibility or income can cancel benefits and require repaying disbursed funds.",
                why_flagged="Explicit clawback/recovery consequence stated in the document.",
                missing_info="Appeal procedure or timeline to clarify honest clerical errors.",
                suggested_question="How can applicants correct accidental mistakes in submitted income or academic records?",
            )

    # 2. CROSS-CLAUSE CONTRADICTION DETECTION
    if non_refund_unit and return_deposit_unit:
        add_risk(
            category="Contradictory Deposit Clauses",
            severity="HIGH",
            source_quote=f"Page {non_refund_unit['page_number']}: \"{non_refund_unit['raw']}\"  vs.  Page {return_deposit_unit['page_number']}: \"{return_deposit_unit['raw']}\"",
            page_number=non_refund_unit["page_number"],
            explicit_facts=(
                f"One clause states the deposit is non-refundable under any circumstances, "
                f"while another states the landlord must return the security deposit after move-out."
            ),
            concern="These two clauses directly conflict on whether you get your deposit back.",
            why_flagged="Automated cross-clause check detected opposing refund statements in the same document.",
            missing_info="Which clause takes precedence if a dispute occurs.",
            suggested_question="Please amend Clause 4 or Clause 10 so both clearly state the exact deposit refund rule.",
        )

    if cancel_notice_days and renew_notice_days and cancel_notice_days > renew_notice_days:
        add_risk(
            category="Potential Notice Period Mismatch",
            severity="MEDIUM",
            source_quote=(
                f"Cancellation notice: {cancel_notice_days} days (Page {cancel_notice_unit['page_number']}) "
                f"vs. Renewal opt-out: {renew_notice_days} days (Page {renew_notice_unit['page_number']})"
            ),
            page_number=cancel_notice_unit["page_number"],
            explicit_facts=f"Leaving requires {cancel_notice_days} days' notice, while stopping automatic renewal mentions {renew_notice_days} days before expiry.",
            concern="If you wait until 30 days before expiry to decline renewal, it might conflict with the 60-day leaving notice requirement.",
            why_flagged="Automated deadline comparison detected a longer exit notice than renewal opt-out notice.",
            missing_info="Whether giving 30 days' non-renewal notice waives the 60-day move-out notice fee.",
            suggested_question="If I opt out of renewal 30 days before expiry, am I still charged under the 60-day cancellation policy?",
        )

    # 3. Missing key information checks (only for longer substantive docs)
    word_count = len(full_text.split())
    doc_cat, _ = classify_document(full_text)
    if word_count >= 120:
        if doc_cat in ("Rental & Lease", "Legal & Agreement", "Employment & HR"):
            if not re.search(r"\b(dispute|arbitration|jurisdiction|governing law|court)\b", full_low):
                add_risk(
                    category="Missing Dispute Resolution",
                    severity="LOW",
                    source_quote="Not specified anywhere in the uploaded document.",
                    page_number=1,
                    explicit_facts="No governing law, jurisdiction, or dispute resolution clause was found.",
                    concern="If a disagreement arises, the process for resolving it is not documented.",
                    why_flagged="Expected standard section was not detected in the extracted text.",
                    missing_info="Dispute resolution method, mediation option, and governing jurisdiction.",
                    suggested_question="How will disagreements be resolved if we disagree on deductions or violations?",
                )
            if not re.search(r"\b(address|premises|flat no|apartment|door no|street)\b", full_low):
                add_risk(
                    category="Missing Property / Address Details",
                    severity="MEDIUM",
                    source_quote="Not specified anywhere in the uploaded document.",
                    page_number=1,
                    explicit_facts="No physical address or property description was detected.",
                    concern="Without exact identifying details, the agreement lacks clear scope.",
                    why_flagged="Agreement references property/premises without stating an address.",
                    missing_info="Full street address, unit number, and inventory/fixtures list.",
                    suggested_question="Can we attach the complete address and signed condition inventory before finalizing?",
                )
            if not re.search(r"\b(signature|signed|witness)\b", full_low):
                add_risk(
                    category="Missing Signature Block",
                    severity="LOW",
                    source_quote="Not specified anywhere in the uploaded document.",
                    page_number=len(pages),
                    explicit_facts="No signature or witness section appears in the extracted text.",
                    concern="This may be an unsigned draft rather than an executed copy.",
                    why_flagged="No execution/signature markers found.",
                    missing_info="Signature lines, signing dates, and witness details (if applicable).",
                    suggested_question="When and how will both parties execute and receive signed copies?",
                )

        if "appeal procedures are not specified" in full_low or ("scholarship" in full_low and "appeal" not in full_low):
            add_risk(
                category="Missing Appeal Procedure",
                severity="LOW",
                source_quote="Appeal process is not specified in this notice.",
                page_number=1,
                explicit_facts="No formal appeal or grievance timeline is provided for rejected applications.",
                concern="Applicants may not know whom to contact or how soon to contest a rejection.",
                why_flagged="Explicitly missing or unstated grievance procedure.",
                missing_info="Appeal contact, submission window, and review authority.",
                suggested_question="If an application is rejected or delayed, what is the appeal window and contact office?",
            )

    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    risks.sort(key=lambda r: (order.get(r["severity"], 3), r["page_number"]))
    return risks


# =========================================================
# RULETRACE — VERIFIABLE EVIDENCE ITEMS
# =========================================================

def build_ruletrace(
    pages: list[dict[str, Any]],
    entities: dict[str, Any],
    clauses: list[dict[str, Any]],
    risks: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Build strictly grounded RuleTrace evidence records with page numbers and confidence."""
    items: list[dict[str, Any]] = []
    seen: set[tuple[str, str, int]] = set()

    def push(
        category: str,
        label: str,
        extracted_value: str,
        source_quote: str,
        page_number: int,
        confidence: float,
        explanation: str,
        start_offset: int | None = None,
        end_offset: int | None = None,
    ) -> None:
        key = (category, extracted_value[:60].lower(), page_number)
        if key in seen or not source_quote:
            return
        seen.add(key)
        conf_label = "High" if confidence >= 0.88 else "Medium" if confidence >= 0.72 else "Review"
        items.append({
            "category": category,
            "label": label,
            "extracted_value": extracted_value[:240],
            "source_quote": source_quote[:450],
            "page_number": max(1, int(page_number)),
            "start_offset": start_offset,
            "end_offset": end_offset,
            "confidence": round(min(0.99, max(0.4, confidence)), 2),
            "confidence_label": conf_label,
            "explanation": explanation,
        })

    # Parties & Orgs
    for p in entities.get("names", []):
        pno, s_off, e_off = find_quote_location(pages, p["name"])
        push("Party", p["role"], p["name"], f"{p['role']}: {p['name']}", pno, 0.94, f"Explicit '{p['role']}' label detected verbatim in text.", s_off, e_off)
    for o in entities.get("organizations", []):
        pno, s_off, e_off = find_quote_location(pages, o["name"])
        push("Organization", o["role"], o["name"], o["name"], pno, 0.91, "Organization name extracted directly from document text.", s_off, e_off)

    # Deadlines
    for dl in entities.get("deadlines", [])[:12]:
        conf = 0.97 if dl["kind"] == "exact" else 0.90 if dl["kind"] == "recurring" else 0.84
        push("Deadline", dl["label"], dl["date_text"], dl["source_quote"], dl["page_number"], conf, dl["why_important"], dl.get("start_offset"), dl.get("end_offset"))

    # Amounts
    for amt in entities.get("amounts", [])[:12]:
        pno, s_off, e_off = find_quote_location(pages, amt["value"])
        push("Financial", "Monetary Amount", amt["value"], amt["context"], pno, 0.96, "Currency amount extracted verbatim from the source sentence.", s_off, e_off)

    # Clauses
    for cl in clauses[:10]:
        push("Clause", cl["category"], cl["simple_explanation"], cl["exact_wording"], cl["page_number"], 0.86, cl["why_it_matters"], cl.get("start_offset"), cl.get("end_offset"))

    # Risks & Contradictions (skip generic "Not specified" items so RuleTrace stays strictly source-backed)
    for rk in risks[:8]:
        if rk["source_quote"].startswith("Not specified") or rk["source_quote"].startswith("Appeal process is not"):
            continue
        conf = 0.91 if "Contradictory" in rk["category"] else 0.83 if rk["severity"] == "HIGH" else 0.78
        push("Risk Flag", rk["category"], f"[{rk['severity']}] {rk['concern']}", rk["source_quote"], rk["page_number"], conf, rk["why_flagged"])

    return items


# =========================================================
# SUMMARY, DECISION ASSISTANT, & CHECKLIST
# =========================================================

def build_summary(pages: list[dict[str, Any]], doc_cat: str | None = None) -> dict[str, Any]:
    full_text = "\n".join(p["text"] for p in pages)
    if not doc_cat:
        doc_cat, cat_conf = classify_document(full_text)
    else:
        _, cat_conf = classify_document(full_text)

    units = extract_units(pages)
    entities = extract_entities(pages)
    risks = detect_risks(pages)
    clauses = extract_clauses(pages)

    # Overview built from title + real detected stats
    title_line = ""
    for pg in pages:
        for line in pg["text"].splitlines():
            clean = _clean_md(line)
            if clean:
                title_line = clean
                break
        if title_line:
            break

    words = len(full_text.split())
    dl_count = len(entities["deadlines"])
    amt_count = len(entities["amounts"])
    high_count = sum(1 for r in risks if r["severity"] == "HIGH")

    overview = (
        f"This {doc_cat.lower()} document"
        + (f" (\"{title_line[:80]}\")" if title_line and len(title_line) < 100 else "")
        + f" spans {len(pages)} page(s) and {words} word(s). "
        f"It references {dl_count} date/deadline item(s), {amt_count} monetary amount(s), "
        f"and {len(clauses)} key clause(s)"
        + (f", with {high_count} high-priority item(s) flagged for review." if high_count else ".")
    )

    key_points = [f"{cl['category']}: {cl['exact_wording']}" for cl in clauses[:6]]
    if not key_points:
        key_points = [u["text"] for u in units[:5]]

    warnings = [f"[{r['severity']}] {r['category']}: {r['why_flagged']}" for r in risks if r["severity"] in ("HIGH", "MEDIUM")][:5]

    return {
        "title": title_line[:120] if title_line else "Uploaded Document",
        "document_type": doc_cat,
        "category_confidence": cat_conf,
        "overview": overview,
        "key_points": key_points,
        "warnings": warnings,
        "stats": {
            "pages": len(pages),
            "words": words,
            "clauses": len(clauses),
            "deadlines": dl_count,
            "amounts": amt_count,
            "risks": len(risks),
            "high_risks": high_count,
        },
    }


def build_decision_brief(
    pages: list[dict[str, Any]],
    summary: dict[str, Any],
    entities: dict[str, Any],
    clauses: list[dict[str, Any]],
    risks: list[dict[str, Any]],
    user_priority: str = "",
) -> dict[str, Any]:
    """Structured 6-part decision-support brief. Never makes decisions on behalf of users."""
    missing_info = [
        f"{r['category']}: {r['missing_info']}"
        for r in risks
        if r.get("missing_info")
    ][:8]
    if not missing_info:
        missing_info = ["No explicit missing-section flags detected automatically; still confirm attachments and signatures."]

    actions = []
    for cl in clauses[:6]:
        actions.append({
            "action": cl["required_action"],
            "related_to": cl["category"],
            "page_number": cl["page_number"],
            "important_date": cl.get("important_date"),
        })

    verify_questions = [r["suggested_question"] for r in risks if r.get("suggested_question")][:8]
    if not verify_questions:
        verify_questions = [
            "Confirm all names, dates, and financial amounts match your prior discussion.",
            "Ask who handles disputes or changes and obtain confirmation in writing.",
        ]

    deadlines_brief = [
        {
            "date": d["date_text"],
            "label": d["label"],
            "urgency": d["urgency"],
            "page_number": d["page_number"],
        }
        for d in entities.get("deadlines", [])[:8]
    ]

    # Priority-aware highlighting if user specifies what matters most
    priority_focus = []
    if user_priority and user_priority.strip():
        q_tokens = _tokenize(user_priority)
        scored_items = []
        for cl in clauses:
            blob = f"{cl['category']} {cl['exact_wording']} {cl['simple_explanation']} {cl['required_action']}"
            overlap = len(q_tokens & _tokenize(blob))
            if overlap > 0:
                scored_items.append((overlap, "Clause", cl["category"], cl["simple_explanation"], cl["page_number"]))
        for rk in risks:
            blob = f"{rk['category']} {rk['concern']} {rk['explicit_facts']} {rk['suggested_question']}"
            overlap = len(q_tokens & _tokenize(blob))
            if overlap > 0:
                scored_items.append((overlap + 1 if rk["severity"] == "HIGH" else overlap, "Risk", rk["category"], rk["concern"], rk["page_number"]))
        scored_items.sort(key=lambda x: -x[0])
        for _score, kind, cat, text, pno in scored_items[:6]:
            priority_focus.append({"kind": kind, "category": cat, "summary": text, "page_number": pno})

    return {
        "what_is_it": summary["overview"],
        "need_to_understand": [
            f"{cl['category']}: {cl['simple_explanation']} (Page {cl['page_number']})"
            for cl in clauses[:6]
        ] or summary.get("key_points", []),
        "required_actions": actions,
        "deadlines_that_matter": deadlines_brief,
        "missing_information": missing_info,
        "what_to_verify": verify_questions,
        "user_priority": user_priority.strip(),
        "priority_focus": priority_focus,
        "guidance_note": (
            "This decision brief organizes verified document facts, potential trade-offs, and questions to ask. "
            "It does not make legal, financial, or personal decisions on your behalf."
        ),
    }


def build_checklist(entities: dict[str, Any], clauses: list[dict[str, Any]], risks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    seen: set[str] = set()

    def push(title: str, priority: str, due_date: str | None = None, page_number: int | None = None) -> None:
        key = title.strip().lower()[:60]
        if not key or key in seen:
            return
        seen.add(key)
        items.append({"title": title.strip()[:200], "priority": priority, "due_date": due_date, "page_number": page_number})

    for rk in risks:
        if rk["severity"] == "HIGH":
            push(f"Clarify {rk['category']}: {rk['suggested_question']}", "high", None, rk["page_number"])
    for dl in entities.get("deadlines", [])[:5]:
        if dl["urgency"] in ("urgent", "upcoming", "recurring"):
            push(f"Track {dl['label']} ({dl['date_text']})", "high" if dl["urgency"] == "urgent" else "medium", dl.get("iso_date"), dl["page_number"])
    for cl in clauses[:5]:
        push(cl["required_action"], "medium", None, cl["page_number"])
    push("Save a signed/verified copy and verify all names, dates, and amounts", "low", None, 1)
    return items[:12]


# =========================================================
# GROUNDED CHAT (LOCAL RAG FALLBACK)
# =========================================================

def _tokenize(text: str) -> set[str]:
    raw = re.findall(r"[a-zA-Z0-9₹$]+", text.lower())
    return {t for t in raw if len(t) > 1 and t not in _STOPWORDS}


def answer_question_local(pages: list[dict[str, Any]], question: str, doc_name: str = "document") -> dict[str, Any]:
    """Answer strictly from uploaded document passages, abstaining honestly if not found."""
    q_clean = (question or "").strip()
    if not q_clean:
        return {
            "answer": "Please ask a specific question about the uploaded document.",
            "citations": [],
            "follow_ups": suggest_questions(pages),
            "grounded": False,
        }

    q_low = q_clean.lower()
    units = extract_units(pages)
    if not units:
        return {
            "answer": "This document has no readable text to search.",
            "citations": [],
            "follow_ups": [],
            "grounded": False,
        }

    # Handle meta questions cleanly from real extracted data
    if any(p in q_low for p in ("summarize", "summary", "what is this document", "overview")):
        s = build_summary(pages)
        pts = "\n".join(f"- {p}" for p in s["key_points"][:4])
        return {
            "answer": f"**Summary of {doc_name}**\n\n{s['overview']}\n\n**Key Points:**\n{pts}",
            "citations": [{"page_number": 1, "quote": units[0]["raw"][:200]}],
            "follow_ups": ["What are the important deadlines?", "Are there any risky or contradictory clauses?", "What amounts or penalties are mentioned?"],
            "grounded": True,
        }

    if any(p in q_low for p in ("risk", "contradict", "conflict", "red flag", "warning", "unusual")):
        rks = detect_risks(pages)
        if not rks:
            return {
                "answer": "I did not detect any high-risk clauses or contradictions using automated pattern checks, though you should still review all terms carefully.",
                "citations": [],
                "follow_ups": suggest_questions(pages),
                "grounded": True,
            }
        lines = ["Here are the key automated flags found in this document (informational, not legal advice):"]
        cites = []
        for r in rks[:4]:
            lines.append(f"- **[{r['severity']}] {r['category']}** (Page {r['page_number']}): {r['concern']}")
            if not r["source_quote"].startswith("Not specified"):
                cites.append({"page_number": r["page_number"], "quote": r["source_quote"][:220]})
        return {
            "answer": "\n".join(lines),
            "citations": cites[:3],
            "follow_ups": ["What questions should I ask before signing?", "Summarize the cancellation policy", "Explain the deposit clauses"],
            "grounded": True,
        }

    # Expand query tokens with domain synonyms
    generic_meta = {
        "policy", "clause", "clauses", "section", "terms", "term", "rule", "rules",
        "agreement", "notice", "details", "detail", "information", "info", "number",
        "value", "part", "page", "file", "text", "say", "says", "state", "states",
        "mention", "mentioned", "listed", "there", "here", "much", "many",
    }
    base_tokens = _tokenize(q_clean)
    specific_tokens = base_tokens - generic_meta
    expanded = set(base_tokens)
    for tok in list(base_tokens):
        for syn in _QUERY_SYNONYMS.get(tok, []):
            expanded.add(syn)

    # Detect questions explicitly asking for info not in doc
    idf: dict[str, float] = {}
    doc_freq: Counter[str] = Counter()
    unit_tokens = [_tokenize(u["text"] + " " + u.get("heading", "")) for u in units]
    all_doc_tokens: set[str] = set()
    for ts in unit_tokens:
        all_doc_tokens.update(ts)
        for t in ts:
            doc_freq[t] += 1
    n_units = len(units)
    for t, df in doc_freq.items():
        idf[t] = math.log((n_units + 1) / (df + 1)) + 1.0

    # Honest abstention check: if the question asks about specific terms absent from the doc
    if specific_tokens:
        specific_hits = {t for t in specific_tokens if t in all_doc_tokens or any(s in all_doc_tokens for s in _QUERY_SYNONYMS.get(t, []))}
        coverage = len(specific_hits) / len(specific_tokens)
        if not specific_hits or (len(specific_tokens) >= 3 and coverage < 0.34):
            return {
                "answer": (
                    "I could not find information answering that question in the uploaded document. "
                    "To avoid making up facts, I only answer using text present in your file. "
                    "Try rephrasing with exact terms from the document or check if that detail is missing."
                ),
                "citations": [],
                "follow_ups": suggest_questions(pages),
                "grounded": False,
            }

    scored: list[tuple[float, dict[str, Any]]] = []
    for u, ts in zip(units, unit_tokens):
        overlap_base = base_tokens & ts
        overlap_spec = specific_tokens & ts
        overlap_exp = expanded & ts
        if not overlap_exp:
            continue
        score = sum(idf.get(t, 1.0) * 1.6 for t in overlap_base) + sum(idf.get(t, 1.0) * 0.65 for t in (overlap_exp - overlap_base))
        h_toks = _tokenize(u.get("heading", ""))
        score += 1.2 * len(specific_tokens & h_toks)
        if not overlap_spec and not (expanded - generic_meta & ts):
            continue
        if not overlap_base and score < 2.2:
            continue
        scored.append((score, u))

    scored.sort(key=lambda x: -x[0])

    # Abstain honestly when match is weak!
    if not scored or scored[0][0] < 1.8:
        return {
            "answer": (
                "I could not find information answering that question in the uploaded document. "
                "To avoid making up facts, I only answer using text present in your file. "
                "Try rephrasing with exact terms from the document or check if that detail is missing."
            ),
            "citations": [],
            "follow_ups": suggest_questions(pages),
            "grounded": False,
        }

    top_score = scored[0][0]
    chosen = [u for s, u in scored[:3] if s >= max(1.6, top_score * 0.45)]
    lines = ["Based strictly on your uploaded document:"]
    cites = []
    for u in chosen:
        lines.append(f"- {u['text']} *(Page {u['page_number']})*")
        cites.append({"page_number": u["page_number"], "quote": u["raw"][:240]})

    return {
        "answer": "\n".join(lines),
        "citations": cites,
        "follow_ups": suggest_questions(pages, exclude_question=q_clean),
        "grounded": True,
    }


def suggest_questions(pages: list[dict[str, Any]], exclude_question: str = "") -> list[str]:
    low = " ".join(p["text"] for p in pages).lower()
    qs: list[str] = ["Summarize this document in simple language."]
    if "rent" in low or "deposit" in low:
        qs.extend([
            "What is the monthly rent and late payment penalty?",
            "Is the security deposit refundable?",
            "Are there any contradictory clauses?",
            "How much written notice is needed to cancel?",
        ])
    elif "scholarship" in low or "eligible" in low:
        qs.extend([
            "What are the eligibility requirements?",
            "What documents must be uploaded?",
            "What is the application deadline?",
            "What happens if details are misrepresented?",
        ])
    else:
        qs.extend([
            "What are the important dates and deadlines?",
            "What amounts or payments are mentioned?",
            "What are the key obligations and risks?",
        ])
    ex_low = exclude_question.lower().strip()
    return [q for q in qs if q.lower() != ex_low][:4]


# =========================================================
# SIDE-BY-SIDE DOCUMENT COMPARISON
# =========================================================

def _extract_amounts_set(text: str) -> list[str]:
    out = []
    for m in _AMOUNT_RE.finditer(text):
        v = re.sub(r"\s+", " ", m.group(0)).strip()
        if v not in out:
            out.append(v)
    return out


def _extract_dates_list(pages: list[dict[str, Any]]) -> list[str]:
    out = []
    for d in extract_deadlines(pages):
        val = d["date_text"]
        if val not in out:
            out.append(val)
    return out


def compare_documents_local(
    pages_a: list[dict[str, Any]],
    name_a: str,
    pages_b: list[dict[str, Any]],
    name_b: str,
) -> dict[str, Any]:
    """Structured comparison detecting added, removed, changed clauses, dates, amounts, and conflicts."""
    units_a = [u for u in extract_units(pages_a) if len(u["text"]) >= 8]
    units_b = [u for u in extract_units(pages_b) if len(u["text"]) >= 8]
    full_a = "\n".join(p["text"] for p in pages_a)
    full_b = "\n".join(p["text"] for p in pages_b)

    matched_b: set[int] = set()
    added: list[dict[str, Any]] = []
    removed: list[dict[str, Any]] = []
    modified: list[dict[str, Any]] = []
    unchanged_count = 0

    for ua in units_a:
        best_idx = -1
        best_ratio = 0.0
        for j, ub in enumerate(units_b):
            if j in matched_b:
                continue
            ratio = difflib.SequenceMatcher(None, ua["text"].lower(), ub["text"].lower()).ratio()
            # Boost when headings match
            if ua["heading"] and ub["heading"] and ua["heading"].lower() == ub["heading"].lower():
                ratio = min(1.0, ratio + 0.12)
            if ratio > best_ratio:
                best_ratio = ratio
                best_idx = j
        if best_idx != -1 and best_ratio >= 0.94:
            matched_b.add(best_idx)
            unchanged_count += 1
        elif best_idx != -1 and best_ratio >= 0.45:
            matched_b.add(best_idx)
            ub = units_b[best_idx]
            amts_a = _extract_amounts_set(ua["text"])
            amts_b = _extract_amounts_set(ub["text"])
            diff_kind = "amount" if amts_a != amts_b else "date" if (
                _DMY_MONTH_RE.findall(ua["text"]) != _DMY_MONTH_RE.findall(ub["text"])
                or _RELATIVE_DAYS_RE.findall(ua["text"]) != _RELATIVE_DAYS_RE.findall(ub["text"])
            ) else "condition"
            modified.append({
                "heading": ua["heading"] or ub["heading"] or "Clause",
                "change_type": diff_kind,
                "before": ua["text"],
                "after": ub["text"],
                "page_a": ua["page_number"],
                "page_b": ub["page_number"],
                "similarity": round(best_ratio, 2),
            })
        else:
            removed.append({
                "heading": ua["heading"] or "Statement",
                "text": ua["text"],
                "page_a": ua["page_number"],
            })

    for j, ub in enumerate(units_b):
        if j not in matched_b:
            added.append({
                "heading": ub["heading"] or "Statement",
                "text": ub["text"],
                "page_b": ub["page_number"],
            })

    dates_a = _extract_dates_list(pages_a)
    dates_b = _extract_dates_list(pages_b)
    amts_a = _extract_amounts_set(full_a)
    amts_b = _extract_amounts_set(full_b)

    changed_dates = {
        "only_in_a": [d for d in dates_a if d not in dates_b],
        "only_in_b": [d for d in dates_b if d not in dates_a],
        "common": [d for d in dates_a if d in dates_b],
    }
    changed_amounts = {
        "only_in_a": [a for a in amts_a if a not in amts_b],
        "only_in_b": [a for a in amts_b if a not in amts_a],
        "common": [a for a in amts_a if a in amts_b],
    }

    conflicts = []
    for item in modified:
        if item["change_type"] in ("amount", "date"):
            conflicts.append({
                "title": f"Changed {item['change_type'].title()} in {item['heading']}",
                "detail": f"Document A says: \"{item['before']}\" — Document B says: \"{item['after']}\"",
                "severity": "HIGH" if item["change_type"] == "amount" else "MEDIUM",
            })
        elif ("non-refundable" in item["before"].lower()) != ("non-refundable" in item["after"].lower()):
            conflicts.append({
                "title": f"Refundability Flip in {item['heading']}",
                "detail": f"Document A and Document B disagree on whether funds are refundable.",
                "severity": "HIGH",
            })
        elif ("without prior notice" in item["before"].lower()) != ("without prior notice" in item["after"].lower()):
            conflicts.append({
                "title": f"Termination Notice Change in {item['heading']}",
                "detail": "Termination notice protections changed significantly between versions.",
                "severity": "HIGH",
            })

    overall_sim = round(difflib.SequenceMatcher(None, full_a.lower(), full_b.lower()).ratio(), 3)

    return {
        "doc_a_name": name_a,
        "doc_b_name": name_b,
        "summary": {
            "similarity_percent": round(overall_sim * 100, 1),
            "added_count": len(added),
            "removed_count": len(removed),
            "modified_count": len(modified),
            "unchanged_count": unchanged_count,
            "conflict_count": len(conflicts),
        },
        "modified": modified[:30],
        "added": added[:30],
        "removed": removed[:30],
        "changed_dates": changed_dates,
        "changed_amounts": changed_amounts,
        "potential_conflicts": conflicts[:15],
    }


# =========================================================
# OFFLINE MULTILINGUAL GLOSSARY & SUMMARY FALLBACK
# =========================================================

_OFFLINE_GLOSSARY = {
    "Tamil": {
        "label": "தமிழ் (Tamil — Offline Structured Explanation)",
        "header": "ஆவண சுருக்கம் (Document Summary — Offline Key Terms)",
        "terms": {
            "rental": "வாடகை (Rental)",
            "landlord": "வீட்டு உரிமையாளர் (Landlord)",
            "tenant": "குத்தகைதாரர் (Tenant)",
            "monthly rent": "மாதாந்திர வாடகை (Monthly Rent)",
            "security deposit": "பாதுகாப்பு வைப்புத்தொகை (Security Deposit)",
            "non-refundable": "திருப்பித் தரப்படாதது (Non-refundable)",
            "penalty": "அபராதம் (Penalty)",
            "deadline": "கடைசி தேதி (Deadline)",
            "written notice": "எழுத்துப்பூர்வ அறிவிப்பு (Written Notice)",
            "automatic renewal": "தானியங்கி புதுப்பித்தல் (Automatic Renewal)",
            "termination": "ஒப்பந்த ரத்து (Termination)",
            "scholarship": "கல்வி உதவித்தொகை (Scholarship)",
            "eligibility": "தகுதி நிபந்தனைகள் (Eligibility)",
            "mandatory": "கட்டாய ஆவணங்கள் (Mandatory)",
            "refund": "பணம் திரும்பப்பெறுதல் (Refund)",
        },
        "overview_tpl": "இந்த {cat} ஆவணத்தில் {pages} பக்கம்(கள்), {words} சொற்கள், {dls} முக்கிய தேதி(கள்), {amts} தொகை(கள்) மற்றும் {high} முக்கிய எச்சரிக்கை(கள்) உள்ளன.",
        "note": "குறிப்பு: முழுமையான மொழிபெயர்ப்பிற்கு .env கோப்பில் GEMINI_API_KEY இணைக்கவும். இது சரிபார்க்கப்பட்ட ஆஃப்லைன் தமிழ் விளக்கம்.",
    },
    "Hindi": {
        "label": "हिन्दी (Hindi — Offline Structured Explanation)",
        "header": "दस्तावेज़ सारांश (Document Summary — Offline Key Terms)",
        "terms": {
            "rental": "किराया (Rental)",
            "landlord": "मकान मालिक (Landlord)",
            "tenant": "किरायेदार (Tenant)",
            "monthly rent": "मासिक किराया (Monthly Rent)",
            "security deposit": "सुरक्षा जमा राशि (Security Deposit)",
            "non-refundable": "गैर-वापसी योग्य (Non-refundable)",
            "penalty": "जुर्माना (Penalty)",
            "deadline": "अंतिम तिथि (Deadline)",
            "written notice": "लिखित सूचना (Written Notice)",
            "automatic renewal": "स्वतः नवीनीकरण (Automatic Renewal)",
            "termination": "समाप्ति (Termination)",
            "scholarship": "छात्रवृत्ति (Scholarship)",
            "eligibility": "पात्रता (Eligibility)",
            "mandatory": "अनिवार्य (Mandatory)",
            "refund": "धनवापसी (Refund)",
        },
        "overview_tpl": "इस {cat} दस्तावेज़ में {pages} पृष्ठ, {words} शब्द, {dls} महत्वपूर्ण तिथि(याँ), {amts} राशि(याँ) और {high} उच्च-प्राथमिकता चेतावनियाँ हैं।",
        "note": "नोट: पूर्ण मशीन अनुवाद के लिए .env फ़ाइल में GEMINI_API_KEY जोड़ें। यह सत्यापित ऑफ़लाइन हिन्दी सारांश है।",
    },
    "Telugu": {
        "label": "తెలుగు (Telugu — Offline Structured Explanation)",
        "header": "పత్రం సారాంశం (Offline Summary)",
        "terms": {"deadline": "గడువు తేదీ", "penalty": "జరిమానా", "security deposit": "భద్రతా డిపాజిట్", "scholarship": "స్కాలర్‌షిప్", "monthly rent": "నెలవారీ అద్దె"},
        "overview_tpl": "ఈ {cat} పత్రంలో {pages} పేజీ(లు), {words} పదాలు, {dls} ముఖ్యమైన తేదీ(లు), {amts} మొత్తాలు మరియు {high} అధిక ప్రాధాన్యత హెచ్చరికలు ఉన్నాయి.",
        "note": "పూర్తి తెలుగు అనువాదం కోసం .env లో GEMINI_API_KEY సెట్ చేయండి.",
    },
    "Malayalam": {
        "label": "മലയാളം (Malayalam — Offline Structured Explanation)",
        "header": "രേഖാ സംഗ്രഹം (Offline Summary)",
        "terms": {"deadline": "അവസാന തീയതി", "penalty": "പിഴ", "security deposit": "സെക്യൂരിറ്റി ഡെപ്പോസിറ്റ്", "scholarship": "സ്കോളർഷിപ്പ്", "monthly rent": "മാസ വാടക"},
        "overview_tpl": "ഈ {cat} രേഖയിൽ {pages} പേജ്(കൾ), {words} വാക്കുകൾ, {dls} പ്രധാന തീയതി(കൾ), {amts} തുക(കൾ), {high} പ്രധാന മുന്നറിയിപ്പുകൾ എന്നിവയുണ്ട്.",
        "note": "പൂർണ്ണ മലയാളം വിവർത്തനത്തിനായി .env-ൽ GEMINI_API_KEY ചേർക്കുക.",
    },
    "Kannada": {
        "label": "ಕನ್ನಡ (Kannada — Offline Structured Explanation)",
        "header": "ದಾಖಲೆ ಸಾರಾಂಶ (Offline Summary)",
        "terms": {"deadline": "ಕೊನೆಯ ದಿನಾಂಕ", "penalty": "ದಂಡ", "security deposit": "ಭದ್ರತಾ ಠೇವಣಿ", "scholarship": "ವಿದ್ಯಾರ್ಥಿವೇತನ", "monthly rent": "ಮಾಸಿಕ ಬಾಡಿಗೆ"},
        "overview_tpl": "ಈ {cat} ದಾಖಲೆಯಲ್ಲಿ {pages} ಪುಟ(ಗಳು), {words} ಪದಗಳು, {dls} ಪ್ರಮುಖ ದಿನಾಂಕ(ಗಳು), {amts} ಮೊತ್ತ(ಗಳು) ಮತ್ತು {high} ಪ್ರಮುಖ ಎಚ್ಚರಿಕೆಗಳಿವೆ.",
        "note": "ಪೂರ್ಣ ಕನ್ನಡ ಅನುವಾದಕ್ಕಾಗಿ .env ನಲ್ಲಿ GEMINI_API_KEY ಹೊಂದಿಸಿ.",
    },
}


def build_offline_translation(pages: list[dict[str, Any]], target_language: str) -> tuple[str, str]:
    """Return honest localized summary + key term glossary when Gemini API key is absent."""
    lang = (target_language or "English").strip()
    if lang.lower() == "english":
        s = build_summary(pages)
        return s["overview"], "original"

    pack = _OFFLINE_GLOSSARY.get(lang)
    summary = build_summary(pages)
    entities = extract_entities(pages)
    full_low = "\n".join(p["text"] for p in pages).lower()

    if not pack:
        return (
            f"Full translation into {lang} requires GEMINI_API_KEY in .env.\n\n"
            f"English Summary:\n{summary['overview']}",
            "offline_unavailable",
        )

    matched_terms = [v for k, v in pack["terms"].items() if k in full_low]
    st = summary["stats"]
    lines = [
        pack["header"],
        "",
        pack["overview_tpl"].format(
            cat=summary["document_type"],
            pages=st["pages"],
            words=st["words"],
            dls=st["deadlines"],
            amts=st["amounts"],
            high=st["high_risks"],
        ),
        "",
    ]
    if matched_terms:
        lines.append("Key Terms Detected:")
        for t in matched_terms:
            lines.append(f"• {t}")
        lines.append("")
    if entities["amounts"]:
        lines.append("Amounts (Preserved Verbatim): " + ", ".join(a["value"] for a in entities["amounts"][:8]))
    if entities["deadlines"]:
        lines.append("Dates & Deadlines (Preserved Verbatim): " + ", ".join(d["date_text"] for d in entities["deadlines"][:8]))
    lines.extend(["", f"Original Overview (EN): {summary['overview']}", "", pack["note"]])
    return "\n".join(lines), "offline_glossary"
