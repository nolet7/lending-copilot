"""Lending Copilot MCP server.

Gives Claude the loan officer's pipeline as tools. Claude can read, draft, fill and check,
but cannot approve. Approval needs the owner's one-time code, which goes only to the owner.

Run locally (Claude desktop app, stdio):   python -m mcp_server.server
Run remotely (custom connector over HTTP): python -m mcp_server.server --http --port 8765
"""
import json
import sys
from datetime import date
from pathlib import Path

try:  # MCP Python SDK v2
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # v1
    from mcp.server.fastmcp import FastMCP as _Server

from copilot import approvals, learning, package, reports, requests, termsheet
from copilot.config import DATA, OUT, SETTINGS
from copilot.guardrails import GuardrailViolation
from copilot.store import Store

INSTRUCTIONS = """You are the loan officer's pipeline copilot for private lending (fix and flip and ground-up construction).
NON-NEGOTIABLE RULES:
1. Every outbound action (borrower or lender email, Slack post, CRM write, playbook change) is created with create_draft.
   You cannot approve drafts. Only the owner can, with the one-time code they receive privately. Never guess or ask for codes in bulk.
2. Never set or suggest pricing (rate, points, fees), credit decisions or money amounts. Leave them for the loan officer.
3. Never text or call borrowers. Email drafts only.
4. Term sheets: give every field an exact quote from the transcript. If you can't find it, leave the value null. Never guess.
5. Before drafting any message, call get_lessons(kind) and follow the playbook and the owner's past edits.
6. When reading by voice, keep it short: read the draft, its warnings, then ask 'approve, edit or reject?'."""

server = _Server(name="lending-copilot", instructions=INSTRUCTIONS)
_store = None


def store() -> Store:
    global _store
    if _store is None:
        _store = Store()
    return _store


def _day(s: str | None) -> date:
    return date.fromisoformat(s) if s else date.today()


def _safe(fn):
    """Turn guardrail violations into a clear message instead of a crash."""
    import functools

    @functools.wraps(fn)
    def wrap(*a, **kw):
        try:
            return fn(*a, **kw)
        except GuardrailViolation as e:
            return {"blocked": True, "reason": str(e)}
        except KeyError as e:
            return {"error": str(e)}
    return wrap


# ---------------- pipeline ----------------
@server.tool()
@_safe
def pipeline_overview(stage: str | None = None) -> list[dict]:
    """List active deals (id, borrower, stage, amount, next step). Optionally filter by stage key, e.g. 'docs_collecting'."""
    out = []
    for d in store().deals():
        if d["stage"] in ("funded", "lost") or (stage and d["stage"] != stage):
            continue
        out.append({"id": d["id"], "borrower": d["borrower"]["name"], "stage": d["stage"], "loan_type": d["loan_type"],
                    "amount": d.get("amount"), "property": d["property"]["address"], "next_step": d.get("next_step")})
    return out


@server.tool()
@_safe
def get_deal(deal_id: str) -> dict:
    """Full deal record including borrower, property, numbers, stage history and the request list."""
    d = store().get_deal(deal_id)
    d["request_list"] = requests.items(store(), deal_id)
    d["notes"] = store().q("SELECT created_at, text FROM notes WHERE deal_id=? ORDER BY id DESC LIMIT 5", (deal_id,))
    return d


@server.tool()
@_safe
def find_deals(text: str) -> list[dict]:
    """Find deals by borrower name, entity, email or address (case-insensitive)."""
    t = text.lower()
    return [{"id": d["id"], "borrower": d["borrower"]["name"], "stage": d["stage"], "property": d["property"]["address"]}
            for d in store().deals() if t in json.dumps([d["borrower"], d["property"]]).lower()]


