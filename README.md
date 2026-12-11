# Lending Copilot: voice-run pipeline for a private lending loan officer

A Claude-native agent system for a loan officer who originates **fix and flip** and **ground-up construction** loans.
The loan officer talks, Claude does the work, and **every action waits for approval**. It learns from every edit and gets measurably better each month.

```mermaid
flowchart LR
  subgraph Sources
    HS[HubSpot deals] --- GM[Gmail leads] --- OT[Otter calls] --- XL[Excel term sheet]
  end
  Sources --> C[Claude: project + 11 skills + voice mode]
  C <--> MCP[lending-copilot MCP server<br/>23 tools]
  MCP --> Q[(Approval queue<br/>+ audit log)]
  Q -- code to owner only --> OWNER((Loan officer:<br/>Slack DM / inbox / voice))
  OWNER -- approve / edit / reject --> Q
  Q -- approved only --> OUT[Gmail draft · Slack · HubSpot · package]
  Q -- edits & rejections --> L[(Lessons + playbook)]
  L --> C
  SCH[Scheduled tasks<br/>brief · leads · reminders · CRM · scoreboard] --> C
```

## 🚀 Pilot branch: run it live with demo data
This `pilot` branch connects the copilot to **real Slack, HubSpot (test account), Gmail and Google Cloud Run**, and Claude uses it as a custom connector, with your voice approvals, the 61-deal demo pipeline and every guardrail still on.
Borrower emails become Gmail drafts addressed to **you**, and nothing is auto-sent.

**Start here → [docs/PILOT_SETUP.md](docs/PILOT_SETUP.md)** (about 2 hours: Slack app, HubSpot seed, Gmail OAuth, `./deploy/cloudrun.sh`, connect Claude, a 14-day script).

| Added on this branch | Purpose |
|---|---|
| `copilot/live/` | Slack Web API, HubSpot CRM v3 (sync, notes, property updates), Gmail drafts |
| `mcp_server/http_app.py` | One web service: Claude connector at a secret URL, approval inbox, health check |
| `Dockerfile`, `deploy/` | Cloud Run deploy, Secret Manager, Litestream (SQLite backed up to Cloud Storage) |
| `scripts/seed_hubspot.py` | Loads the demo pipeline into a HubSpot test account (and removes it) |
| `scripts/gmail_auth.py`, `scripts/check_services.py` | Gmail sign-in; preflight that tests every credential |
| `slack/app_manifest.yaml`, `pilot.env.example` | One-paste Slack app; all settings in one file |

## The 9 steps, and what does each one

| # | Workflow step | Skill | Tools / code |
|---|---|---|---|
| 1 | New lead → first response + booking link | `lead-first-response` | `add_lead`, `get_lessons`, `create_draft` |
| 2 | Call recording → notes, tasks, borrower request list | `call-to-tasks` | `save_call_summary` → `copilot/requests.py` |
| 3 | Track missing items, draft reminders (day 2/5/9, then "call them") | `missing-items-reminders` | `reminders_due`, `missing_items` |
| 4 | Fill the Excel term sheet, flag what's missing, **never guess** | `term-sheet-filler` | `fill_term_sheet` → `copilot/termsheet.py` |
| 5 | Slack alert with term sheet + open questions | `lender-review-alert` | `create_draft(channel="slack")` |
| 6 | Lender approved → finalize message to borrower | `loan-finalize-message` | `check_submission_package`, `create_draft` |
| 7 | Borrower dashboard checklist | `borrower-checklist` | `build_borrower_checklist` → HTML page |
| 8 | Submission package + gap check | `submission-package` | `assemble_submission_package` → zip + index |
| 9 | Daily voice brief + weekly scoreboard | `daily-voice-brief`, `weekly-scoreboard` | `daily_brief`, `weekly_scoreboard` |
| + | CRM required fields, monthly learning | `monthly-learning-review` | `crm_required_field_check`, `improvement_report` |

## Approval and guardrails (see [docs/GUARDRAILS.md](docs/GUARDRAILS.md))
- Claude **cannot approve**. Each draft has a one-time code that goes only to the owner. The owner approves by tap or by voice ("approve 14, code 482913").
- The approved text is hashed, so it can't change after approval. Approvals expire, and 3 wrong codes lock the draft.
- Pricing, credit and money cells on the term sheet are never filled by Claude. Messages are scanned for rates, points, approval language and wire language.
- SMS and phone calls are hard-disabled. SSNs and account numbers are blocked.
- Unverified term sheet values (quote not in the transcript, vague numbers) are blanked and become open questions.

## How it learns
Each approve, edit or reject is stored with the before and after text. Before drafting, Claude calls `get_lessons(kind)` and gets the owner's recent edits, rejection reasons and the approved playbook. Each month it proposes new playbook rules, **as drafts for approval**. The scoreboard tracks "drafts approved with no edits" per month (sample data: 29% → 54% → 60% → 82%).

## Run the demo (no accounts needed)
```bash
pip install -r requirements.txt
python scripts/make_sample_data.py   # already generated; re-run to reset
python run_demo.py                   # all 9 steps → out/  (summary: out/DEMO_REPORT.md)
python -m pytest -q                  # 23 guardrail, workflow and live-adapter tests
```
Outputs: filled term sheets (`out/term_sheets/*.xlsx`), Gmail/Slack payloads (`out/outbox/`), borrower checklist page, submission package zip, daily brief script, weekly scoreboard HTML.

Try the approval inbox: `OWNER_TOKEN=secret python -m approval_inbox.app`, then open `http://localhost:5055/?token=secret`

## Sample data (`sample_data/`)
- **78 deals** over 90 days in HubSpot-style shape (stages, history, properties, some deliberately missing)
- **3 Otter-style call transcripts**: a complete fix and flip (Atlanta), a ground-up duplex with gaps (Phoenix), a vague first-timer (Cleveland)
- **3 Claude extractions**, one including a made-up quote to show it gets caught
- **Excel term sheet template** (swap in the real one and edit `config/termsheet_fields.json`)
- **Borrower docs** for an approved deal (one stale and one missing), **lender guidelines**, **request lists**, **161 past drafts** for the learning trend

## Put it in the client's Claude account
See [docs/SETUP_IN_CLAUDE.md](docs/SETUP_IN_CLAUDE.md) for the project, skills, connectors (HubSpot, Gmail, Slack, Drive, Otter), the MCP server (local or Cloud Run), scheduled tasks and voice. The pilot plan and hours are in [docs/PILOT_PLAN.md](docs/PILOT_PLAN.md).

## Layout
```
copilot/          core logic: approvals, guardrails, term sheet, requests, package, reports, learning
mcp_server/       MCP server exposing 23 tools to Claude
skills/           11 Claude skills (SKILL.md each)
scheduled_tasks/  prompts for the 6 scheduled tasks
approval_inbox/   owner-only approve/edit/reject web page
config/           settings, term sheet cell map, doc lists, CRM rules, lender guidelines, playbooks
sample_data/      deals, transcripts, extractions, template, docs
tests/            17 tests
docs/             guardrails, pilot plan, setup guide
```
