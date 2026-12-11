---
name: borrower-checklist
description: Build the borrower-facing loan checklist (steps and documents) for the borrower dashboard or portal. Use when a term sheet is signed, when docs change, or when asked "update <borrower>'s checklist".
---
# Borrower checklist

## Steps
1. `build_borrower_checklist(deal_id)` returns the steps, documents and an HTML page path. It contains no internal notes, pricing or lender names.
2. Check it reads well for a borrower. Plain words, nothing internal.
3. To publish or share it (HubSpot portal, email link or a hosted page): `create_draft(kind="borrower_checklist", channel="portal" or "email", body=<summary + link>)`.
4. Tell the owner how many documents are received and outstanding.

## Rules (always)
- Everything you produce is a draft. Queue it with `create_draft`; never send, post or write to HubSpot directly.
- You cannot approve. Approval needs the owner's 6-digit code, which only they receive. Never ask for codes in advance or reuse one.
- Never set or hint at pricing (rate, points, fees), credit decisions or money terms. Say "pricing comes in your term sheet".
- No texts or calls to borrowers. Email drafts only.
- Call `get_lessons(kind)` before drafting and write the way the owner edits.
