#!/usr/bin/env python3
"""Pilot preflight: checks every service with the credentials in pilot.env.

    python scripts/check_services.py                 # Slack, HubSpot, Gmail
    python scripts/check_services.py --url https://lending-copilot-xxxx.run.app   # + deployed service
    python scripts/check_services.py --send-test     # also DM the owner and create a test Gmail draft
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts.envfile import load_env  # noqa: E402

load_env()
import requests  # noqa: E402

from copilot.live import gmail, hubspot, slack  # noqa: E402

results = []


def check(name, fn):
    try:
        detail = fn()
        results.append((True, name, detail))
    except Exception as e:  # report every failure, keep going
        results.append((False, name, str(e)[:300]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url")
    ap.add_argument("--send-test", action="store_true")
    a = ap.parse_args()

    required = ["SLACK_BOT_TOKEN", "SLACK_OWNER_USER_ID", "SLACK_CHANNELS", "HUBSPOT_TOKEN", "PILOT_REDIRECT_EMAIL_TO"]
    check("pilot.env values", lambda: (_ for _ in ()).throw(RuntimeError("missing: " + ", ".join(k for k in required if not os.environ.get(k))))
          if any(not os.environ.get(k) for k in required) else "all set")

    check("Slack bot token", lambda: (lambda r: f"bot {r['user']} in {r['team']}")(slack.auth_test()))
    import json
    for name, cid in json.loads(os.environ.get("SLACK_CHANNELS") or "{}").items():
        check(f"Slack channel {name}", lambda cid=cid: slack.call("conversations.info", {"channel": cid})["channel"]["name"])

    def hs():
        info = hubspot.account_info()
        pid, stages = hubspot.ensure_pipeline()
        n = len(hubspot.list_deals(pid))
        return f"portal {info.get('portalId')} ({info.get('accountType')}), pipeline ok, {n} deals"
    check("HubSpot", hs)
    check("Gmail", lambda: f"{gmail.profile()['emailAddress']} (drafts redirect to {os.environ.get('PILOT_REDIRECT_EMAIL_TO')})")

    if a.send_test:
        check("Slack DM to owner", lambda: slack.post(os.environ["SLACK_OWNER_USER_ID"], "Lending Copilot pilot: test DM ✅")["ts"])
        check("Gmail test draft", lambda: gmail.create_draft("test-borrower@example.com", "Pilot test draft", "If you see this in Drafts, Gmail works.")["gmail_draft_id"])

    if a.url:
        url = a.url.rstrip("/")
        check("Cloud Run /healthz", lambda: requests.get(url + "/healthz", timeout=20).json())
        if os.environ.get("OWNER_TOKEN"):
            check("Approval inbox", lambda: requests.get(f"{url}/inbox/?token={os.environ['OWNER_TOKEN']}", timeout=20).status_code == 200 or 1 / 0)
        if os.environ.get("MCP_PATH_SECRET"):
            def mcp():
                r = requests.post(f"{url}/{os.environ['MCP_PATH_SECRET']}/mcp", timeout=20,
                                  headers={"Accept": "application/json, text/event-stream", "Content-Type": "application/json"},
                                  json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                                      "protocolVersion": "2025-06-18", "capabilities": {},
                                      "clientInfo": {"name": "preflight", "version": "1"}}})
                r.raise_for_status()
                return "initialize ok"
            check("MCP endpoint", mcp)

    print()
    for ok, name, detail in results:
        print(f"  {'✅' if ok else '❌'} {name}: {detail}")
    bad = sum(not ok for ok, *_ in results)
    print(f"\n{len(results) - bad}/{len(results)} checks passed")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
