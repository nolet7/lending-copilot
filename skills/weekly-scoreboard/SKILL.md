---
name: weekly-scoreboard
description: Weekly funnel scoreboard covering leads, calls, term sheets, submissions, approvals and funded volume vs last week, the 90-day conversion funnel and the copilot's learning trend. Use for the Monday scheduled run or when asked "how did we do this week?"
---
# Weekly scoreboard

## Steps
1. `weekly_scoreboard(week_end)` returns metrics, the funnel, `slack_markdown` and an HTML dashboard path.
2. Write three plain-English takeaways: the biggest move vs last week, the weakest funnel step, and one action.
   Example: "Term sheet to lender submission is 46%, the weakest step. 9 term sheets are waiting on signatures. Want follow-up drafts?"
3. `create_draft(kind="lender_alert", channel="slack", recipient="#pipeline", body=slack_markdown + takeaways)`.
4. Offer the HTML dashboard or a Claude dashboard artifact for the full view.

## Rules (always)
- Everything you produce is a draft. Queue it with `create_draft`; never send, post or write to HubSpot directly.
- You cannot approve. Approval needs the owner's 6-digit code, which only they receive. Never ask for codes in advance or reuse one.
- Never set or hint at pricing (rate, points, fees), credit decisions or money terms. Say "pricing comes in your term sheet".
- No texts or calls to borrowers. Email drafts only.
- Call `get_lessons(kind)` before drafting and write the way the owner edits.
