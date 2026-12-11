"""Gmail API: create drafts in the loan officer's mailbox (scope gmail.compose).

Credentials: the authorized-user JSON from scripts/gmail_auth.py, provided as
GMAIL_TOKEN_JSON (the JSON text, e.g. from Secret Manager) or GMAIL_TOKEN_FILE (a path).
"""
import base64
import json
import os
from email.message import EmailMessage

import requests

SCOPES = ["https://www.googleapis.com/auth/gmail.compose"]
API = "https://gmail.googleapis.com/gmail/v1/users/me"
_creds = None


def _access_token() -> str:
    global _creds
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    if _creds is None:
        raw = os.environ.get("GMAIL_TOKEN_JSON")
        if not raw and os.environ.get("GMAIL_TOKEN_FILE"):
            raw = open(os.environ["GMAIL_TOKEN_FILE"]).read()
        if not raw:
            raise RuntimeError("GMAIL_TOKEN_JSON / GMAIL_TOKEN_FILE is not set. Run scripts/gmail_auth.py")
        _creds = Credentials.from_authorized_user_info(json.loads(raw), SCOPES)
    if not _creds.valid:
        _creds.refresh(Request())
    return _creds.token


def _call(method, path, body=None):
    r = requests.request(method, API + path, headers={"Authorization": f"Bearer {_access_token()}"}, json=body, timeout=30)
    if r.status_code >= 400:
        raise RuntimeError(f"Gmail {path} -> {r.status_code}: {r.text[:300]}")
    return r.json()


def create_draft(to: str, subject: str, body: str, send: bool = False) -> dict:
    redirect = os.environ.get("PILOT_REDIRECT_EMAIL_TO")
    if redirect:  # pilot safety: demo borrower emails go to the owner, never to real addresses
        subject = f"[PILOT for {to}] {subject}"
        to = redirect
    msg = EmailMessage()
    msg["To"], msg["Subject"] = to, subject or "(no subject)"
    msg.set_content(body)
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    draft = _call("POST", "/drafts", {"message": {"raw": raw}})
    out = {"gmail_draft_id": draft["id"], "to": to}
    if send:
        sent = _call("POST", "/drafts/send", {"id": draft["id"]})
        out["sent_message_id"] = sent["id"]
    return out


def profile() -> dict:
    return _call("GET", "/profile")
