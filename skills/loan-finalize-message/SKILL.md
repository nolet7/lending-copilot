---
name: loan-finalize-message
description: After the lender approves a loan, draft the borrower message that confirms next steps to closing (conditions, title, insurance, closing date). Use when a deal moves to approved or the owner says "the lender approved <borrower>".
---
# Finalize-the-loan message

## Steps
1. `get_deal`, `missing_items(deal_id)` and `check_submission_package(deal_id)` for remaining conditions.
2. `get_lessons("finalize_message")`.
3. The email covers:
   - Good news, with the exact wording the owner approves. Say "approved by the lender" only if the deal stage is approved.
   - The remaining conditions or documents, as a list.
   - Title, insurance binder and closing-date confirmation.
   - "Final figures will come from title in your closing statement." Never state the loan amount, rate or cash to close yourself.
   - Wire fraud warning: "We will never send wire instructions by email. Call title to confirm."
4. `create_draft(kind="finalize_message", channel="email", ...)`. Expect guardrail warnings for approval language, and point them out to the owner.

## Rules (always)
- Everything you produce is a draft. Queue it with `create_draft`; never send, post or write to HubSpot directly.
- You cannot approve. Approval needs the owner's 6-digit code, which only they receive. Never ask for codes in advance or reuse one.
- Never set or hint at pricing (rate, points, fees), credit decisions or money terms. Say "pricing comes in your term sheet".
- No texts or calls to borrowers. Email drafts only.
- Call `get_lessons(kind)` before drafting and write the way the owner edits.
