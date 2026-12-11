"""Slack Web API (bot token). Scopes: chat:write, chat:write.public, im:write, users:read."""
import json
import os

import requests

API = "https://slack.com/api/"


def _token():
    t = os.environ.get("SLACK_BOT_TOKEN")
    if not t:
        raise RuntimeError("SLACK_BOT_TOKEN is not set")
    return t


def call(method: str, payload: dict) -> dict:
    r = requests.post(API + method, headers={"Authorization": f"Bearer {_token()}"}, json=payload, timeout=20)
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(f"Slack {method} failed: {data.get('error')}")
    return data


def resolve_channel(name_or_id: str) -> str:
    """'#deals' -> channel ID using SLACK_CHANNELS='{"#deals":"C0123..."}'; IDs pass through."""
    mapping = json.loads(os.environ.get("SLACK_CHANNELS", "{}"))
    if name_or_id in mapping:
        return mapping[name_or_id]
    if name_or_id.startswith("#"):
        if os.environ.get("SLACK_DEFAULT_CHANNEL"):
            return os.environ["SLACK_DEFAULT_CHANNEL"]
        raise RuntimeError(f"No Slack channel ID configured for {name_or_id}. Add it to SLACK_CHANNELS.")
    return name_or_id


def post(channel: str, text: str) -> dict:
    data = call("chat.postMessage", {"channel": resolve_channel(channel), "text": text, "unfurl_links": False})
    return {"channel": data["channel"], "ts": data["ts"]}


def auth_test() -> dict:
    return call("auth.test", {})
