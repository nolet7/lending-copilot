"""Draft -> approve -> execute.

Claude can create drafts but cannot approve them. Each draft gets a random one-time
code that goes only to the owner's private channel (Slack DM / approval inbox).
The owner approves by saying or typing that code ("approve 14, code 482913").
Execution checks the approved text's hash, so nothing can change after approval.
"""
import difflib
import hashlib
import json
import os
import secrets
from datetime import datetime, timedelta, timezone

from . import adapters, guardrails
from .config import SETTINGS
from .store import Store, now_iso


MAX_CODE_ATTEMPTS = 3


def _h(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def _notify_owner(store: Store, draft_id: int, code: str, summary: str):
    """Deliver the code ONLY to the owner: the owner_messages table (read by the approval inbox, never by
    an MCP tool), plus a Slack DM from the bot (pilot) or a private webhook."""
    store.x("INSERT INTO owner_messages(ts,draft_id,code,summary) VALUES(?,?,?,?)", (now_iso(), draft_id, code, summary))
    text = f"Draft #{draft_id}: {summary}\nApproval code: *{code}*  (say \"approve {draft_id}, code {code}\")"
    try:
        if os.environ.get("SLACK_BOT_TOKEN") and os.environ.get("SLACK_OWNER_USER_ID"):
            from .live import slack
            slack.post(os.environ["SLACK_OWNER_USER_ID"], text)
        elif os.environ.get("OWNER_SLACK_DM_WEBHOOK"):
            adapters._post_json(os.environ["OWNER_SLACK_DM_WEBHOOK"], {"text": text})
    except Exception as e:  # never block drafting on a notification failure
        store.audit("copilot", "owner_notify_failed", draft_id, str(e))


def owner_code(store: Store, draft_id: int) -> str | None:
    """For the owner's approval inbox ONLY. Not exposed through MCP."""
    r = store.q("SELECT code FROM owner_messages WHERE draft_id=? ORDER BY id DESC LIMIT 1", (draft_id,))
    return r[0]["code"] if r else None


def create_draft(store: Store, deal_id: str, kind: str, channel: str, recipient: str, body: str,
                 subject: str | None = None, created_by: str = "claude") -> dict:
    guardrails.check_channel(channel)
    warnings = guardrails.scan(f"{subject or ''}\n{body}", kind)
    risk = guardrails.KIND_RISK.get(kind, "internal_alert")
    code = f"{secrets.randbelow(10**6):06d}"
    draft_id = store.x(
        "INSERT INTO drafts(deal_id,kind,risk,channel,recipient,subject,body,body_hash,warnings,status,code_hash,created_at,created_by)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (deal_id, kind, risk, channel, recipient, subject, body, _h(body), json.dumps(warnings), "pending",
         "", now_iso(), created_by))
    store.x("UPDATE drafts SET code_hash=? WHERE id=?", (_h(f"{draft_id}:{code}"), draft_id))
    _notify_owner(store, draft_id, code, f"{kind} for {deal_id} -> {recipient}")
    store.audit(created_by, "draft_created", draft_id, {"kind": kind, "deal": deal_id, "warnings": len(warnings)})
    return {"draft_id": draft_id, "status": "pending", "risk": risk, "warnings": warnings,
            "next": "Waiting for the owner's approval code. Read the draft aloud or show it; do not send."}


def get_draft(store: Store, draft_id: int) -> dict:
    rows = store.q("SELECT * FROM drafts WHERE id=?", (draft_id,))
    if not rows:
        raise KeyError(f"no draft {draft_id}")
    d = rows[0]
    d.pop("code_hash", None)  # never expose
    d["warnings"] = json.loads(d["warnings"] or "[]")
    return d


def list_drafts(store: Store, status: str = "pending") -> list[dict]:
    out = []
    for r in store.q("SELECT id FROM drafts WHERE status=? ORDER BY id", (status,)):
        d = get_draft(store, r["id"])
        out.append({k: d[k] for k in ("id", "deal_id", "kind", "risk", "channel", "recipient", "subject", "created_at", "warnings")})
    return out


