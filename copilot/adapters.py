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
        if d["channel"] == "slack" and os.environ.get("SLACK_WEBHOOK_URL"):
            status = _post_json(os.environ["SLACK_WEBHOOK_URL"], {"text": f"*{d['subject'] or d['kind']}*\n{d['final_body']}"})
            return {"mode": "live", "slack_status": status}
        if d["channel"] == "hubspot" and os.environ.get("HUBSPOT_TOKEN"):
            status = _post_json("https://api.hubapi.com/crm/v3/objects/notes",
                                {"properties": {"hs_note_body": d["final_body"], "hs_timestamp": d["decided_at"]}},
                                {"Authorization": f"Bearer {os.environ['HUBSPOT_TOKEN']}"})
            return {"mode": "live", "hubspot_status": status, "note": "Associate note to deal in HubSpot UI or via associations API."}
        return {"mode": "live", "status": "no live adapter for this channel; use connector mode", "payload": payload}

    raise ValueError(f"unknown adapter_mode {mode}")
