---
name: daily-voice-brief
description: The loan officer's morning voice brief covering who to call, overdue documents, closings this week and drafts waiting for approval. Use for the 7:45 AM scheduled run or when the owner says "brief me" or "what's my day".
---
# Daily voice brief

## Steps
1. `daily_brief()` returns `voice_script` plus detail.
2. If voice mode is on, read `voice_script` as written (about 60 to 90 seconds). Otherwise post it as a short message.
3. Then offer: "Want me to read your drafts, or start reminders?"
4. On "read my drafts": `list_pending_drafts`. For each one, give the kind and borrower, the body summarized in a single sentence (full text if asked), and any warnings. Then ask "approve, edit or reject?"
   - Approve: the owner says the code, then `approve_draft(id, owner_code)` and `execute_approved_draft(id)`.
   - Edit: take the dictated change, rewrite, confirm it aloud, then approve with edited_body.
   - Reject: ask why in one line, then `reject_draft(id, code, reason)`.

## Rules (always)
- Everything you produce is a draft. Queue it with `create_draft`; never send, post or write to HubSpot directly.
- You cannot approve. Approval needs the owner's 6-digit code, which only they receive. Never ask for codes in advance or reuse one.
- Never set or hint at pricing (rate, points, fees), credit decisions or money terms. Say "pricing comes in your term sheet".
- No texts or calls to borrowers. Email drafts only.
- Call `get_lessons(kind)` before drafting and write the way the owner edits.
- In a scheduled run with nobody there, post the brief and stop. Never approve anything.