def _verify(store: Store, draft_id: int, code: str) -> dict:
    row = store.q("SELECT * FROM drafts WHERE id=?", (draft_id,))
    if not row:
        raise KeyError(f"no draft {draft_id}")
    row = row[0]
    if row["status"] != "pending":
        raise guardrails.GuardrailViolation(f"Draft {draft_id} is already {row['status']}.")
    created = datetime.fromisoformat(row["created_at"])
    if datetime.now(timezone.utc) - created > timedelta(hours=SETTINGS["approval_code_ttl_hours"]):
        raise guardrails.GuardrailViolation("Approval code expired. Ask Claude to re-draft.")
    fails = store.q("SELECT COUNT(*) n FROM audit WHERE action='approval_code_rejected' AND ref=?", (str(draft_id),))[0]["n"]
    if fails >= MAX_CODE_ATTEMPTS:
        raise guardrails.GuardrailViolation(f"Draft {draft_id} is locked after {fails} wrong codes. Ask Claude to re-draft.")
    if not secrets.compare_digest(row["code_hash"], _h(f"{draft_id}:{str(code).strip()}")):
        store.audit("unknown", "approval_code_rejected", draft_id)
        raise guardrails.GuardrailViolation("Approval code doesn't match. Only the owner's code approves a draft.")
    return row


def approve(store: Store, draft_id: int, code: str, edited_body: str | None = None, note: str | None = None) -> dict:
    row = _verify(store, draft_id, code)
    final = edited_body if edited_body is not None else row["body"]
    if edited_body is not None:
        guardrails.scan(final, row["kind"])  # still blocks SSNs etc. in owner edits
    sim = round(difflib.SequenceMatcher(None, row["body"], final).ratio(), 3)
    store.x("UPDATE drafts SET status='approved', decided_at=?, final_body=?, final_hash=?, similarity=?, decision_note=? WHERE id=?",
            (now_iso(), final, _h(final), sim, note, draft_id))
    from . import learning
    learning.record(store, row["kind"], draft_id, row["body"], final, sim, "approved", note)
    store.audit("owner", "draft_approved", draft_id, {"edited": edited_body is not None, "similarity": sim})
    return {"draft_id": draft_id, "status": "approved", "edited": edited_body is not None, "similarity": sim}


def reject(store: Store, draft_id: int, code: str, reason: str) -> dict:
    row = _verify(store, draft_id, code)
    store.x("UPDATE drafts SET status='rejected', decided_at=?, decision_note=? WHERE id=?", (now_iso(), reason, draft_id))
    from . import learning
    learning.record(store, row["kind"], draft_id, row["body"], "", 0.0, "rejected", reason)
    store.audit("owner", "draft_rejected", draft_id, reason)
    return {"draft_id": draft_id, "status": "rejected"}


def execute(store: Store, draft_id: int) -> dict:
    """Run an approved draft through its adapter. Only approved, unchanged, unexpired drafts run."""
    row = store.q("SELECT * FROM drafts WHERE id=?", (draft_id,))[0]
    if row["status"] != "approved":
        raise guardrails.GuardrailViolation(f"Draft {draft_id} is '{row['status']}', not approved. Nothing was sent.")
    if _h(row["final_body"]) != row["final_hash"]:
        raise guardrails.GuardrailViolation("Approved text was modified after approval. Blocked.")
    decided = datetime.fromisoformat(row["decided_at"])
    if datetime.now(timezone.utc) - decided > timedelta(hours=SETTINGS["approved_draft_ttl_hours"]):
        raise guardrails.GuardrailViolation("Approval is stale. Re-approve before sending.")
    guardrails.check_channel(row["channel"])
    result = adapters.dispatch(row)
    _after_execute(store, row)
    store.x("UPDATE drafts SET status='executed', executed_at=?, execution_result=? WHERE id=?",
            (now_iso(), json.dumps(result), draft_id))
    store.audit("copilot", "draft_executed", draft_id, result)
    return {"draft_id": draft_id, "status": "executed", "result": result}


def _after_execute(store: Store, row: dict):
    """Side effects that happen only after an approved draft runs."""
    from datetime import date
    if row["kind"] == "reminder":
        from .requests import outstanding, record_reminder
        keys = [i["doc_key"] for i in outstanding(store, date.today(), row["deal_id"]) if i["source"] == "borrower"]
        record_reminder(store, row["deal_id"], keys, date.today())
    elif row["kind"] == "playbook_update":
        from .learning import apply_playbook_update
        apply_playbook_update(row["recipient"], row["final_body"], date.today().isoformat())
