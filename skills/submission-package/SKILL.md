---
name: submission-package
description: Assemble the lender submission package (ordered docs, term sheet, index) and check it for missing or stale documents and lender guideline flags. Use when a file is ready for the lender or when asked "is <borrower>'s package ready?"
---
# Submission package

## Steps
1. `check_submission_package(deal_id)` returns gaps (missing or stale docs, open term sheet questions) and lender guideline warnings.
2. If there are gaps, report them first and offer reminder drafts for the borrower-owned items.
3. `assemble_submission_package(deal_id)` builds a zip with 00_INDEX.md marked READY or NOT READY.
4. Only when the owner says send: `create_draft(kind="lender_submission", channel="email", recipient=<lender contact>, body=<cover note + index>)`. Attach the zip with the Gmail or Drive connector after approval.

## Rules (always)
- Everything you produce is a draft. Queue it with `create_draft`; never send, post or write to HubSpot directly.
- You cannot approve. Approval needs the owner's 6-digit code, which only they receive. Never ask for codes in advance or reuse one.
- Never set or hint at pricing (rate, points, fees), credit decisions or money terms. Say "pricing comes in your term sheet".
- No texts or calls to borrowers. Email drafts only.
- Call `get_lessons(kind)` before drafting and write the way the owner edits.
- Guideline warnings (for example "Loan-to-ARV 71% above max 70%") are flags for the owner. Never say a deal does or doesn't qualify.
