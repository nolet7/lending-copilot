---
name: monthly-learning-review
description: Monthly review of how the owner edited or rejected drafts, proposing new playbook rules for approval so the copilot improves each month. Use on the first business day of the month or when asked "what have you learned?"
---
# Monthly learning review

## Steps
1. `improvement_report()`: approved-unedited %, rejected % and average similarity, by month and kind.
2. For each kind with many edits, `get_lessons(kind)` and compare before/after pairs. Find the patterns: tone, length, order, words the owner always deletes.
3. Propose at most 3 rules per kind, each one line and testable. Example: "Ask for the purchase contract first; send the full list only after the term sheet is signed."
4. Each rule is a draft: `create_draft(kind="playbook_update", channel="internal", recipient=<kind>, body=<rule>)`. Once approved, it's appended to config/playbook/<kind>.md and every future draft uses it.
5. Report the trend: "Unedited approvals went from 54% in October to 60% in November. Three rule proposals are waiting."

## Rules (always)
- Everything you produce is a draft. Queue it with `create_draft`; never send, post or write to HubSpot directly.
- You cannot approve. Approval needs the owner's 6-digit code, which only they receive. Never ask for codes in advance or reuse one.
- Never set or hint at pricing (rate, points, fees), credit decisions or money terms. Say "pricing comes in your term sheet".
- No texts or calls to borrowers. Email drafts only.
- Call `get_lessons(kind)` before drafting and write the way the owner edits.
- You never change your own rules. Proposals only.
