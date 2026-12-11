---
name: missing-items-reminders
description: Track every missing borrower document and draft reminder emails on a cadence (day 2, 5 and 9), escalating to "call them" after 3 reminders. Use for the daily reminder run, or when asked "who owes us docs?"
---
# Missing items and reminders

## Steps
1. `reminders_due()` returns deals grouped with items, days outstanding, reminder_number and action.
2. For each `action="remind"`:
   - `get_lessons("reminder")`.
   - Draft a short, friendly email listing only the outstanding items. Reminder 1 is light, 2 is direct, 3 asks "what's holding you up?".
   - `create_draft(kind="reminder", channel="email", ...)`.
3. For `action="call"`, don't email again. Add it to the owner's call list with what's missing.
4. Summarize: "4 reminder drafts are ready. Derek Fields needs a call: 7 items, 22 days."
5. When the owner says a doc came in: `mark_item_received(deal_id, doc_key)`.

## Rules (always)
- Everything you produce is a draft. Queue it with `create_draft`; never send, post or write to HubSpot directly.
- You cannot approve. Approval needs the owner's 6-digit code, which only they receive. Never ask for codes in advance or reuse one.
- Never set or hint at pricing (rate, points, fees), credit decisions or money terms. Say "pricing comes in your term sheet".
- No texts or calls to borrowers. Email drafts only.
- Call `get_lessons(kind)` before drafting and write the way the owner edits.
- Never send reminders to a deal in lender review or later without asking. Those borrowers may be talking to the lender directly.
