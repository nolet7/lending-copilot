"""Owner-only approval inbox. This is the loan officer's side of the approval lock.

Shows every pending draft with its guardrail warnings. The owner can edit, approve or reject
in one tap, or read the 6-digit code to approve by voice in Claude.
Protected by OWNER_TOKEN. Claude has no access to this app or its token.

    OWNER_TOKEN=choose-a-long-secret python -m approval_inbox.app
    open http://localhost:5055/?token=choose-a-long-secret
"""
import html
import json
import os

from flask import Flask, abort, redirect, request

from copilot import approvals
from copilot.config import OUT
from copilot.guardrails import GuardrailViolation
from copilot.store import Store

app = Flask(__name__)
TOKEN = os.environ.get("OWNER_TOKEN", "")
RISK_COLOR = {"borrower_message": "#c5221f", "lender_message": "#b06000", "pricing": "#c5221f", "system_of_record": "#1a73e8",
              "agent_behavior": "#7b1fa2", "internal_alert": "#5f6368"}


def _auth():
    if not TOKEN or request.values.get("token") != TOKEN:
        abort(401)


def _codes(s=None):
    s = s or Store()
    return {r["draft_id"]: r["code"] for r in s.q("SELECT draft_id, code FROM owner_messages ORDER BY id")}


@app.get("/")
def inbox():
    _auth()
    s = Store()
    codes = _codes(s)
    root = request.script_root
    cards = []
    for d in approvals.list_drafts(s, "pending"):
        full = approvals.get_draft(s, d["id"])
        warn = "".join(f"<li>{html.escape(w['message'])}</li>" for w in d["warnings"])
        cards.append(f"""<form class="card" method="post" action="{root}/decide">
<input type="hidden" name="token" value="{html.escape(TOKEN)}"><input type="hidden" name="id" value="{d['id']}">
<div class="top"><b>#{d['id']} {html.escape(d['kind'])}</b><span class="risk" style="background:{RISK_COLOR.get(d['risk'], '#555')}">{d['risk']}</span></div>
<div class="meta">{html.escape(d['deal_id'] or '')} · {d['channel']} → {html.escape(d['recipient'] or '')} · voice code <b>{codes.get(d['id'], '?')}</b></div>
{f"<ul class='warn'>{warn}</ul>" if warn else ""}
<input name="subject" value="{html.escape(full['subject'] or '')}" placeholder="subject">
<textarea name="body" rows="9">{html.escape(full['body'])}</textarea>
<input name="note" placeholder="Note for Claude (why you edited or rejected; it learns from this)">
<div class="btns"><button name="decision" value="approve">Approve</button><button name="decision" value="reject" class="no">Reject</button></div></form>""")
    body = "".join(cards) or "<p class='empty'>Nothing waiting. Inbox zero.</p>"
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"><title>Approvals</title><style>
body{{font-family:system-ui,sans-serif;background:#f5f6f8;margin:0}} main{{max-width:760px;margin:auto;padding:16px}}
.card{{background:#fff;border-radius:12px;padding:16px;margin:12px 0;box-shadow:0 1px 3px #0002;display:grid;gap:8px}}
.top{{display:flex;justify-content:space-between}} .risk{{color:#fff;font-size:12px;padding:2px 8px;border-radius:10px}} .meta{{color:#5f6368;font-size:13px}}
.warn{{background:#fff4e5;border-radius:8px;padding:8px 8px 8px 28px;margin:0;font-size:13px;color:#8a4b00}}
textarea,input{{font:inherit;padding:8px;border:1px solid #dadce0;border-radius:8px;width:100%;box-sizing:border-box}}
.btns{{display:flex;gap:8px}} button{{flex:1;padding:10px;border:0;border-radius:8px;background:#1e8e3e;color:#fff;font-weight:600}} button.no{{background:#c5221f}}
.empty{{text-align:center;color:#5f6368;margin-top:40px}}</style></head><body><main><h2>Approvals</h2><p><a href="{root}/files?token={html.escape(TOKEN)}">Files: term sheets, packages, scoreboards</a></p>{body}</main></body></html>"""


@app.post("/decide")
def decide():
    _auth()
    s = Store()
    draft_id = int(request.form["id"])
    code = _codes().get(draft_id)
    original = approvals.get_draft(s, draft_id)
    edited = request.form["body"].replace("\r\n", "\n")
    try:
        if request.form["decision"] == "approve":
            approvals.approve(s, draft_id, code, edited if edited != original["body"] else None, request.form.get("note") or None)
            approvals.execute(s, draft_id)
        else:
            approvals.reject(s, draft_id, code, request.form.get("note") or "rejected in inbox")
    except GuardrailViolation as e:
        return f"<p>Blocked: {html.escape(str(e))}</p><a href='{request.script_root}/?token={html.escape(TOKEN)}'>back</a>", 400
    return redirect(f"{request.script_root}/?token={TOKEN}")


@app.get("/files")
def files():
    _auth()
    root = request.script_root
    rows = []
    for p in sorted(OUT.rglob("*"), key=lambda p: p.stat().st_mtime, reverse=True)[:200]:
        if p.is_file() and p.suffix in {".xlsx", ".zip", ".html", ".md", ".txt", ".json"}:
            rel = p.relative_to(OUT).as_posix()
            rows.append(f"<li><a href='{root}/file/{html.escape(rel)}?token={html.escape(TOKEN)}'>{html.escape(rel)}</a></li>")
    return f"<!DOCTYPE html><meta name='viewport' content='width=device-width,initial-scale=1'><title>Files</title>" \
           f"<body style='font-family:system-ui;padding:16px'><h2>Files</h2><ul>{''.join(rows) or '<li>None yet</li>'}</ul></body>"


@app.get("/file/<path:rel>")
def file(rel):
    _auth()
    from flask import send_from_directory
    return send_from_directory(OUT, rel, as_attachment=not rel.endswith(".html"))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5055)))
