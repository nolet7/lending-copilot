"""Guardrail and workflow tests. Run: python -m pytest -q"""
import json
import os
import tempfile
from datetime import date
from pathlib import Path

import pytest

TMP = Path(tempfile.mkdtemp())
os.environ["COPILOT_STATE"] = str(TMP / "state")
os.environ["COPILOT_OUT"] = str(TMP / "out")

from copilot import approvals, learning, package, reports, requests, termsheet  # noqa: E402
from copilot.config import DATA, OWNER_CHANNEL  # noqa: E402
from copilot.guardrails import GuardrailViolation, scan  # noqa: E402
from copilot.store import Store  # noqa: E402

AS_OF = date(2026, 12, 10)


@pytest.fixture()
def s(tmp_path):
    return Store(tmp_path / "t.db")


def code_for(draft_id):
    for line in reversed(OWNER_CHANNEL.read_text().splitlines()):
        m = json.loads(line)
        if m["draft_id"] == draft_id:
            return m["code"]


def _draft(s, body="Hi Tasha, here is your request list.", kind="reminder", channel="email"):
    return approvals.create_draft(s, "D-1102", kind, channel, "tasha@morganpg.example", body, "Docs")


# ---------- approval lock ----------
def test_cannot_execute_without_approval(s):
    d = _draft(s)
    with pytest.raises(GuardrailViolation):
        approvals.execute(s, d["draft_id"])


def test_wrong_code_rejected_and_locks_after_three(s):
    d = _draft(s)
    for _ in range(3):
        with pytest.raises(GuardrailViolation):
            approvals.approve(s, d["draft_id"], "999999")
    with pytest.raises(GuardrailViolation, match="locked"):
        approvals.approve(s, d["draft_id"], code_for(d["draft_id"]))


def test_owner_code_approves_and_executes(s):
    d = _draft(s)
    approvals.approve(s, d["draft_id"], code_for(d["draft_id"]))
    r = approvals.execute(s, d["draft_id"])
    assert r["status"] == "executed" and r["result"]["mode"] == "dry_run"
    assert approvals.get_draft(s, d["draft_id"])["status"] == "executed"


def test_code_never_exposed_to_claude(s):
    d = _draft(s)
    assert "code_hash" not in approvals.get_draft(s, d["draft_id"])
    assert all("code" not in k for k in approvals.list_drafts(s)[0])


def test_tampered_approved_text_blocked(s):
    d = _draft(s)
    approvals.approve(s, d["draft_id"], code_for(d["draft_id"]))
    s.x("UPDATE drafts SET final_body=final_body||' Rate is 9%' WHERE id=?", (d["draft_id"],))
    with pytest.raises(GuardrailViolation, match="modified"):
        approvals.execute(s, d["draft_id"])


def test_sms_and_calls_blocked(s):
    for ch in ("sms", "call", "whatsapp"):
        with pytest.raises(GuardrailViolation):
            _draft(s, channel=ch)


def test_ssn_blocks_and_pricing_warns():
    with pytest.raises(GuardrailViolation):
        scan("SSN 123-45-6789", "reminder")
    msgs = " ".join(w["message"] for w in scan("We can do 10.5% and 2 points, you're approved", "lead_response"))
    assert "percentage" in msgs and "points" in msgs and "Approval" in msgs


def test_edit_becomes_lesson(s):
    d = _draft(s, kind="lead_response")
    approvals.approve(s, d["draft_id"], code_for(d["draft_id"]), "Hi Tasha! Shorter.", "too formal")
    les = learning.get_lessons(s, "lead_response")
    assert any(e["after"] == "Hi Tasha! Shorter." for e in les["recent_edits"])


# ---------- term sheet: never guesses ----------
def _fill(s, did):
    ex = json.loads((DATA / "extractions" / f"{did}.json").read_text())
    t = (DATA / "transcripts" / ex["transcript"]).read_text()
    return termsheet.fill(s.get_deal(did), ex["fields"], t, DATA / "templates" / "term_sheet_template.xlsx", TMP / f"{did}.xlsx")


def test_complete_call_fills_everything_but_pricing(s):
    r = _fill(s, "D-1102")
    assert r["counts"].get("missing", 0) == 0 and r["counts"].get("unverified", 0) == 0
    assert r["fields"]["purchase_price"] == 285000 and r["fields"]["arv"] == 510000
    assert "Interest Rate" in r["lo_to_set"] and "Stated FICO (credit)" in r["lo_to_set"]


def test_pricing_never_written_even_if_extracted(s):
    from openpyxl import load_workbook
    _fill(s, "D-1103")  # extraction contains interest_rate=10 and FICO 760
    ws = load_workbook(TMP / "D-1103.xlsx")["Term Sheet"]
    assert ws["B24"].value is None and ws["B21"].value is None


def test_hallucinated_and_vague_values_are_blanked(s):
    r = _fill(s, "D-1104")
    assert "term_months" not in r["fields"]          # quote not in transcript
    assert "purchase_price" not in r["fields"]       # "around ninety"
    assert any("Term (months)" in q for q in r["open_questions"])


def test_quote_matching():
    t = "Purchase price is $285,000 and I already emailed you"
    assert termsheet.quote_in_transcript("purchase price is $285,000", t)
    assert not termsheet.quote_in_transcript("purchase price is $300,000 firm", t)
    assert 285000 in termsheet.numbers_in("$285,000") and 45000 in termsheet.numbers_in("45 grand")


# ---------- tracking, package, reports ----------
def test_reminder_cadence_and_call_escalation(s):
    due = {g["deal_id"]: g for g in requests.reminders_due(s, AS_OF)}
    assert due["D-1092"]["action"] == "call"
    assert due["D-1090"]["action"] == "remind"


def test_package_finds_stale_and_missing(s):
    r = package.check_package(s, "D-1085", AS_OF)
    assert not r["ready"]
    assert any("Stale" in g for g in r["gaps"]) and any("Insurance" in g for g in r["gaps"])
    assert any("Loan-to-ARV" in w for w in r["warnings"])


def test_borrower_checklist_has_no_internal_info(s):
    cl = package.borrower_checklist(s, "D-1085")
    page = Path(cl["html"]).read_text()
    assert "Harbor Point" not in page and "%" not in page.split("<style>")[0] + page.split("</style>")[1]


def test_brief_and_scoreboard(s):
    b = reports.daily_brief(s, AS_OF)
    assert b["voice_script"].startswith("Good morning") and b["calls"]
    sb = reports.weekly_scoreboard(s, AS_OF)
    assert sb["funnel_90d"][0]["count"] >= sb["funnel_90d"][-1]["count"]
    assert Path(sb["html"]).exists()


def test_crm_check_finds_seeded_gaps(s):
    ids = {r["deal_id"] for r in reports.crm_field_check(s)}
    assert {"D-1085", "D-1090"} <= ids
