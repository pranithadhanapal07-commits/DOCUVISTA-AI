# DOCUVISTA AI

**Understand Every Document. Make Better Decisions.**

DOCUVISTA AI is an AI-powered multilingual document intelligence and decision-support platform built with a **Starlette + HTML/CSS/JS SaaS web app** (Vercel-ready) and a companion **Streamlit workspace**, both powered by the same grounded Python backend.

## Key Capabilities

- **Premium SaaS Web Interface**: Landing page, hero product preview, FAQ, scrypt-salted authentication (Sign Up, Login, Logout, Forgot & Reset Password), collapsible sidebar, responsive desktop/tablet/mobile layout, real SVG analytics charts.
- **Page-Aware Multi-Format Extraction**: PDF (`pypdf` + pure-Python fallback), DOCX (`python-docx` + pure-Python XML/table fallback), TXT/MD/CSV, and images (Gemini Vision OCR or Tesseract when available — never fabricates text).
- **Document Intelligence & Multilingual Support**: Classification, summaries, key entities (dates, deadlines, amounts, parties, orgs, emails, obligations, consequences), plain-language explanations, checklists, and English, Tamil (தமிழ்), Hindi (हिन्दी), Telugu, Malayalam, and Kannada support.
- **RuleTrace Evidence Verification**: Links extracted claims to verbatim quotes, exact page numbers, offsets, and confidence indicators. One-click Source Inspector highlights the exact text on the page.
- **Risk Inspector**: Flags non-refundable terms, auto-renewals, unilateral termination, late penalties, ambiguous phrasing, missing sections, and **cross-clause contradictions** (with explicit non-legal-advice disclaimer).
- **Grounded AI Document Chat**: Multi-turn document Q&A with clickable page citations, follow-up chips, persistent DB history, and honest abstention when information is absent.
- **Compare Documents**: Side-by-side comparison detecting added, removed, and modified clauses, changed dates, changed amounts, and potential conflicts.
- **Decision Assistant**: Structured 6-part decision brief with user-priority focus — never decides on behalf of users.
- **Persistence & Security**: Zero-setup SQLite WAL database (`data/docuvista.db`) with strict `user_id` scoping, SHA-256 duplicate detection, HttpOnly session cookies, and security headers. Optional Supabase Postgres/RLS adapter + full SQL migration in `config/supabase_schema.sql`.
- **Exports**: Downloadable HTML (printable), TXT, JSON analysis reports, and RFC 5545 `.ics` deadline calendars.

## Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Optional environment configuration

Copy `.env.example` to `.env` to enable optional Gemini Live AI or Supabase:

- Without `.env`, DOCUVISTA AI runs cleanly out of the box using the local **SQLite** database and deterministic **Local Evidence Engine**.
- Set `GEMINI_API_KEY` for live Gemini summaries, full multilingual translations, generative RAG chat, and Vision OCR.
- Set `SUPABASE_URL` and `SUPABASE_ANON_KEY` (and apply `config/supabase_schema.sql`) to connect Supabase.

### 3. Run the SaaS Web App (Recommended)

```bash
python web_server.py
```

Open `http://127.0.0.1:8000` in your browser.

### 4. Run the Companion Streamlit App

```bash
streamlit run app.py
```

### 5. Run the Automated Test Suite

```bash
python -m unittest discover -s tests -v
```

## Project Structure

```
DOCUVISTA-AI/
├── api/index.py                 # Starlette ASGI REST API & SPA server (Vercel-ready)
├── public/                      # Responsive SaaS frontend (index.html, styles.css, app.js)
├── web_server.py                # Local Uvicorn launcher
├── vercel.json                  # Vercel deployment configuration
├── app.py                       # Companion Streamlit app wired to the same backend
├── config/
│   ├── settings.py              # Safe env config (zero secrets exposed to frontend)
│   ├── supabase_client.py       # Optional Supabase adapter & diagnostics
│   └── supabase_schema.sql      # Complete Postgres + RLS + Storage policies
├── backend/
│   ├── db.py                    # SQLite WAL persistence (1:1 with Supabase schema)
│   ├── auth_service.py          # Scrypt auth, DB sessions, password reset tokens
│   ├── document_extractor.py    # Page-aware PDF/DOCX/TXT/Image extractor
│   ├── gemini_service.py        # Lazy Gemini client (text, JSON, Vision OCR)
│   ├── local_analyzer.py        # Grounded deterministic NLP & contradiction engine
│   ├── clause_extractor.py      # Clause extraction wrapper
│   ├── deadline_detector.py     # Deadline detection wrapper
│   ├── risk_detector.py         # Risk Inspector wrapper
│   ├── translation_service.py   # Multilingual service (EN/TA/HI/TE/ML/KN)
│   ├── ruletrace_engine.py      # Verifiable evidence extraction
│   ├── chat_service.py          # Grounded multi-turn document Q&A
│   ├── comparator.py            # Side-by-side diff engine
│   ├── decision_engine.py       # 6-part decision brief generator
│   ├── report_exporter.py       # HTML/TXT/JSON/.ics exporters
│   └── document_processor.py    # Full orchestration pipeline
├── sample_documents/            # Sample rental v1/v2, scholarship notice, PDF, DOCX, TXT
└── tests/test_docuvista.py      # Unit, integration, security & API tests
```
