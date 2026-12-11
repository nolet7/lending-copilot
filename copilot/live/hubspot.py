"""HubSpot CRM v3 (private app token).

Scopes: crm.objects.deals.read/write, crm.objects.contacts.read/write, crm.schemas.deals.read/write.
Notes are created as CRM objects associated to the deal; if HubSpot reports a missing scope for notes,
add the scope it names to the private app.
"""
import json
import os
import time

import requests

BASE = "https://api.hubapi.com"
PIPELINE_LABEL = "Private Lending (Copilot)"
GROUP = "lending_copilot"
STAGES = [("new_lead", "New lead", "0.05"), ("contacted", "Contacted", "0.1"), ("call_done", "Call done", "0.2"),
          ("term_sheet_sent", "Term sheet sent", "0.3"), ("docs_collecting", "Collecting docs", "0.4"),
          ("lender_review", "Lender review", "0.6"), ("approved", "Approved", "0.8"), ("closing", "Closing", "0.9"),
          ("funded", "Funded", "1.0"), ("lost", "Lost", "0.0")]
# (internal name, label, type, fieldType)
PROPS = [
    ("copilot_deal_id", "Copilot deal ID", "string", "text"),
    ("loan_type", "Loan type", "enumeration", "select"),
    ("borrower_name", "Borrower name", "string", "text"),
    ("borrower_email", "Borrower email", "string", "text"),
    ("borrower_phone", "Borrower phone", "string", "text"),
    ("entity_name", "Borrowing entity", "string", "text"),
    ("experience_count", "Completed projects (24 mo)", "number", "number"),
    ("property_address", "Property address", "string", "text"),
    ("property_city", "Property city", "string", "text"),
    ("property_state", "Property state", "string", "text"),
    ("purchase_price", "Purchase / land price", "number", "number"),
    ("rehab_budget", "Rehab / construction budget", "number", "number"),
    ("arv", "ARV / as-completed value", "number", "number"),
    ("lead_source", "Lead source (copilot)", "string", "text"),
    ("lead_message", "Lead message", "string", "textarea"),
    ("lender_name", "Lender", "string", "text"),
    ("term_sheet_sent_date", "Term sheet sent date", "date", "date"),
    ("submitted_date", "Submitted to lender", "date", "date"),
    ("lender_approval_date", "Lender approval date", "date", "date"),
    ("title_company", "Title company", "string", "text"),
    ("funded_date", "Funded date", "date", "date"),
    ("funded_amount", "Funded amount", "number", "number"),
    ("next_step_title", "Next step", "string", "text"),
    ("next_step_due", "Next step due", "date", "date"),
    ("stage_history_json", "Stage history (copilot)", "string", "textarea"),
    ("lost_reason", "Lost reason (copilot)", "string", "text"),
]
ASSOC_DEAL_TO_CONTACT = 3
ASSOC_NOTE_TO_DEAL = 214


def _token():
    t = os.environ.get("HUBSPOT_TOKEN")
    if not t:
        raise RuntimeError("HUBSPOT_TOKEN is not set")
    return t


def req(method: str, path: str, body: dict | None = None, params: dict | None = None, ok_conflict=False) -> dict:
    for attempt in range(4):
        r = requests.request(method, BASE + path, headers={"Authorization": f"Bearer {_token()}"},
                             json=body, params=params, timeout=30)
        if r.status_code == 429:  # rate limit: back off
            time.sleep(1.5 * (attempt + 1))
            continue
        if ok_conflict and r.status_code == 409:
            return {"conflict": True}
        if r.status_code >= 400:
            raise RuntimeError(f"HubSpot {method} {path} -> {r.status_code}: {r.text[:400]}")
        return r.json() if r.text else {}
    raise RuntimeError("HubSpot rate limit: retries exhausted")


def account_info() -> dict:
    return req("GET", "/account-info/v3/details")


