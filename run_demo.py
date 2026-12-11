#!/usr/bin/env python3
"""End-to-end demo of the 9-step workflow on sample data. No Claude account or API keys needed.

In production, Claude writes the drafts (using the skills) and the owner approves by code.
Here, template text stands in for Claude, and the 'owner' step reads the owner channel.
THAT SHORTCUT EXISTS ONLY IN THIS DEMO SCRIPT; the MCP server has no way to read codes.

    python run_demo.py            -> outputs in out/, summary in out/DEMO_REPORT.md
"""
import json
import shutil
from datetime import date
from pathlib import Path

from copilot import approvals, learning, package, reports, requests, termsheet
from copilot.config import DATA, OUT, OWNER_CHANNEL, SETTINGS, STATE
from copilot.guardrails import GuardrailViolation
from copilot.store import Store

AS_OF = date(2026, 12, 10)
OWNER = SETTINGS["owner_name"]
log = []


def say(title, *lines):
    print(f"\n\033[1;34m== {title}\033[0m")
    log.append(f"\n## {title}\n")
    for ln in lines:
        print("  " + ln)
        log.append(f"- {ln}")


def owner_code(draft_id):  # DEMO ONLY: plays the owner reading their private channel
    for line in reversed(OWNER_CHANNEL.read_text().splitlines()):
        m = json.loads(line)
        if m["draft_id"] == draft_id:
            return m["code"]


def owner_approves(s, draft, edited=None, note=None):
    approvals.approve(s, draft["draft_id"], owner_code(draft["draft_id"]), edited, note)
    return approvals.execute(s, draft["draft_id"])


