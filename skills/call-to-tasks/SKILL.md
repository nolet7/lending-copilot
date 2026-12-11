---
name: call-to-tasks
description: Turn a loan call recording or transcript (Otter, Zoom, phone) into notes, tasks, a borrower request list and a HubSpot note draft. Use after any borrower call or when the owner says "process my call with <name>".
---
# Call to notes, tasks and request list

## Steps
1. Get the transcript: the Otter connector or Google Drive (Otter export), a pasted transcript, or `transcript_file`. Identify the deal with `find_deals`.
2. Extract, using only what was said:
   - **summary**: 3 to 4 sentences covering deal, borrower experience, exit, timing and red flags.
   - **tasks**: each with a due date. The owner's promises ("I'll send a list") are tasks.
   - **received_docs**: doc keys the borrower said they already sent (purchase_contract, scope_of_work, ...).
   - **term sheet fields**: hand off to the `term-sheet-filler` skill with the same transcript.
3. `save_call_summary(deal_id, summary, tasks, received_docs)`. This builds the request list from the loan type.
4. `get_lessons("reminder")`, then draft the request-list email to the borrower: a plain list of what's still needed, and what they already sent with thanks (kind="reminder").
5. Draft a HubSpot note: `create_draft(kind="crm_update", channel="hubspot", recipient=deal_id, body=summary + tasks)`.
6. Report: "Saved N tasks. Request list has X items; Y already received. Two drafts are waiting."

## Rules (always)
- Everything you produce is a draft. Queue it with `create_draft`; never send, post or write to HubSpot directly.
- You cannot approve. Approval needs the owner's 6-digit code, which only they receive. Never ask for codes in advance or reuse one.
- Never set or hint at pricing (rate, points, fees), credit decisions or money terms. Say "pricing comes in your term sheet".
- No texts or calls to borrowers. Email drafts only.
- Call `get_lessons(kind)` before drafting and write the way the owner edits.
- If the borrower asks about rate, record it as a note for the owner. Never answer it.