@server.tool()
@_safe
def add_lead(name: str, email: str, loan_type: str, lead_source: str, message: str = "", phone: str = "",
             property_address: str = "") -> dict:
    """Record a new lead (e.g. from a web form or HubSpot). loan_type: fix_flip or ground_up."""
    from datetime import datetime
    ids = [int(d["id"].split("-")[1]) for d in store().deals()]
    deal_id = f"D-{max(ids) + 1}"
    d = {"id": deal_id, "created": datetime.now().isoformat(timespec="minutes"), "loan_type": loan_type,
         "borrower": {"name": name, "email": email, "phone": phone, "entity": "", "experience": 0},
         "property": {"address": property_address, "city": "", "state": "", "type": ""}, "lead_source": lead_source,
         "lead_message": message, "stage": "new_lead", "stage_history": [{"stage": "new_lead", "date": date.today().isoformat()}],
         "crm": {"borrower_name": name, "email": email, "lead_source": lead_source, "phone": phone, "loan_type": loan_type},
         "next_step": {"title": "first response", "due": date.today().isoformat()}}
    store().save_deal(d)
    store().audit("claude", "lead_added", deal_id)
    return {"deal_id": deal_id, "next": "Draft a first response with create_draft(kind='lead_response'). Include the booking link."}


# ---------------- drafting & approvals ----------------
@server.tool()
@_safe
def get_lessons(kind: str) -> dict:
    """Owner-approved playbook plus recent edits and rejections for a draft kind. Call before every draft.
    kinds: lead_response, call_summary, reminder, lender_alert, finalize_message."""
    return {**learning.get_lessons(store(), kind), "booking_link": SETTINGS["booking_link"], "owner": SETTINGS["owner_name"]}


@server.tool()
@_safe
def create_draft(deal_id: str, kind: str, channel: str, recipient: str, body: str, subject: str = "") -> dict:
    """Queue a draft for the owner's approval. Nothing is sent.
    kind: lead_response | reminder | finalize_message | borrower_checklist | lender_submission | lender_alert | crm_update | playbook_update
    channel: email | slack | hubspot | portal | internal   (sms and calls are blocked)."""
    return approvals.create_draft(store(), deal_id, kind, channel, recipient, body, subject or None)


@server.tool()
@_safe
def list_pending_drafts() -> list[dict]:
    """Drafts waiting for the owner's decision, with guardrail warnings."""
    return approvals.list_drafts(store(), "pending")


@server.tool()
@_safe
def get_draft(draft_id: int) -> dict:
    """Read a draft (to show it or read it aloud)."""
    return approvals.get_draft(store(), draft_id)


@server.tool()
@_safe
def approve_draft(draft_id: int, owner_code: str, edited_body: str | None = None, note: str | None = None) -> dict:
    """Approve a draft. owner_code is the 6-digit code the OWNER received privately and just said or typed.
    Never invent, reuse or guess a code. If the owner dictated edits, pass the full edited text in edited_body."""
    return approvals.approve(store(), draft_id, owner_code, edited_body, note)


@server.tool()
@_safe
def reject_draft(draft_id: int, owner_code: str, reason: str) -> dict:
    """Reject a draft with the owner's code and reason. The reason becomes a lesson for future drafts."""
    return approvals.reject(store(), draft_id, owner_code, reason)


@server.tool()
@_safe
def execute_approved_draft(draft_id: int) -> dict:
    """Run an APPROVED draft. Borrower email becomes a Gmail draft by default. In connector mode this returns the exact
    payload to pass unchanged to the Gmail, Slack or HubSpot connector."""
    return approvals.execute(store(), draft_id)


# ---------------- calls, term sheets, requests ----------------
@server.tool()
@_safe
def save_call_summary(deal_id: str, summary: str, tasks: list[dict], received_docs: list[str] | None = None) -> dict:
    """Save notes and tasks from a call and build the borrower request list.
    tasks: [{"title": ..., "due": "YYYY-MM-DD"}]. received_docs: doc keys already in hand (e.g. purchase_contract)."""
    s = store()
    s.x("INSERT INTO notes(deal_id,created_at,text) VALUES(?,datetime('now'),?)", (deal_id, summary))
    for t in tasks:
        s.x("INSERT INTO tasks(deal_id,title,due) VALUES(?,?,?)", (deal_id, t["title"], t.get("due")))
    items = requests.build_request_list(s, deal_id, received_docs or [])
    return {"saved": True, "tasks": len(tasks), "request_list": items,
            "next": "Draft the request list email (kind='reminder') and a HubSpot note (kind='crm_update') for approval."}


