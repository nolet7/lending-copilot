# Setting this up inside the client's Claude account

Everything runs in the client's own Claude team plan. The client signs in; the builder never holds passwords.
Claude's settings screens change over time, so check menu names against the current Claude help center when you set this up.

## 1. Project
Create a Claude **project** called "Lending Pipeline". Add as project knowledge:
- `docs/GUARDRAILS.md`
- the client's real doc requirements, lender list and term sheet field map
- `config/playbook/*.md` (re-upload monthly after approved updates)

Project instructions (paste):
> You are Jordan's lending pipeline copilot. Use the lending-copilot tools and skills. Every outbound action is a draft for approval. Never set pricing, credit or money terms. No texts or calls. In voice, keep it short: read, warn, then ask "approve, edit or reject?"

## 2. Skills
Zip each folder in `skills/` (with SKILL.md at the top of the zip) and add it under the skills settings. Claude loads the right one from its description: "brief me", "process my call with Tasha", "who owes us docs?" and so on.

## 3. Connectors
| Connector | Used for | Write tools |
|---|---|---|
| HubSpot | Deals, stages, properties, notes | **Needs approval** |
| Gmail | Lead intake, borrower email drafts | **Needs approval** (send off; create-draft only) |
| Slack | Review alerts, scoreboard, owner DM | **Needs approval** |
| Google Drive | Term sheets, Otter exports, packages | **Needs approval** |
| Otter (if available in your workspace) | Call transcripts | read-only |

Without an Otter connector: use Otter's export to Google Drive (or Zapier/Make: Otter → Drive), and the call-to-tasks skill reads it from there.

## 4. The lending-copilot MCP server
**Option A: local (fastest for the pilot).** On the loan officer's computer, using the Claude desktop app:
```bash
pip install -r requirements.txt
```
Merge `claude_desktop_config.example.json` into the Claude desktop config, fix the paths and restart Claude.

**Option B: remote (works from the phone and for scheduled tasks that run in the cloud).**
Deploy the Dockerfile to Google Cloud Run (or any HTTPS host) with a persistent volume or Cloud SQL for `state/`.
Put it behind authentication (OAuth for the custom connector, or an identity-aware proxy) and add the URL as a **custom connector**.
Keep the approval inbox on a separate URL that only the owner can reach.

## 5. Approval channel
- Set `OWNER_SLACK_DM_WEBHOOK` so each draft's code arrives as a private Slack DM to the owner.
- Optional: run `approval_inbox/app.py` with a long `OWNER_TOKEN` for one-tap approve, edit and reject on the phone.

## 6. Scheduled tasks
Create one scheduled task per file in `scheduled_tasks/`. Tasks that need the local MCP server must run where the computer is reachable; with the remote server they can run in the cloud.

## 7. Voice
The owner uses Claude's voice mode on mobile or desktop: "Brief me." → "Read my drafts." → "Approve 14, code 482913." / "Change the second line to …" / "Reject: too long."

## 8. Keeping work moving while away
Scheduled tasks and background sessions keep drafting while the owner is out. Newer Claude agent apps (such as Claude Duet, aimed at longer work that keeps going after you put the phone down and tracks what needs your attention) can sit on top of the same tools. The approval lock doesn't change: work queues up, and nothing goes out until the owner approves.

## 9. Handoff checklist
- [ ] Every connector write tool is on *Needs approval*
- [ ] `sms_and_calls_enabled` is false
- [ ] Term sheet map tested on 3 real calls
- [ ] All scheduled tasks created and run once
- [ ] Owner has approved, edited and rejected at least one draft by voice
- [ ] Repo, prompts and documentation transferred to the client's Drive or GitHub