# ---------- schema ----------
def ensure_properties():
    req("POST", "/crm/v3/properties/deals/groups", {"name": GROUP, "label": "Lending Copilot"}, ok_conflict=True)
    created = 0
    for name, label, typ, field in PROPS:
        body = {"name": name, "label": label, "type": typ, "fieldType": field, "groupName": GROUP}
        if typ == "enumeration":
            body["options"] = [{"label": "Fix and flip", "value": "fix_flip", "displayOrder": 0},
                               {"label": "Ground-up construction", "value": "ground_up", "displayOrder": 1}]
        if not req("POST", "/crm/v3/properties/deals", body, ok_conflict=True).get("conflict"):
            created += 1
    return created


def ensure_pipeline() -> tuple[str, dict]:
    """Returns (pipeline_id, {stage_key: stage_id})."""
    for p in req("GET", "/crm/v3/pipelines/deals").get("results", []):
        if p["label"] == PIPELINE_LABEL:
            return p["id"], _stage_map(p)
    body = {"label": PIPELINE_LABEL, "displayOrder": 1, "stages": [
        {"label": label, "displayOrder": i, "metadata": {"probability": prob}} for i, (_, label, prob) in enumerate(STAGES)]}
    p = req("POST", "/crm/v3/pipelines/deals", body)
    return p["id"], _stage_map(p)


def _stage_map(p):
    by_label = {s["label"]: s["id"] for s in p["stages"]}
    return {key: by_label[label] for key, label, _ in STAGES if label in by_label}


# ---------- records ----------
def upsert_contact(email: str, name: str, phone: str = "") -> str:
    found = req("POST", "/crm/v3/objects/contacts/search",
                {"filterGroups": [{"filters": [{"propertyName": "email", "operator": "EQ", "value": email}]}], "limit": 1})
    if found.get("results"):
        return found["results"][0]["id"]
    first, _, last = name.partition(" ")
    return req("POST", "/crm/v3/objects/contacts",
               {"properties": {"email": email, "firstname": first, "lastname": last, "phone": phone}})["id"]


def create_deal(props: dict, contact_id: str | None = None) -> str:
    body = {"properties": {k: v for k, v in props.items() if v not in (None, "")}}
    if contact_id:
        body["associations"] = [{"to": {"id": contact_id}, "types": [
            {"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": ASSOC_DEAL_TO_CONTACT}]}]
    return req("POST", "/crm/v3/objects/deals", body)["id"]


def update_deal(hs_id: str, props: dict) -> dict:
    return req("PATCH", f"/crm/v3/objects/deals/{hs_id}", {"properties": props})


def add_note(hs_deal_id: str, body: str) -> str:
    return req("POST", "/crm/v3/objects/notes", {
        "properties": {"hs_note_body": body.replace("\n", "<br>"), "hs_timestamp": int(time.time() * 1000)},
        "associations": [{"to": {"id": hs_deal_id}, "types": [
            {"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": ASSOC_NOTE_TO_DEAL}]}]})["id"]


def list_deals(pipeline_id: str) -> list[dict]:
    props = ["dealname", "amount", "closedate", "dealstage", "pipeline", "createdate"] + [p[0] for p in PROPS]
    out, after = [], None
    while True:
        body = {"filterGroups": [{"filters": [{"propertyName": "pipeline", "operator": "EQ", "value": pipeline_id}]}],
                "properties": props, "limit": 100}
        if after:
            body["after"] = after
        page = req("POST", "/crm/v3/objects/deals/search", body)
        out += page.get("results", [])
        after = page.get("paging", {}).get("next", {}).get("after")
        if not after:
            return out


def to_props(d: dict, stage_ids: dict, pipeline_id: str) -> dict:
    """Copilot deal dict -> HubSpot deal properties."""
    crm = d.get("crm", {})
    nxt = d.get("next_step") or {}
    return {
        "dealname": f"{d['borrower']['name']} | {d['property']['address'] or 'TBD'}",
        "pipeline": pipeline_id, "dealstage": stage_ids[d["stage"]],
        "amount": d.get("amount"), "closedate": d.get("closedate"),
        "copilot_deal_id": d["id"], "loan_type": d["loan_type"],
        "borrower_name": d["borrower"]["name"], "borrower_email": d["borrower"]["email"],
        "borrower_phone": d["borrower"].get("phone"), "entity_name": crm.get("entity_name"),
        "experience_count": d["borrower"].get("experience"),
        "property_address": d["property"]["address"], "property_city": d["property"].get("city"),
        "property_state": d["property"].get("state"), "purchase_price": d.get("purchase_price"),
        "rehab_budget": d.get("rehab_budget"), "arv": d.get("arv"), "lead_source": d.get("lead_source"),
        "lead_message": d.get("lead_message"), "lender_name": crm.get("lender_name"),
        "term_sheet_sent_date": crm.get("term_sheet_sent_date"), "submitted_date": crm.get("submitted_date"),
        "lender_approval_date": crm.get("lender_approval_date"), "title_company": crm.get("title_company"),
        "funded_date": crm.get("funded_date"), "funded_amount": crm.get("funded_amount"),
        "next_step_title": nxt.get("title"), "next_step_due": nxt.get("due"),
        "stage_history_json": json.dumps(d.get("stage_history", [])), "lost_reason": d.get("lost_reason"),
    }


