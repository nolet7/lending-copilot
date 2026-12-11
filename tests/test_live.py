"""Live adapters with mocked HTTP (no real Slack/HubSpot/Gmail calls)."""
import json
import os
import tempfile
from pathlib import Path

import pytest

os.environ.setdefault("COPILOT_STATE", tempfile.mkdtemp())
os.environ.setdefault("COPILOT_OUT", tempfile.mkdtemp())

from copilot import adapters  # noqa: E402
from copilot.config import DATA  # noqa: E402
from copilot.live import gmail, hubspot, slack  # noqa: E402


class Resp:
    def __init__(self, data, status=200):
        self._d, self.status_code, self.text = data, status, json.dumps(data)

    def json(self):
        return self._d


def test_slack_post_resolves_channel(monkeypatch):
    monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-test")
    monkeypatch.setenv("SLACK_CHANNELS", '{"#deals": "C123"}')
    sent = {}

    def fake_post(url, headers, json, timeout):
        sent.update(url=url, body=json, auth=headers["Authorization"])
        return Resp({"ok": True, "channel": "C123", "ts": "1.2"})
    monkeypatch.setattr(slack.requests, "post", fake_post)
    assert slack.post("#deals", "hi") == {"channel": "C123", "ts": "1.2"}
    assert sent["body"]["channel"] == "C123" and sent["auth"] == "Bearer xoxb-test"


def test_slack_unknown_channel_errors(monkeypatch):
    monkeypatch.setenv("SLACK_BOT_TOKEN", "x")
    monkeypatch.setenv("SLACK_CHANNELS", "{}")
    monkeypatch.delenv("SLACK_DEFAULT_CHANNEL", raising=False)
    with pytest.raises(RuntimeError, match="SLACK_CHANNELS"):
        slack.post("#nowhere", "hi")


def test_hubspot_roundtrip_keeps_shape():
    deal = next(d for d in json.loads((DATA / "deals.json").read_text()) if d["id"] == "D-1085")
    stage_ids = {k: f"s_{k}" for k, _, _ in hubspot.STAGES}
    props = hubspot.to_props(deal, stage_ids, "p1")
    assert props["dealstage"] == "s_approved" and props["copilot_deal_id"] == "D-1085"
    rec = {"id": "999", "properties": {k: (str(v) if v is not None else None) for k, v in props.items()} | {"createdate": "2026-10-28T09:00:00Z"}}
    back = hubspot.from_hubspot(rec, {v: k for k, v in stage_ids.items()})
    assert back["id"] == "D-1085" and back["hubspot_id"] == "999" and back["stage"] == "approved"
    assert back["arv"] == deal["arv"] and back["borrower"]["email"] == deal["borrower"]["email"]
    assert back["stage_history"] == deal["stage_history"]


def test_hubspot_retries_on_429(monkeypatch):
    monkeypatch.setenv("HUBSPOT_TOKEN", "pat")
    calls = iter([Resp({}, 429), Resp({"id": "42"})])
    monkeypatch.setattr(hubspot.requests, "request", lambda *a, **k: next(calls))
    monkeypatch.setattr(hubspot.time, "sleep", lambda s: None)
    assert hubspot.req("POST", "/x", {})["id"] == "42"


def test_gmail_redirects_in_pilot(monkeypatch):
    monkeypatch.setenv("PILOT_REDIRECT_EMAIL_TO", "owner@lender.example")
    monkeypatch.setattr(gmail, "_access_token", lambda: "tok")
    seen = {}

    def fake(method, url, headers, json, timeout):
        import base64
        seen["raw"] = base64.urlsafe_b64decode(json["message"]["raw"]).decode()
        return Resp({"id": "d1"})
    monkeypatch.setattr(gmail.requests, "request", fake)
    out = gmail.create_draft("borrower@example.com", "Docs", "Hi")
    assert out == {"gmail_draft_id": "d1", "to": "owner@lender.example"}
    assert "To: owner@lender.example" in seen["raw"] and "[PILOT for borrower@example.com]" in seen["raw"]


def test_live_dispatch_routes(monkeypatch):
    monkeypatch.setitem(adapters.SETTINGS, "adapter_mode", "live")
    monkeypatch.setattr(slack, "post", lambda ch, text: {"channel": ch, "ts": "1"})
    monkeypatch.setattr(gmail, "create_draft", lambda to, subj, body, send=False: {"gmail_draft_id": "g", "send": send})
    base = {"id": 7, "deal_id": "D-1102", "kind": "x", "risk": "borrower_message", "recipient": "#deals",
            "subject": "S", "final_body": "B", "decided_at": "2026-12-10"}
    assert adapters.dispatch({**base, "channel": "slack"})["slack"]["channel"] == "#deals"
    r = adapters.dispatch({**base, "channel": "email", "recipient": "t@example.com"})
    assert r["gmail"] == {"gmail_draft_id": "g", "send": False}  # approved email = Gmail draft, never auto-sent
