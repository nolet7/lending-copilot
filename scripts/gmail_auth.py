#!/usr/bin/env python3
"""One-time Gmail sign-in for the loan officer (scope: gmail.compose = create drafts; no reading mail).

1. In Google Cloud console: APIs & Services -> Credentials -> Create credentials -> OAuth client ID -> Desktop app.
   Download the JSON as secrets/client_secret.json.
2. Run on a computer with a browser:  python scripts/gmail_auth.py
3. Sign in AS THE LOAN OFFICER and allow. Writes secrets/gmail_token.json (git-ignored).
"""
import json
import sys
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

ROOT = Path(__file__).resolve().parent.parent
SCOPES = ["https://www.googleapis.com/auth/gmail.compose"]
client = ROOT / "secrets" / "client_secret.json"
out = ROOT / "secrets" / "gmail_token.json"

if not client.exists():
    sys.exit(f"Put the Desktop OAuth client JSON at {client}")
flow = InstalledAppFlow.from_client_secrets_file(str(client), SCOPES)
creds = flow.run_local_server(port=0, prompt="consent", access_type="offline")
out.write_text(creds.to_json())
out.chmod(0o600)
print(f"Saved {out}. It includes a refresh token: treat it like a password.")
print("Account:", json.loads(creds.to_json()).get("account") or "(see Gmail profile in check_services)")
