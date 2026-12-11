"""Hard rules enforced in code, not just in prompts.

1. Every outbound action is a draft that needs the owner's one-time approval code.
2. SMS and phone calls to borrowers are disabled until written consent rules exist.
3. Claude never fills pricing, credit or money fields on a term sheet.
4. Drafts are scanned for risky content and the warnings are shown to the owner.
5. Sensitive identifiers (SSN, full account numbers) block a draft outright.
"""
import re

from .config import SETTINGS

# risk class per draft kind; every class still needs approval, risk drives warnings & UI color
KIND_RISK = {
    "lead_response": "borrower_message",
    "reminder": "borrower_message",
    "finalize_message": "borrower_message",
    "borrower_checklist": "borrower_message",
    "lender_submission": "lender_message",
    "lender_alert": "internal_alert",
    "crm_update": "system_of_record",
    "term_sheet": "pricing",
    "playbook_update": "agent_behavior",
}
BLOCKED_CHANNELS = {"sms", "call", "voice_call", "whatsapp", "imessage"}
ALLOWED_CHANNELS = {"email", "slack", "hubspot", "portal", "internal"}


class GuardrailViolation(Exception):
    pass


_PATTERNS = [
    ("block", r"\b\d{3}-\d{2}-\d{4}\b", "Looks like a Social Security number. Remove it."),
    ("block", r"\b\d{12,17}\b", "Looks like a full account number. Remove it."),
    ("warn", r"\b\d{1,2}(\.\d{1,3})?\s?%", "Contains a percentage (rate, LTV or points?). Pricing needs your sign-off."),
    ("warn", r"\b\d(\.\d+)?\s?points?\b", "Mentions points. Pricing needs your sign-off."),
    ("warn", r"\b(approved|pre-?approved|guarantee[sd]?|locked|commitment)\b", "Approval or commitment language. Confirm that's accurate."),
    ("warn", r"\$\s?\d[\d,]*(\.\d+)?\s?(k|m|K|M)?\b", "Contains a dollar figure. Check it before it goes out."),
    ("warn", r"\b(credit score|fico)\b", "Mentions credit. Credit decisions are yours only."),
    ("warn", r"\b(wire|routing number|send funds|deposit)\b", "Money movement language. Confirm wire instructions by phone, never email."),
]


def check_channel(channel: str):
    c = channel.lower()
    if c in BLOCKED_CHANNELS and not SETTINGS.get("sms_and_calls_enabled"):
        raise GuardrailViolation(f"Channel '{channel}' is disabled: no automated texting or calling of borrowers.")
    if c not in ALLOWED_CHANNELS | BLOCKED_CHANNELS:
        raise GuardrailViolation(f"Unknown channel '{channel}'.")


def scan(text: str, kind: str) -> list[dict]:
    """Return warnings. Raises GuardrailViolation on blocking content."""
    out = []
    risk = KIND_RISK.get(kind, "internal_alert")
    for level, pat, msg in _PATTERNS:
        if re.search(pat, text, re.IGNORECASE):
            if level == "block":
                raise GuardrailViolation(msg)
            # internal Slack alerts discuss numbers by design; only warn on outbound messages
            if risk in {"borrower_message", "lender_message"}:
                out.append({"level": level, "message": msg})
    if risk == "borrower_message" and len(text) > 2500:
        out.append({"level": "warn", "message": "Long message for a borrower. Consider trimming."})
    return out
