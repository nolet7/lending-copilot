# Pilot: run Lending Copilot live with demo data

This branch (`pilot`) runs the copilot against **real services** (Slack, HubSpot, Gmail, Google Cloud, Claude) using the **demo pipeline**: 61 demo deals with `example.com` borrowers, the 3 call transcripts, and the borrower documents. You get the full live experience with no real borrower at risk:

- Borrower emails are created as **Gmail drafts addressed to you** (`PILOT_REDIRECT_EMAIL_TO`). Nothing goes to a borrower, and nothing is auto-sent.
- HubSpot demo data goes into a **test or sandbox account**. The seed script refuses a standard production portal unless you override it.
- Every action still needs your approval code.

**Time:** about 2 hours the first time. **You need:** Google Cloud (billing on), a Slack workspace where you can install apps, a HubSpot test account, a Google account with Gmail, and a Claude plan with custom connectors and skills (Pro, Max, Team or Enterprise). Each step has a ✅ check so you know it worked before moving on.

```
Claude (phone/desktop, voice) ──► custom connector ──► Cloud Run: lending-copilot ──► Slack · HubSpot · Gmail
                                                       │  /<secret>/mcp  (Claude's tools)
          You (phone) ──► approval inbox ─────────────►│  /inbox/?token= (approve/edit/reject, files)
                                                       └─ SQLite ⇄ Litestream ⇄ Cloud Storage (survives restarts)
```

---

## 0. Get the code (5 min)
```bash
git clone -b pilot https://github.com/nolet7/lending-copilot.git
cd lending-copilot
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp pilot.env.example pilot.env          # you'll fill this in as you go (it is git-ignored)
python -m pytest -q                     # ✅ 23 passed
```

## 1. Google Cloud project (10 min)
1. Create or choose a project at console.cloud.google.com and **turn billing on**.
2. Install the gcloud CLI (or use Cloud Shell), then:
   ```bash
   gcloud auth login
   gcloud config set project YOUR_PROJECT_ID
   ```
3. Set `PROJECT_ID` and `REGION` (e.g. `us-east1`) in `pilot.env`.

✅ `gcloud projects describe YOUR_PROJECT_ID` prints the project.

## 2. Slack app (15 min)
1. Go to **api.slack.com/apps → Create New App → From a manifest**, pick the workspace, and paste `slack/app_manifest.yaml`.
2. **Install to Workspace**, then copy the **Bot User OAuth Token** (`xoxb-…`) into `SLACK_BOT_TOKEN`.
3. Create the channels `#deals`, `#pipeline` and `#jordan-brief` (rename freely). In each one, type `/invite @Lending Copilot`.
4. Get the channel IDs: open each channel → click its name → the ID (`C…`) is at the bottom. Put them in `SLACK_CHANNELS`:
   `SLACK_CHANNELS={"#deals":"C…","#pipeline":"C…","#jordan-brief":"C…"}`
5. Your member ID: click your profile → ⋮ → **Copy member ID** → `SLACK_OWNER_USER_ID`. Approval codes arrive as DMs from the bot.

✅ This is checked in step 5.

## 3. HubSpot test account and seed data (20 min)
1. Use a **developer test account** or **sandbox**, not your live portal. (Developer account → Test accounts → Create. Sandboxes are available on some Enterprise plans.)
2. In that account, create a **private app**: Settings → Integrations → Private Apps (newer accounts list these under **Development → Legacy apps**). Give it these scopes:
   `crm.objects.deals.read`, `crm.objects.deals.write`, `crm.objects.contacts.read`, `crm.objects.contacts.write`, `crm.schemas.deals.read`, `crm.schemas.deals.write`
   If HubSpot later reports a missing scope (for example when creating notes), add the scope it names.
3. Copy the access token (`pat-…`) into `HUBSPOT_TOKEN`.
4. Seed the demo pipeline:
   ```bash
   python scripts/seed_hubspot.py --dry-run     # shows what will be created
   python scripts/seed_hubspot.py               # 26 deal properties, pipeline, ~61 deals + contacts
   ```

