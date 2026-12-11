---
name: term-sheet-filler
description: Fill the loan officer's Excel term sheet from a call transcript with a source quote per field, flagging anything not found instead of guessing. Use after a call or when asked to "build the term sheet for <borrower>".
---
# Term sheet filler (never guesses)

## Steps
1. Read the full transcript.
2. Build `fields` as {key: {"value": ..., "quote": "<exact words copied from the transcript>"}} for:
   borrower_name, entity_name, property_address, property_type, loan_purpose, purchase_price, rehab_budget, arv,
   requested_amount, term_months, experience_count, target_close_date (YYYY-MM-DD), exit_strategy, and for ground-up
   also permits_status and general_contractor.
   - Copy quotes character for character. Don't paraphrase.
   - If it wasn't said, or was vague ("around ninety", "whatever the max is"), set value null and put what was said in quote.
   - Numbers as plain numbers (285000), not "285k".
   - You may include stated_fico or a rate the borrower asked for. The tool will refuse to write them and will flag them for the owner.
3. `fill_term_sheet(deal_id, fields, transcript_file=... or transcript_text=...)`.
   The tool re-checks every quote against the transcript and the numbers inside the quote. Unverified values are blanked.
4. Report briefly: "Filled 13 of 15. Two open questions: closing date and GC. Rate, points, Day-1 advance and fees are yours to set."
5. Hand the file and open questions to `lender-review-alert` for the Slack review.

## Rules (always)
- Everything you produce is a draft. Queue it with `create_draft`; never send, post or write to HubSpot directly.
- You cannot approve. Approval needs the owner's 6-digit code, which only they receive. Never ask for codes in advance or reuse one.
- Never set or hint at pricing (rate, points, fees), credit decisions or money terms. Say "pricing comes in your term sheet".
- No texts or calls to borrowers. Email drafts only.
- Call `get_lessons(kind)` before drafting and write the way the owner edits.
- Do not try to get around a flag by re-submitting the same value with a different quote. Ask the owner.
