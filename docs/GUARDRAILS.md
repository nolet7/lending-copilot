# Guardrails: written approach

**Principle: Claude drafts, the loan officer decides.** Nothing reaches a borrower, a lender or a system of record (HubSpot, Slack, Gmail, the term sheet you send) without your explicit approval. The rules below are enforced in code, not just written into prompts, so the agent can't talk itself past them.

## 1. Two-key approval
| Lock | How it works | Where |
|---|---|---|
| **Key 1: owner code** | Every draft gets a random 6-digit code. It goes **only to you** (a private Slack DM or the approval inbox). Claude's tools can't read it. You approve by tapping in the inbox or by saying "approve 14, code 482913" in voice mode. | `copilot/approvals.py` |
| **Key 2: Claude's connector permissions** | In your Claude settings, every write tool on the Gmail, Slack and HubSpot connectors is set to *Needs approval* (or turned off). Even outside this system, Claude has to ask before sending. | Claude → Settings → Connectors |

Further protections:
- **Tamper-proof:** the approved text is hashed. If anything changes after approval, the send is blocked.
- **Expiry:** codes expire in 48 hours and approvals in 72 hours. Old drafts can't go out late.
- **Lockout:** 3 wrong codes lock the draft.
- **Full audit log:** every draft, approval, rejection, edit and send is timestamped in the `audit` table.

## 2. Things Claude never does, at any approval level
| Area | Rule | Enforcement |
|---|---|---|
| **Pricing** | Never sets or suggests rate, points or fees | Term sheet pricing cells are `agent_may_fill: false` and stay blank. Messages with %/points get a warning |
| **Credit** | Never records or judges credit as a decision | The FICO field is owner-only. Messages that mention credit get a warning |
| **Money** | Never sets the Day-1 advance, fees or cash to close. Never sends wire instructions | Owner-only cells. Wire and deposit language gets a warning. Every finalize message carries a wire-fraud notice |
| **Borrower contact** | No texting and no calling | The `sms`, `call` and `whatsapp` channels are hard-blocked until you write consent rules and flip `sms_and_calls_enabled` |
| **Sensitive data** | No SSNs or full account numbers in any draft | Blocked outright, even in your own edits |
| **Eligibility** | Never says a deal qualifies or doesn't | Lender guideline checks are shown to you only as "flags" |
| **Self-modification** | Never changes its own rules | Playbook changes are `playbook_update` drafts that you approve |

## 3. Never guess
The term sheet filler only writes a value when Claude provides an exact quote, the quote is found in the transcript, and any number in it matches. Vague answers ("around ninety"), missing answers and made-up quotes all leave the cell blank, highlighted, and listed as open questions.

## 4. Unattended operation
Scheduled and background runs (the daily brief, the lead sweep, reminders) only read and draft. With nobody there to approve, they post a summary and stop. Pending drafts wait in the inbox, and your morning brief tells you how many there are.

## 5. Data handling
- Everything runs inside your accounts (Claude team plan, HubSpot, Google, Slack). I never hold your passwords; you sign in and hand off the session.
- Borrower data stays in your systems. The copilot's working database lives on your machine or in your cloud project.
- Prompts, skills, code and documentation are yours and transfer to you in full.
- NDA: borrower information is used only to do the work, is never copied to personal systems, and is deleted from any test environment at handoff.

## 6. Changing the rules
All limits live in `config/settings.json`, `config/termsheet_fields.json` and `copilot/guardrails.py`. Loosening any of them (for example allowing texts after written consent) is a deliberate change you make and sign off on, never something the agent does.