def main():
    for p in (STATE, OUT):
        shutil.rmtree(p, ignore_errors=True)
    s = Store()

    # 1. new lead -> first response
    lead = s.get_deal("D-1101")
    body = (f"Hi Marcus, congrats on getting Ormewood Park under contract. Yes, we fund fix and flips across Atlanta. "
            f"Leverage depends on the numbers and your experience, so I'll put exact terms in writing after a quick call.\n\n"
            f"Grab 15 minutes here: {SETTINGS['booking_link']}\n\nIf you can, have the contract and rehab budget handy.\n\n{OWNER.split()[0]}")
    d1 = approvals.create_draft(s, lead["id"], "lead_response", "email", lead["borrower"]["email"], body, "Re: Ormewood Park flip")
    try:
        approvals.create_draft(s, lead["id"], "lead_response", "sms", lead["borrower"]["phone"], "Hi Marcus!")
    except GuardrailViolation as e:
        sms = str(e)
    try:
        approvals.approve(s, d1["draft_id"], "000000")
    except GuardrailViolation as e:
        bad = str(e)
    r = owner_approves(s, d1)
    say("1. New lead → first response + booking link",
        f"Draft #{d1['draft_id']} for Marcus Bell queued with {len(d1['warnings'])} warnings",
        f"SMS attempt blocked: {sms}", f"Wrong approval code blocked: {bad}",
        f"Owner approved → {r['result']['mode']}: {r['result'].get('written')} (Gmail draft, not sent)")

    # 2. call -> notes, tasks, request list ; 4. term sheet
    ts_reports = {}
    for did in ("D-1102", "D-1103", "D-1104"):
        ex = json.loads((DATA / "extractions" / f"{did}.json").read_text())
        transcript = (DATA / "transcripts" / ex["transcript"]).read_text()
        s.x("INSERT INTO notes(deal_id,created_at,text) VALUES(?,?,?)", (did, AS_OF.isoformat(), ex["summary"]))
        for t in ex["tasks"]:
            s.x("INSERT INTO tasks(deal_id,title,due) VALUES(?,?,?)", (did, t["title"], t["due"]))
        items = requests.build_request_list(s, did, ex["received_docs"], AS_OF)
        rep = termsheet.fill(s.get_deal(did), ex["fields"], transcript, DATA / "templates" / "term_sheet_template.xlsx",
                             OUT / "term_sheets" / f"{did}_term_sheet.xlsx")
        ts_reports[did] = rep
        name = s.get_deal(did)["borrower"]["name"]
        say(f"2+4. Call → notes/tasks/request list + term sheet: {name}",
            f"{len(ex['tasks'])} tasks; request list {len(items)} items ({sum(i['status'] == 'received' for i in items)} received)",
            f"Term sheet: {rep['counts']} → {Path(rep['file']).name}",
            *[f"Open question: {q}" for q in rep["open_questions"]],
            f"Left for LO: {', '.join(rep['lo_to_set'])}")

    # 3. missing items -> reminders
    due = requests.reminders_due(s, AS_OF)
    lines = []
    for g in due:
        deal = s.get_deal(g["deal_id"])
        if g["action"] == "call":
            lines.append(f"{g['borrower']}: {len(g['items'])} items after {g['reminder_number'] - 1} reminders → CALL (no more emails)")
            continue
        subj, body = requests.reminder_text(deal, g, OWNER)
        d = approvals.create_draft(s, deal["id"], "reminder", "email", g["email"], body, subj)
        lines.append(f"{g['borrower']}: reminder #{g['reminder_number']} for {len(g['items'])} items → draft #{d['draft_id']}")
    say("3. Missing items → reminder drafts", *lines)

    # 5. Slack alert for review
    rep, deal = ts_reports["D-1103"], s.get_deal("D-1103")
    cost = deal["purchase_price"] + deal["rehab_budget"]
    slack = (f"*{deal['borrower']['name']} · {deal['property']['address']} · ground-up*\n"
             f"Land ${deal['purchase_price']:,} / Build ${deal['rehab_budget']:,} / ARV ${deal['arv']:,} / Ask ${deal['amount']:,}\n"
             f"LTC {deal['amount'] / cost:.0%} · Loan-to-ARV {deal['amount'] / deal['arv']:.0%} · 3 builds in 24 mo\n"
             f"*Open questions:*\n" + "\n".join(f"• {q}" for q in rep["open_questions"]) +
             f"\n*Yours to set:* {', '.join(rep['lo_to_set'])}\n_Borrower asked for 10%: not quoted._\nTerm sheet: {Path(rep['file']).name}")
    d5 = approvals.create_draft(s, "D-1103", "lender_alert", "slack", "#deals", slack, "Term sheet ready for review")
    r = owner_approves(s, d5)
    say("5. Slack review alert", f"Draft #{d5['draft_id']} approved → {r['result']['written']}")

    # 6. lender approved -> finalize message (owner edits it: the copilot learns)
    deal = s.get_deal("D-1085")
    body = (f"Hi Luis,\n\nGreat news: {deal['lender_name']} has approved the loan for {deal['property']['address']}.\n\n"
            f"To get to closing we still need:\n  - Insurance binder (vacant / builder's risk)\n  - Updated bank statements (the ones on file are over 60 days old)\n\n"
            f"Title will send the closing statement with final figures. Important: we will never send wire instructions by email. "
            f"Always call the title company to confirm.\n\nThanks,\n{OWNER}")
    d6 = approvals.create_draft(s, deal["id"], "finalize_message", "email", deal["borrower"]["email"], body, "Your loan is approved: next steps")
    edited = body.replace("Great news: ", "Great news, ").replace("To get to closing", "To lock in a closing date")
    r = owner_approves(s, d6, edited, "Say 'lock in a closing date'")
    say("6. Lender approval → finalize message", f"Guardrail warnings shown to owner: {[w['message'] for w in d6['warnings']]}",
        "Owner edited before approving → stored as a lesson for next time", f"→ {r['result']['written']}")

    # 7. borrower checklist
    cl = package.borrower_checklist(s, "D-1090")
    say("7. Borrower checklist (dashboard page)", f"{cl['html']}",
        f"{sum(d['status'] == 'received' for d in cl['documents'])}/{len(cl['documents'])} documents received")

    # 8. submission package
    pk = package.assemble_package(s, "D-1085", AS_OF)
    say("8. Submission package + gap check", f"{'READY' if pk['ready'] else 'NOT READY'} → {pk['zip']}",
        *[f"Gap: {g}" for g in pk["gaps"]], *[f"Lender flag: {w}" for w in pk["warnings"]])

    # 9. daily voice brief + weekly scoreboard + CRM checks + learning
    br = reports.daily_brief(s, AS_OF)
    (OUT / "daily_brief.txt").write_text(br["voice_script"] + "\n")
    sb = reports.weekly_scoreboard(s, AS_OF)
    (OUT / "weekly_scoreboard_slack.md").write_text(sb["slack_markdown"] + "\n")
    crm = reports.crm_field_check(s)
    trend = learning.improvement_report(s)["trend"]
    say("9. Daily voice brief + weekly scoreboard",
        f"Brief ({br['spoken_seconds_est']}s spoken): {br['voice_script'][:220]}…",
        f"Scoreboard: {sb['html']}",
        f"CRM required-field check: {len(crm)} deals missing properties, e.g. {crm[0]['borrower']} → {crm[0]['missing']}" if crm else "CRM clean",
        "Learning trend (approved with no edits): " + " → ".join(f"{t['month']} {t['approved_unedited_pct']}%" for t in trend))

    pending = approvals.list_drafts(s, "pending")
    say("Approval queue", f"{len(pending)} drafts still waiting for the owner: " +
        ", ".join(f"#{p['id']} {p['kind']} ({p['deal_id']})" for p in pending),
        f"Audit log entries: {s.q('SELECT COUNT(*) n FROM audit')[0]['n']}")
    (OUT / "DEMO_REPORT.md").write_text("# Lending Copilot demo run\n" + "\n".join(log) + "\n")
    print(f"\nDone. See {OUT / 'DEMO_REPORT.md'}")


if __name__ == "__main__":
    main()