✅ In HubSpot, **Deals → pipeline "Private Lending (Copilot)"** shows deals across all 10 stages.
To remove them later: `python scripts/seed_hubspot.py --delete`.

## 4. Gmail drafts (15 min)
1. In the **same Google Cloud project**: **APIs & Services → Library → Gmail API → Enable**.
2. **OAuth consent screen**: External (or Internal on Workspace). Add yourself as a **test user**.
3. **Credentials → Create credentials → OAuth client ID → Desktop app**. Download the JSON to `secrets/client_secret.json`.
4. On a computer with a browser:
   ```bash
   python scripts/gmail_auth.py      # sign in as the loan officer → writes secrets/gmail_token.json
   ```
   The only permission requested is `gmail.compose` (create drafts). It can't read your mail.
5. Set `PILOT_REDIRECT_EMAIL_TO` to your own address. Every borrower draft gets addressed to you.

> While the consent screen is in "Testing" mode, Google expires refresh tokens after about 7 days. That's fine for a 14-day pilot: re-run `gmail_auth.py` and `deploy/cloudrun.sh` once mid-pilot, or publish the app to production status.

## 5. Preflight check (2 min)
```bash
python scripts/check_services.py --send-test
```
✅ All checks pass, a test DM arrives from the bot, and a "[PILOT …] Pilot test draft" appears in Gmail Drafts.

## 6. Deploy to Cloud Run (10 min)
```bash
./deploy/cloudrun.sh
```
This enables the APIs, creates a service account, two buckets (database replica + files) and 5 secrets in Secret Manager, then builds and deploys **one always-on instance**. One instance is deliberate: SQLite plus Litestream needs a single writer and background CPU. It costs more than scale-to-zero; check the Cloud Run pricing calculator for 1 vCPU / 1 GiB always-on. At the end it prints:

- **Claude custom connector URL:** `https://…run.app/<secret>/mcp`. Treat it like a password.
- **Approval inbox:** `https://…run.app/inbox/?token=…`. Bookmark it on your phone.

```bash
python scripts/check_services.py --url https://lending-copilot-xxxx.run.app
```
✅ `/healthz` reports `"mode": "live"`, the inbox loads, and MCP initialize works. Logs: `gcloud run services logs read lending-copilot --region $REGION`.

## 7. Connect Claude (20 min)
1. **Custom connector:** in Claude, open **Settings → Connectors → Add custom connector**. Name it "Lending Copilot" and paste the connector URL. (On Team or Enterprise, an owner may need to add it for the organization first.)
2. **Tool permissions:** in that connector's settings, set `approve_draft`, `reject_draft` and `execute_approved_draft` to **Needs approval**. Leave read and draft tools on Allow. For the built-in Gmail, Slack, HubSpot and Drive connectors, if you enable them, set every write tool to **Needs approval**.
3. **Skills:** run `./scripts/package_skills.sh`, then upload each zip in `dist/skills/` under Claude's skills settings.
4. **Project:** create a project called "Lending Pipeline", paste the project instructions from `docs/SETUP_IN_CLAUDE.md` §1, and add `docs/GUARDRAILS.md` as knowledge.
5. **Scheduled tasks:** create one per file in `scheduled_tasks/` (daily brief, lead sweep, reminders, CRM check, weekly scoreboard, monthly learning). Because the server is remote, these can run in the cloud.

Claude's menus change; if a name differs, search the Claude help center for "custom connector", "skills" or "scheduled tasks".

## 8. First live run: the 14-day pilot script
Run these in Claude (voice mode works on the phone):

