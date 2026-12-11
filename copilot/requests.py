"""Borrower request list, missing-item tracking and reminder scheduling."""
from datetime import date

from .config import SETTINGS, load
from .store import Store

ACTIVE_STAGES = {"call_done", "term_sheet_sent", "docs_collecting", "lender_review", "approved", "closing"}


def _d(s):
    return date.fromisoformat(s[:10]) if s else None


def requirements(loan_type: str) -> list[dict]:
    return load("doc_requirements.json")[loan_type]


def build_request_list(store: Store, deal_id: str, received: list[str] = (), as_of: date | None = None) -> list[dict]:
    as_of = as_of or date.today()
    deal = store.get_deal(deal_id)
    for r in requirements(deal["loan_type"]):
        status = "received" if r["key"] in received else "requested"
        store.x("INSERT OR IGNORE INTO items(deal_id,doc_key,name,source,status,requested_at,received_at) VALUES(?,?,?,?,?,?,?)",
                (deal_id, r["key"], r["name"], r["from"], status, as_of.isoformat(),
                 as_of.isoformat() if status == "received" else None))
    store.audit("claude", "request_list_built", deal_id, {"received": list(received)})
    return items(store, deal_id)


def items(store: Store, deal_id: str) -> list[dict]:
    return store.q("SELECT doc_key,name,source,status,requested_at,received_at,reminder_count,last_reminder_at "
                   "FROM items WHERE deal_id=? ORDER BY id", (deal_id,))


def mark_received(store: Store, deal_id: str, doc_key: str, as_of: date | None = None):
    as_of = as_of or date.today()
    store.x("UPDATE items SET status='received', received_at=? WHERE deal_id=? AND doc_key=?", (as_of.isoformat(), deal_id, doc_key))
    store.audit("owner", "item_received", deal_id, doc_key)


def outstanding(store: Store, as_of: date, deal_id: str | None = None) -> list[dict]:
    sql = "SELECT * FROM items WHERE status='requested'" + (" AND deal_id=?" if deal_id else "")
    rows = store.q(sql, (deal_id,) if deal_id else ())
    for r in rows:
        r["days_outstanding"] = (as_of - _d(r["requested_at"])).days
    return sorted(rows, key=lambda r: -r["days_outstanding"])


def reminders_due(store: Store, as_of: date) -> list[dict]:
    """Group overdue borrower items per deal following the cadence (e.g. day 2, 5, 9)."""
    cadence = SETTINGS["reminder_cadence_days"]
    max_n = SETTINGS["max_reminders_before_call"]
    deals = {d["id"]: d for d in store.deals()}
    grouped = {}
    for it in outstanding(store, as_of):
        deal = deals.get(it["deal_id"])
        if not deal or deal["stage"] not in ACTIVE_STAGES or it["source"] != "borrower":
            continue
        n = it["reminder_count"] or 0
        if n >= max_n:
            action = "call"
        else:
            # cadence is days since the original request
            action = "remind" if it["days_outstanding"] >= cadence[min(n, len(cadence) - 1)] else None
        if not action:
            continue
        g = grouped.setdefault(deal["id"], {"deal_id": deal["id"], "borrower": deal["borrower"]["name"],
                                            "email": deal["borrower"]["email"], "items": [], "action": "remind",
                                            "reminder_number": 0})
        g["items"].append({"doc_key": it["doc_key"], "name": it["name"], "days": it["days_outstanding"]})
        g["reminder_number"] = max(g["reminder_number"], n + 1)
        if action == "call":
            g["action"] = "call"  # too many reminders: the loan officer should call, not email again
    return list(grouped.values())


def reminder_text(deal: dict, due: dict, owner: str) -> tuple[str, str]:
    """Template fallback. In production Claude writes this using get_lessons('reminder')."""
    first = deal["borrower"]["name"].split()[0]
    lines = "\n".join(f"  - {i['name']}" for i in due["items"])
    addr = deal["property"]["address"]
    tone = {1: "Quick reminder", 2: "Following up", 3: "Checking in one more time"}.get(due["reminder_number"], "Following up")
    subject = f"{tone}: items for {addr}"
    body = (f"Hi {first},\n\n{tone} on the file for {addr}. To keep us on track for closing, "
            f"I still need:\n{lines}\n\nYou can upload them in your checklist link or reply to this email. "
            f"If anything is holding you up, let me know and we'll figure it out.\n\nThanks,\n{owner}")
    return subject, body


def record_reminder(store: Store, deal_id: str, doc_keys: list[str], as_of: date):
    for k in doc_keys:
        store.x("UPDATE items SET reminder_count=reminder_count+1, last_reminder_at=? WHERE deal_id=? AND doc_key=?",
                (as_of.isoformat(), deal_id, k))