@server.tool()
@_safe
def fill_term_sheet(deal_id: str, fields: dict, transcript_text: str | None = None, transcript_file: str | None = None) -> dict:
    """Fill the Excel term sheet. fields = {key: {"value": ..., "quote": "<exact words from transcript>"}}.
    Pass transcript_text or a transcript_file name from sample_data/transcripts. Pricing, credit and money fields are never filled.
    Returns the file path, open questions and the fields left for the loan officer."""
    if transcript_file:
        transcript_text = (DATA / "transcripts" / Path(transcript_file).name).read_text()
    if not transcript_text:
        return {"error": "transcript_text or transcript_file is required to verify quotes"}
    out = OUT / "term_sheets" / f"{deal_id}_term_sheet.xlsx"
    return termsheet.fill(store().get_deal(deal_id), fields, transcript_text,
                          DATA / "templates" / "term_sheet_template.xlsx", out)


@server.tool()
@_safe
def mark_item_received(deal_id: str, doc_key: str) -> dict:
    """Mark a borrower document as received."""
    requests.mark_received(store(), deal_id, doc_key)
    return {"ok": True, "outstanding": [i["name"] for i in requests.outstanding(store(), date.today(), deal_id)]}


@server.tool()
@_safe
def missing_items(deal_id: str | None = None, as_of: str | None = None) -> list[dict]:
    """Outstanding documents (all deals or one), oldest first, with days outstanding."""
    return requests.outstanding(store(), _day(as_of), deal_id)


@server.tool()
@_safe
def reminders_due(as_of: str | None = None) -> list[dict]:
    """Deals whose missing items need a reminder today per the cadence. action='call' means stop emailing and have the LO call."""
    return requests.reminders_due(store(), _day(as_of))


# ---------------- borrower, lender, package ----------------
@server.tool()
@_safe
def build_borrower_checklist(deal_id: str) -> dict:
    """Build the borrower-facing checklist page (steps + documents). Publishing it to the borrower needs approval."""
    return package.borrower_checklist(store(), deal_id)


@server.tool()
@_safe
def check_submission_package(deal_id: str, as_of: str | None = None) -> dict:
    """Check a deal's lender package for missing or stale docs and lender guideline flags (information only, no decisions)."""
    return package.check_package(store(), deal_id, _day(as_of))


@server.tool()
@_safe
def assemble_submission_package(deal_id: str, as_of: str | None = None) -> dict:
    """Build the submission zip (ordered docs, index, gap report). Sending it to the lender needs a lender_submission draft."""
    ts = OUT / "term_sheets" / f"{deal_id}_term_sheet.xlsx"
    return package.assemble_package(store(), deal_id, _day(as_of), str(ts) if ts.exists() else None)


# ---------------- reports ----------------
@server.tool()
@_safe
def daily_brief(as_of: str | None = None) -> dict:
    """Who to call, overdue items, closings and pending approvals. voice_script is written to be read aloud."""
    return reports.daily_brief(store(), _day(as_of))


@server.tool()
@_safe
def weekly_scoreboard(week_end: str | None = None) -> dict:
    """Weekly funnel metrics vs last week, 90-day conversion funnel and the copilot learning trend. Includes Slack markdown and an HTML file."""
    return reports.weekly_scoreboard(store(), _day(week_end))


@server.tool()
@_safe
def crm_required_field_check() -> list[dict]:
    """Deals missing required HubSpot properties for their stage. Fixes go through crm_update drafts."""
    return reports.crm_field_check(store())


@server.tool()
@_safe
def improvement_report() -> dict:
    """Month-by-month: how often drafts were approved unedited, edited or rejected, by draft kind."""
    return learning.improvement_report(store())


@server.tool()
@_safe
def sync_from_hubspot() -> dict:
    """Pull the latest deals from the HubSpot 'Private Lending (Copilot)' pipeline (pilot / live mode)."""
    from copilot.live import hubspot
    return hubspot.sync_into(store())


def main():
    if "--http" in sys.argv:
        port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 8765
        try:
            server.run("streamable-http", host="0.0.0.0", port=port)
        except TypeError:  # v1 reads host/port from settings
            server.settings.host, server.settings.port = "0.0.0.0", port
            server.run("streamable-http")
    else:
        server.run("stdio")


if __name__ == "__main__":
    main()