| Day | Say / type | You should see |
|---|---|---|
| 1 | "Sync from HubSpot, then brief me." | A spoken brief with real HubSpot deal names, the call list and overdue docs |
| 1 | "Answer the new lead from Marcus Bell." | A Slack DM with the code; the draft in the inbox. Say "approve 1, code ……" → a Gmail draft addressed to you |
| 4 | "Process Tasha Morgan's call" (paste `sample_data/transcripts/D-1102_…txt` or put it in Drive) | Notes, tasks, a request list, a term sheet in Inbox → Files, and a Slack review draft |
| 5 | "Build the term sheet for Kevin O'Brien." | 7 open questions; pricing left for you; the made-up 12-month term flagged |
| 6 | "Who owes us docs?" | Reminder drafts; Derek Fields flagged for a call |
| 8 | "Luis Herrera's lender approved. Draft the finalize message." | Warnings for approval and wire language; edit by voice before approving |
| 9 | "Is Luis's package ready?" | NOT READY: stale bank statements, missing binder, a Loan-to-ARV flag; zip in Files |
| 10 | "Check CRM fields." | `crm_update` drafts; after approval, the HubSpot deal gets a note or property update |
| 12 | "How did we do this week?" | Scoreboard draft for #pipeline, plus the HTML in Files |
| 14 | "What have you learned?" | Learning trend and playbook rule proposals as drafts |

Track during the pilot: first-response time, call-to-term-sheet time, fields filled vs flagged, drafts approved without edits, and **zero unapproved sends** (audit table).

## 9. Going from demo data to real data (after the pilot)
1. Point `HUBSPOT_TOKEN` at the production portal's private app. Map your real pipeline in `copilot/live/hubspot.py` (`PIPELINE_LABEL`, `STAGES`, `PROPS`), or rename your stages to match.
2. Remove `PILOT_REDIRECT_EMAIL_TO` so drafts are addressed to real borrowers. They are still drafts, and you still press Send.
3. Replace `sample_data/templates/term_sheet_template.xlsx` and the cell map with your real term sheet. Replace the doc lists and lender guidelines in `config/`.
4. Start a fresh database (new DB bucket) so the demo data and lessons don't mix with real ones.

## Security notes
- Claude only knows the connector URL. The approval inbox token and the approval codes never pass through Claude's tools.
- Rotate a secret: `printf NEW | gcloud secrets versions add lc-owner-token --data-file=-`, then redeploy (or update `OWNER_TOKEN`/`MCP_PATH_SECRET` in `pilot.env` and re-run `deploy/cloudrun.sh`).
- The service is public on the internet but protected by long random secrets. For production, put it behind OAuth or Identity-Aware Proxy.
- Borrower files live in your buckets, in your project.

## Teardown
```bash
gcloud run services delete lending-copilot --region $REGION
gcloud storage rm -r gs://$PROJECT_ID-lending-copilot-db gs://$PROJECT_ID-lending-copilot-files
for s in lc-mcp-path-secret lc-owner-token lc-slack-bot-token lc-hubspot-token lc-gmail-token; do gcloud secrets delete $s --quiet; done
python scripts/seed_hubspot.py --delete
```
Then remove the custom connector in Claude and uninstall the Slack app.

## Troubleshooting
| Symptom | Fix |
|---|---|
| `Slack chat.postMessage failed: not_in_channel` | `/invite @Lending Copilot` in that channel |
| `No Slack channel ID configured for #x` | Add it to `SLACK_CHANNELS` and redeploy |
| HubSpot `403 … scopes` | Add the scope named in the error to the private app |
| Gmail `invalid_grant` | Refresh token expired (Testing mode). Re-run `gmail_auth.py` and `deploy/cloudrun.sh` |
| Claude can't connect | Check the URL ends in `/mcp` and `check_services.py --url` passes |
| Approval code never arrives | Check `SLACK_OWNER_USER_ID`; the inbox always shows codes |
| Data gone after deploy | Check `LITESTREAM_BUCKET` and the service account's access to the DB bucket; look for `litestream` in the logs |

**Not yet tested end to end:** this branch was built and unit-tested without access to real Slack, HubSpot, Gmail or Google Cloud accounts, and the container image wasn't built. The Slack, HubSpot and Gmail calls follow each vendor's published v3 / Web / REST APIs and are covered by mocked tests. Day 1 of the pilot is when `check_services.py` proves them on your accounts.
