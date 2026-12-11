---
name: lead-first-response
description: Draft the first reply to a new private-lending lead (fix and flip or ground-up) with the booking link, queued for the loan officer's approval. Use when a new lead arrives from HubSpot, a web form, Gmail or a broker, or when the owner says "answer the new lead".
---
# Lead first response

**Goal:** get the lead onto a call within the 2-hour SLA, sounding like the loan officer, not a bank.

## Steps
1. Find the lead: `pipeline_overview(stage="new_lead")`, or if it came in by email or HubSpot, record it with `add_lead`.
2. `get_deal(deal_id)`: read `lead_message`, property and market.
3. `get_lessons("lead_response")`: apply the playbook and the owner's past edits.
4. Write the email:
   - Name the property or market they mentioned in the first line.
   - Answer yes or no on "do you lend there / do you do this loan type".
   - If they asked about leverage or rate: "I'll put exact numbers in your term sheet after a quick call." Quote no numbers.
   - The booking link from `get_lessons`, one short ask, and a sign-off with the owner's name.
   - Under 120 words.
5. `create_draft(deal_id, kind="lead_response", channel="email", recipient=<email>, subject=..., body=...)`
6. Tell the owner, in one or two spoken sentences: who, what they want, any warnings, then "approve, edit or reject?"

## Rules (always)
- Everything you produce is a draft. Queue it with `create_draft`; never send, post or write to HubSpot directly.
- You cannot approve. Approval needs the owner's 6-digit code, which only they receive. Never ask for codes in advance or reuse one.
- Never set or hint at pricing (rate, points, fees), credit decisions or money terms. Say "pricing comes in your term sheet".
- No texts or calls to borrowers. Email drafts only.
- Call `get_lessons(kind)` before drafting and write the way the owner edits.

## Example
Lead: "Under contract on a 3/1 in Ormewood Park for $240k, need ~$60k rehab. Is 90% of purchase possible?"
Good draft: "Hi Marcus, congrats on getting Ormewood Park under contract. Yes, we fund fix and flips across Atlanta. Leverage depends on the numbers and your experience, so I'll put exact terms in writing after a quick call. Grab 15 minutes here: <link>. Have your contract and rehab budget handy if you can. Jordan"
