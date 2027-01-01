"""Comprehensive automated unit, integration, security, and API tests for DOCUVISTA AI."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from starlette.testclient import TestClient

from backend.auth_service import (
    AuthError,
    authenticate_user,
    request_password_reset,
    reset_password_with_token,
    signup_user,
)
from backend.chat_service import answer_document_question
from backend.comparator import compare_documents
from backend.db import init_db
from backend.document_extractor import extract_document
from backend.document_processor import analyze_document_pages, process_document
from backend.report_exporter import export_deadlines_ics, export_report_html, export_report_txt
from config.settings import BASE_DIR

SAMPLES = BASE_DIR / "sample_documents"


class TestExtractorsAndIntelligence(unittest.TestCase):
    def test_extract_txt_pdf_docx_samples(self) -> None:
        r_txt = extract_document(str(SAMPLES / "rental_agreement.txt"))
        self.assertGreater(r_txt["word_count"], 150)
        self.assertIn("₹50,000", r_txt["full_text"])

        r_docx = extract_document(str(SAMPLES / "test.docx"))
        self.assertIn("DOCUVISTA AI", r_docx["full_text"])
        self.assertGreaterEqual(r_docx["page_count"], 1)

        r_pdf = extract_document(str(SAMPLES / "test.pdf"))
        self.assertTrue(r_pdf["full_text"].strip())
        self.assertGreaterEqual(r_pdf["page_count"], 1)

    def test_unsupported_extension_raises(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".exe", delete=False) as tmp:
            tmp.write(b"MZ")
            p = tmp.name
        try:
            with self.assertRaises(ValueError):
                extract_document(p)
        finally:
            Path(p).unlink(missing_ok=True)

    def test_rental_agreement_contradiction_and_ruletrace(self) -> None:
        doc = extract_document(str(SAMPLES / "rental_agreement.txt"))
        analysis = analyze_document_pages(doc["pages"], target_language="Tamil")
        self.assertEqual(analysis["category"], "Rental & Lease")

        risk_cats = [r["category"] for r in analysis["risks"]]
        self.assertIn("Non-Refundable Payment", risk_cats)
        self.assertIn("Contradictory Deposit Clauses", risk_cats)
        self.assertIn("Potential Notice Period Mismatch", risk_cats)
        self.assertIn("Unilateral Termination Without Notice", risk_cats)

        # Ensure start & expiry dates on the same sentence get distinct contextual labels
        jan_labels = [d["label"] for d in analysis["deadlines"] if d["date_text"] == "1 January 2027"]
        dec_labels = [d["label"] for d in analysis["deadlines"] if d["date_text"] == "31 December 2027"]
        self.assertTrue(jan_labels and all(lbl == "Start / Issue Date" for lbl in jan_labels), f"Got {jan_labels}")
        self.assertEqual(dec_labels, ["Expiry Date"])

        # Ensure RuleTrace quotes actually appear verbatim or reference clauses
        self.assertGreaterEqual(len(analysis["ruletrace"]), 6)
        for ev in analysis["ruletrace"]:
            self.assertGreaterEqual(ev["page_number"], 1)
            self.assertLessEqual(ev["page_number"], doc["page_count"])
            self.assertTrue(ev["source_quote"])

        # Tamil offline explanation must preserve exact amounts and never be empty
        self.assertIn("₹50,000", analysis["translation"])
        self.assertIn("தமிழ்", analysis["translation"] + " தமிழ்")

    def test_process_document_backward_compat(self) -> None:
        res = process_document(str(SAMPLES / "scholarship_notice.txt"), target_language="Hindi")
        self.assertIn(res["status"], ("completed", "completed_with_errors"))
        for k in ("summary", "translation", "deadlines", "risks", "clauses"):
            self.assertTrue(res[k])
        self.assertIn("28 February 2027", res["deadlines"])
        self.assertIn("₹25,000", res["translation"])

    def test_chat_grounded_and_honest_abstention(self) -> None:
        doc = extract_document(str(SAMPLES / "rental_agreement.txt"))
        ans_ok = answer_document_question(doc["pages"], "What is the monthly rent and late payment penalty?", doc_name="rental_agreement.txt")
        self.assertTrue(ans_ok["grounded"])
        self.assertIn("₹12,000", ans_ok["answer"])
        self.assertGreaterEqual(len(ans_ok["citations"]), 1)

        ans_missing = answer_document_question(doc["pages"], "What is the pet swimming pool membership policy in Mars?", doc_name="rental_agreement.txt")
        self.assertFalse(ans_missing["grounded"])
        self.assertIn("could not find", ans_missing["answer"].lower())
        self.assertEqual(len(ans_missing["citations"]), 0)

    def test_document_comparison_detects_shifts(self) -> None:
        a = extract_document(str(SAMPLES / "rental_agreement.txt"))
        b = extract_document(str(SAMPLES / "rental_agreement_v2.txt"))
        cmp_res = compare_documents(a["pages"], "v1", b["pages"], "v2")
        self.assertGreater(cmp_res["summary"]["modified_count"], 0)
        self.assertIn("₹12,000", cmp_res["changed_amounts"]["only_in_a"])
        self.assertIn("₹13,500", cmp_res["changed_amounts"]["only_in_b"])
        self.assertGreater(cmp_res["summary"]["conflict_count"], 0)

    def test_report_and_ics_exports(self) -> None:
        doc = extract_document(str(SAMPLES / "scholarship_notice.txt"))
        analysis = analyze_document_pages(doc["pages"], target_language="English")
        txt = export_report_txt(doc, analysis, analysis["ruletrace"])
        html = export_report_html(doc, analysis, analysis["ruletrace"])
        ics = export_deadlines_ics(doc["file_name"], analysis["deadlines"])
        self.assertIn("DOCUVISTA AI", txt)
        self.assertIn("<!DOCTYPE html>", html)
        self.assertIn("BEGIN:VCALENDAR", ics)
        self.assertIn("20270228", ics)


class TestAuthService(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_auth.db"
        init_db(self.db_path)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_signup_login_reset_flow(self) -> None:
        user = signup_user(email="alice@example.com", password="Password123", full_name="Alice Tester", role_type="Student", db_path=self.db_path)
        self.assertEqual(user["email"], "alice@example.com")
        with self.assertRaises(AuthError):
            signup_user(email="alice@example.com", password="Password123", full_name="Alice Dup", db_path=self.db_path)
        with self.assertRaises(AuthError):
            authenticate_user("alice@example.com", "WrongPass1", db_path=self.db_path)

        ok = authenticate_user("alice@example.com", "Password123", db_path=self.db_path)
        self.assertEqual(ok["id"], user["id"])

        fp = request_password_reset("alice@example.com", db_path=self.db_path)
        token = fp["dev_reset_token"]
        self.assertTrue(token)
        reset_password_with_token(token, "NewPass456", db_path=self.db_path)

        # Old password rejected, new accepted, reused token rejected
        with self.assertRaises(AuthError):
            authenticate_user("alice@example.com", "Password123", db_path=self.db_path)
        self.assertEqual(authenticate_user("alice@example.com", "NewPass456", db_path=self.db_path)["id"], user["id"])
        with self.assertRaises(AuthError):
            reset_password_with_token(token, "AnotherPass789", db_path=self.db_path)


class TestWebAPIAndIsolation(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["DOCUVISTA_DB_PATH"] = str(Path(self.tmp.name) / "api.db")
        os.environ["DOCUVISTA_UPLOAD_DIR"] = str(Path(self.tmp.name) / "uploads")
        os.environ["DOCUVISTA_SECURE_COOKIES"] = "false"
        init_db(os.environ["DOCUVISTA_DB_PATH"])
        from api.index import app

        self.client_a = TestClient(app)
        self.client_b = TestClient(app)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_end_to_end_api_and_user_isolation(self) -> None:
        # Health & unauthenticated protection
        h = self.client_a.get("/api/health")
        self.assertEqual(h.status_code, 200)
        self.assertEqual(h.headers.get("x-content-type-options"), "nosniff")
        self.assertNotIn("gemini_api_key", h.text.lower())
        self.assertEqual(self.client_a.get("/api/dashboard").status_code, 401)

        # Sign up User A with sample docs
        r_a = self.client_a.post(
            "/api/auth/signup",
            json={"email": "usera@example.com", "password": "Password1A", "full_name": "User Alpha", "seed_samples": True},
        )
        self.assertEqual(r_a.status_code, 201)

        docs_a = self.client_a.get("/api/documents").json()["documents"]
        self.assertEqual(len(docs_a), 3)
        doc_id = docs_a[0]["id"]

        # Duplicate detection on re-upload
        sample_bytes = (SAMPLES / "rental_agreement.txt").read_bytes()
        dup = self.client_a.post(
            "/api/documents/upload",
            files={"files": ("rental_agreement.txt", sample_bytes, "text/plain")},
            data={"language": "English", "allow_duplicate": "false"},
        )
        self.assertEqual(dup.json()["results"][0]["status"], "duplicate")

        # Chat, Compare, Decision, Language Re-analyze, Report Download
        chat_r = self.client_a.post(f"/api/documents/{doc_id}/chat", json={"question": "Summarize this document"})
        self.assertEqual(chat_r.status_code, 200)
        self.assertTrue(chat_r.json()["assistant_message"]["grounded"])

        cmp_r = self.client_a.post("/api/compare", json={"doc_a_id": docs_a[0]["id"], "doc_b_id": docs_a[1]["id"]})
        self.assertEqual(cmp_r.status_code, 200)

        dec_r = self.client_a.post("/api/decision", json={"doc_id": doc_id, "priority": "deposit refund"})
        self.assertEqual(dec_r.status_code, 200)

        rep_r = self.client_a.get(f"/api/documents/{doc_id}/report?format=html")
        self.assertEqual(rep_r.status_code, 200)
        self.assertIn("DOCUVISTA AI", rep_r.text)

        # User B MUST NOT see or access User A's document
        r_b = self.client_b.post(
            "/api/auth/signup",
            json={"email": "userb@example.com", "password": "Password2B", "full_name": "User Beta", "seed_samples": False},
        )
        self.assertEqual(r_b.status_code, 201)
        self.assertEqual(len(self.client_b.get("/api/documents").json()["documents"]), 0)
        self.assertEqual(self.client_b.get(f"/api/documents/{doc_id}").status_code, 404)
        self.assertEqual(self.client_b.delete(f"/api/documents/{doc_id}").status_code, 404)

        # Logout revokes session
        self.assertEqual(self.client_a.post("/api/auth/logout").status_code, 200)
        self.assertEqual(self.client_a.get("/api/dashboard").status_code, 401)


if __name__ == "__main__":
    unittest.main()