def from_hubspot(rec: dict, stage_keys: dict) -> dict:
    """HubSpot deal -> copilot deal dict (the shape the rest of the code expects)."""
    p = rec["properties"]
    num = lambda k: float(p[k]) if p.get(k) not in (None, "") else None  # noqa: E731
    day = lambda k: (p.get(k) or "")[:10] or None  # noqa: E731
    stage = stage_keys.get(p.get("dealstage"), "new_lead")
    hist = json.loads(p["stage_history_json"]) if p.get("stage_history_json") else [{"stage": "new_lead", "date": day("createdate")}]
    if hist[-1]["stage"] != stage:  # stage moved in HubSpot since last sync
        hist.append({"stage": stage, "date": time.strftime("%Y-%m-%d")})
    d = {
        "id": p.get("copilot_deal_id") or f"HS-{rec['id']}", "hubspot_id": rec["id"],
        "created": (p.get("createdate") or "")[:16], "loan_type": p.get("loan_type") or "fix_flip", "stage": stage,
        "stage_history": hist, "lead_source": p.get("lead_source"), "lead_message": p.get("lead_message"),
        "borrower": {"name": p.get("borrower_name") or p.get("dealname", ""), "email": p.get("borrower_email") or "",
                     "phone": p.get("borrower_phone") or "", "entity": p.get("entity_name") or "",
                     "experience": int(num("experience_count") or 0)},
        "property": {"address": p.get("property_address") or "", "city": p.get("property_city") or "",
                     "state": p.get("property_state") or "", "type": ""},
        "amount": num("amount"), "purchase_price": num("purchase_price"), "rehab_budget": num("rehab_budget"),
        "arv": num("arv"), "lender_name": p.get("lender_name"), "closedate": day("closedate"),
        "funded_amount": num("funded_amount"), "lost_reason": p.get("lost_reason"),
        "next_step": {"title": p["next_step_title"], "due": day("next_step_due")} if p.get("next_step_title") else None,
    }
    d["crm"] = {"borrower_name": p.get("borrower_name"), "email": p.get("borrower_email"), "lead_source": p.get("lead_source"),
                "phone": p.get("borrower_phone"), "loan_type": p.get("loan_type"), "property_address": p.get("property_address"),
                "amount": num("amount"), "purchase_price": num("purchase_price"), "arv": num("arv"),
                "term_sheet_sent_date": day("term_sheet_sent_date"), "rehab_budget": num("rehab_budget"),
                "entity_name": p.get("entity_name"), "lender_name": p.get("lender_name"),
                "submitted_date": day("submitted_date"), "lender_approval_date": day("lender_approval_date"),
                "closedate": day("closedate"), "title_company": p.get("title_company"),
                "funded_date": day("funded_date"), "funded_amount": num("funded_amount")}
    return d


def sync_into(store) -> dict:
    """Pull the copilot pipeline from HubSpot into the local working store."""
    pipeline_id, stage_ids = ensure_pipeline()
    keys = {v: k for k, v in stage_ids.items()}
    deals = list_deals(pipeline_id)
    for rec in deals:
        store.save_deal(from_hubspot(rec, keys))
    store.audit("copilot", "hubspot_sync", pipeline_id, {"deals": len(deals)})
    return {"pipeline_id": pipeline_id, "deals_synced": len(deals)}
