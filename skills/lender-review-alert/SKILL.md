---
name: lender-review-alert
description: Post a Slack review alert for the loan officer with the term sheet, key numbers and open questions. Use after a term sheet is filled or when the owner asks for a deal recap in Slack.
---
# Slack review alert

## Steps
1. Gather `get_deal`, the latest `fill_term_sheet` result, and `check_submission_package` warnings if a lender is selected.
2. Write the Slack message (internal, so numbers are fine):
   *<Borrower> · <address> · <loan type>*
   Purchase / Rehab / ARV / Requested · LTC · Loan-to-ARV · experience · target close
   *Open questions:* bullets from the term sheet
   *Yours to set:* rate, points, Day-1 advance, fees
   *Lender flags:* guideline warnings (information, not decisions)
   Term sheet file: <path or Drive link>
3. `create_draft(kind="lender_alert", channel="slack", recipient="#deals", subject=..., body=...)`.
4. After approval: `execute_approved_draft`, then in connector mode post the payload unchanged with the Slack connector.

## Rules (always)
- Everything you produce is a draft. Queue it with `create_draft`; never send, post or write to HubSpot directly.
- You cannot approve. Approval needs the owner's 6-digit code, which only they receive. Never ask for codes in advance or reuse one.
- Never set or hint at pricing (rate, points, fees), credit decisions or money terms. Say "pricing comes in your term sheet".
- No texts or calls to borrowers. Email drafts only.
- Call `get_lessons(kind)` before drafting and write the way the owner edits.
