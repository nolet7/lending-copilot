"""Where approved drafts go. Default is dry_run (writes to out/outbox/).

Two production paths:
  A) Claude connectors (recommended in the client's Claude account): execute returns the exact
     approved payload, and Claude passes it unchanged to the Gmail / Slack / HubSpot connector.
     Those connector write tools stay on "Needs approval" in Claude's settings, a second lock.
  B) Server-side: set adapter_mode="live" plus SLACK_WEBHOOK_URL / HUBSPOT_TOKEN env vars.
Borrower email is only ever created as a Gmail DRAFT unless borrower_email_mode="send".
"""
import json
import os
import urllib.request

from .config import OUT, SETTINGS


def _post_json(url, payload, headers=None):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status


def dispatch(d: dict) -> dict:
    payload = {"draft_id": d["id"], "deal_id": d["deal_id"], "kind": d["kind"], "channel": d["channel"],
               "to": d["recipient"], "subject": d["subject"], "body": d["final_body"]}
    mode = SETTINGS.get("adapter_mode", "dry_run")

    if d["channel"] == "email" and d["risk"] == "borrower_message":
        payload["email_action"] = "create_draft" if SETTINGS["borrower_email_mode"] != "send" else "send"

    if mode == "dry_run":
        box = OUT / "outbox"
        box.mkdir(parents=True, exist_ok=True)
        path = box / f"{d['id']:04d}_{d['kind']}_{d['channel']}.json"
        path.write_text(json.dumps(payload, indent=2))
        return {"mode": "dry_run", "written": str(path.relative_to(OUT.parent))}

    if mode == "connector":
        # Claude reads this and calls the matching connector with the payload unchanged.
        return {"mode": "connector", "instruction": f"Call the {d['channel']} connector with this exact payload.",
                "payload": payload}

    if mode == "live":
        return _live(d, payload)

    raise ValueError(f"unknown adapter_mode {mode}")


def _live(d: dict, payload: dict) -> dict:
    """Pilot / production path. Raises on failure so the draft stays 'approved' and can be retried."""
    from .live import gmail, hubspot, slack
    ch = d["channel"]
    if ch == "email":
        # Approved email lands in Gmail Drafts; the owner presses Send. Auto-send only if borrower_email_mode="send".
        send = SETTINGS["borrower_email_mode"] == "send"
        return {"mode": "live", "gmail": gmail.create_draft(d["recipient"], d["subject"] or "", d["final_body"], send=send)}
    if ch == "slack":
        return {"mode": "live", "slack": slack.post(d["recipient"], (f"*{d['subject']}*\n" if d["subject"] else "") + d["final_body"])}
    if ch == "hubspot":
        from .store import Store
        deal = Store().get_deal(d["deal_id"])
        hs_id = deal.get("hubspot_id")
        if not hs_id:
            raise RuntimeError(f"{d['deal_id']} has no hubspot_id. Run sync_from_hubspot first.")
        result = {"mode": "live"}
        try:  # structured update: {"properties": {...}, "note": "..."}
            body = json.loads(d["final_body"])
        except ValueError:
            body = {"note": d["final_body"]}
        if body.get("properties"):
            hubspot.update_deal(hs_id, body["properties"])
            result["updated_properties"] = list(body["properties"])
        if body.get("note"):
            result["note_id"] = hubspot.add_note(hs_id, body["note"])
        return result
    # portal / internal: no external system; keep a record
    return dispatch_dry_run(d, payload)


def dispatch_dry_run(d: dict, payload: dict) -> dict:
    box = OUT / "outbox"
    box.mkdir(parents=True, exist_ok=True)
    path = box / f"{d['id']:04d}_{d['kind']}_{d['channel']}.json"
    path.write_text(json.dumps(payload, indent=2))
    return {"mode": "record", "written": str(path.name)}
