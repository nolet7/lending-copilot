#!/usr/bin/env python3
"""Generate deterministic sample data: pipeline deals, borrower docs, request items,
learning history and the Excel term sheet template. Run from the repo root."""
import json
import random
from datetime import date, datetime, timedelta
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

random.seed(7)
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "sample_data"
TODAY = date(2026, 12, 10)
STAGES = ["new_lead", "contacted", "call_done", "term_sheet_sent", "docs_collecting", "lender_review", "approved", "closing", "funded"]
ADVANCE = {"new_lead": .93, "contacted": .85, "call_done": .85, "term_sheet_sent": .7, "docs_collecting": .85,
           "lender_review": .85, "approved": .94, "closing": .98}
GAP = {"new_lead": (0, 1), "contacted": (1, 4), "call_done": (0, 3), "term_sheet_sent": (3, 10), "docs_collecting": (5, 14),
       "lender_review": (3, 9), "approved": (3, 8), "closing": (5, 12)}
LOST = ["went with another lender", "deal fell through", "pricing", "unresponsive", "didn't meet guidelines"]
FIRST = ["Andre", "Brianna", "Carlos", "Dana", "Elijah", "Fiona", "Grant", "Hector", "Imani", "Jamal", "Keisha", "Lamar",
         "Monica", "Nate", "Olu", "Paige", "Quinn", "Rosa", "Sean", "Tia", "Victor", "Wendy", "Xavier", "Yvonne", "Zack"]
LAST = ["Adams", "Baker", "Chen", "Diaz", "Evans", "Foster", "Gupta", "Hughes", "Ibarra", "Jensen", "Kowalski", "Lopez",
        "Mensah", "Novak", "Owens", "Price", "Ramirez", "Stone", "Tran", "Underwood", "Vega", "Walsh"]
MARKETS = [("Atlanta", "GA"), ("Charlotte", "NC"), ("Tampa", "FL"), ("Dallas", "TX"), ("Phoenix", "AZ"), ("Cleveland", "OH"),
           ("Indianapolis", "IN"), ("Nashville", "TN"), ("Columbus", "OH"), ("Kansas City", "MO"), ("Birmingham", "AL")]
STREETS = ["Maple Ave", "Oak St", "Pine Ridge Rd", "Cedar Ln", "Elm Dr", "Lakeview Blvd", "Hillcrest Ct", "Park Pl", "Ridgeway Dr"]
SOURCES = ["website form", "broker referral", "BiggerPockets", "repeat borrower", "Google ads", "REIA meetup"]
LENDERS = ["Harbor Point Capital", "Keystone Builder Finance"]


def iso(d):
    return d.isoformat()


def crm_for(d):
    """HubSpot-style properties, with some deliberately missing so CRM checks have something to find."""
    st = [h["stage"] for h in d["stage_history"]]
    c = {"borrower_name": d["borrower"]["name"], "email": d["borrower"]["email"], "lead_source": d["lead_source"],
         "phone": d["borrower"]["phone"], "loan_type": d["loan_type"]}
    if "call_done" in st:
        c.update(property_address=d["property"]["address"], amount=d["amount"], purchase_price=d["purchase_price"], arv=d["arv"])
    if "term_sheet_sent" in st:
        c.update(term_sheet_sent_date=next(h["date"] for h in d["stage_history"] if h["stage"] == "term_sheet_sent"),
                 rehab_budget=d["rehab_budget"])
    if "docs_collecting" in st:
        c["entity_name"] = d["borrower"]["entity"]
    if "lender_review" in st:
        c.update(lender_name=d["lender_name"], submitted_date=next(h["date"] for h in d["stage_history"] if h["stage"] == "lender_review"))
    if "approved" in st:
        c["lender_approval_date"] = next(h["date"] for h in d["stage_history"] if h["stage"] == "approved")
    if "closing" in st:
        c.update(closedate=d.get("closedate"), title_company="Peachtree Title Co.")
    if "funded" in st:
        c.update(funded_date=d["stage_history"][-1]["date"], funded_amount=d["funded_amount"])
    return c


def make_deal(i, created, fn, ln, city, state, loan_type):
    price = random.randrange(90, 520, 5) * 1000
    rehab = random.randrange(25, 160, 5) * 1000 if loan_type == "fix_flip" else random.randrange(250, 700, 10) * 1000
    arv = round((price + rehab) * random.uniform(1.25, 1.6), -4)
    amount = round(min(0.9 * price + rehab, 0.7 * arv), -3)
    return {
        "id": f"D-{i}", "created": created.isoformat(timespec="minutes"), "loan_type": loan_type,
        "borrower": {"name": f"{fn} {ln}", "email": f"{fn.lower()}.{ln.lower()}@example.com",
                     "phone": f"(555) {random.randint(200, 989)}-{random.randint(1000, 9999)}",
                     "entity": f"{ln} {random.choice(['Holdings', 'Properties', 'Capital', 'Homes'])} LLC",
                     "experience": random.choice([0, 1, 2, 3, 4, 6, 8, 12])},
        "property": {"address": f"{random.randint(100, 9999)} {random.choice(STREETS)}, {city}, {state}", "city": city, "state": state,
                     "type": "SFR" if loan_type == "fix_flip" else "New construction"},
        "lead_source": random.choice(SOURCES), "purchase_price": price, "rehab_budget": rehab, "arv": arv, "amount": amount,
        "lender_name": None, "stage": "new_lead", "stage_history": [{"stage": "new_lead", "date": iso(created.date())}],
    }


def progress(d):
    day = date.fromisoformat(d["stage_history"][0]["date"])
    for st in STAGES[:-1]:
        nxt = STAGES[STAGES.index(st) + 1]
        day = day + timedelta(days=random.randint(*GAP[st]))
        if day > TODAY:
            break
        if random.random() > ADVANCE[st]:
            if (TODAY - day).days > 14 and random.random() < .6:  # stale -> lost
                d["stage"], d["lost_reason"] = "lost", random.choice(LOST)
                d["stage_history"].append({"stage": "lost", "date": iso(day)})
            break
        d["stage_history"].append({"stage": nxt, "date": iso(day)})
        d["stage"] = nxt
        if nxt == "lender_review":
            d["lender_name"] = random.choice(LENDERS)
        if nxt == "closing":
            d["closedate"] = iso(day + timedelta(days=random.randint(3, 12)))
        if nxt == "funded":
            d["funded_amount"] = d["amount"]


def main():
    deals = []
    # ~70 background deals over the last 90 days
    for n in range(70):
        created = datetime.combine(TODAY - timedelta(days=random.randint(0, 90)), datetime.min.time()) + timedelta(hours=random.randint(8, 18))
        city, state = random.choice(MARKETS)
        d = make_deal(1000 + n, created, random.choice(FIRST), random.choice(LAST), city, state,
                      "ground_up" if random.random() < .22 else "fix_flip")
        progress(d)
        if d["stage"] not in ("funded", "lost"):
            due = TODAY + timedelta(days=random.randint(-2, 7))
            d["next_step"] = {"title": {"new_lead": "first call", "contacted": "intro call", "call_done": "send term sheet",
                                        "term_sheet_sent": "term sheet follow-up", "docs_collecting": "doc follow-up",
                                        "lender_review": "lender check-in", "approved": "send closing details",
                                        "closing": "confirm closing"}[d["stage"]], "due": iso(due)}
        deals.append(d)

    # ---- named demo deals ----
    def named(i, created, name, email, entity, exp, addr, city, state, lt, stage, hist, **kw):
        fn, ln = name.split(" ", 1)
        d = make_deal(i, created, fn, ln, city, state, lt)
        d["borrower"].update(name=name, email=email, entity=entity, experience=exp)
        d["property"]["address"] = addr
        d["stage"], d["stage_history"] = stage, [{"stage": s, "date": dt} for s, dt in hist]
        d.update(kw)
        return d

    deals += [
        named(1101, datetime(2026, 12, 9, 16, 40), "Marcus Bell", "marcus.bell@example.com", "Bell Street Homes LLC", 2,
              "77 Glenwood Ave SE, Atlanta, GA 30316", "Atlanta", "GA", "fix_flip", "new_lead", [("new_lead", "2026-12-09")],
              lead_source="website form", amount=None, purchase_price=None, rehab_budget=None, arv=None,
              lead_message="Hi, I'm under contract on a 3/1 in Ormewood Park for $240k, need about $60k for rehab. "
                           "Closing in 3 weeks. Do you lend in Atlanta? Is 90% of purchase possible?",
              next_step={"title": "first response", "due": "2026-12-09"}),
        named(1102, datetime(2026, 12, 4, 11, 0), "Tasha Morgan", "tasha@morganpg.example", "Morgan Property Group LLC", 6,
              "412 Oakridge Drive, Atlanta, GA 30310", "Atlanta", "GA", "fix_flip", "call_done",
              [("new_lead", "2026-12-04"), ("contacted", "2026-12-05"), ("call_done", "2026-12-10")],
              purchase_price=285000, rehab_budget=95000, arv=510000, amount=342000, lead_source="repeat borrower",
              next_step={"title": "send term sheet", "due": "2026-12-11"}),
        named(1103, datetime(2026, 12, 7, 9, 15), "Ravi Desai", "ravi@desaidev.example", "Desai Development LLC", 3,
              "2218 West Coronado Road, Phoenix, AZ 85009", "Phoenix", "AZ", "ground_up", "call_done",
              [("new_lead", "2026-12-07"), ("contacted", "2026-12-08"), ("call_done", "2026-12-10")],
              purchase_price=140000, rehab_budget=460000, arv=890000, amount=520000, lead_source="broker referral",
              next_step={"title": "send term sheet", "due": "2026-12-12"}),
        named(1104, datetime(2026, 12, 8, 14, 0), "Kevin O'Brien", "kobrien@example.com", "(not formed)", 0,
              "1457 West 98th Street, Cleveland, OH 44102", "Cleveland", "OH", "fix_flip", "call_done",
              [("new_lead", "2026-12-08"), ("contacted", "2026-12-09"), ("call_done", "2026-12-10")],
              purchase_price=None, rehab_budget=None, arv=None, amount=None, lead_source="Google ads",
              next_step={"title": "send ARV guidance", "due": "2026-12-11"}),
        named(1090, datetime(2026, 11, 18, 10, 0), "Angela Brooks", "angela@brookshomes.example", "Brooks Homes LLC", 4,
              "903 Delmar Ave, Charlotte, NC 28208", "Charlotte", "NC", "fix_flip", "docs_collecting",
              [("new_lead", "2026-11-18"), ("contacted", "2026-11-18"), ("call_done", "2026-11-20"),
               ("term_sheet_sent", "2026-11-24"), ("docs_collecting", "2026-11-28")],
              purchase_price=210000, rehab_budget=70000, arv=395000, amount=259000,
              next_step={"title": "doc follow-up", "due": "2026-12-08"}),
        named(1092, datetime(2026, 11, 10, 10, 0), "Derek Fields", "dfields@example.com", "Fields Capital LLC", 1,
              "58 Wren St, Tampa, FL 33604", "Tampa", "FL", "fix_flip", "docs_collecting",
              [("new_lead", "2026-11-10"), ("contacted", "2026-11-11"), ("call_done", "2026-11-12"),
               ("term_sheet_sent", "2026-11-14"), ("docs_collecting", "2026-11-18")],
              purchase_price=180000, rehab_budget=55000, arv=330000, amount=217000,
              next_step={"title": "doc follow-up", "due": "2026-12-05"}),
        named(1085, datetime(2026, 10, 28, 9, 0), "Luis Herrera", "luis@herrerare.example", "Herrera RE Partners LLC", 5,
              "2741 Seminole St, Dallas, TX 75215", "Dallas", "TX", "fix_flip", "approved",
              [("new_lead", "2026-10-28"), ("contacted", "2026-10-28"), ("call_done", "2026-10-30"), ("term_sheet_sent", "2026-11-02"),
               ("docs_collecting", "2026-11-05"), ("lender_review", "2026-11-25"), ("approved", "2026-12-09")],
              purchase_price=255000, rehab_budget=85000, arv=425000, amount=301000, lender_name="Harbor Point Capital",
              next_step={"title": "send closing details", "due": "2026-12-10"}),
        named(1080, datetime(2026, 10, 15, 9, 0), "Sam Whitfield", "sam@whitfieldbuilds.example", "Whitfield Builds LLC", 8,
              "16 Larkspur Ln, Nashville, TN 37207", "Nashville", "TN", "ground_up", "closing",
              [("new_lead", "2026-10-15"), ("contacted", "2026-10-15"), ("call_done", "2026-10-17"), ("term_sheet_sent", "2026-10-20"),
               ("docs_collecting", "2026-10-23"), ("lender_review", "2026-11-12"), ("approved", "2026-11-26"), ("closing", "2026-12-03")],
              purchase_price=190000, rehab_budget=540000, arv=1150000, amount=610000, lender_name="Keystone Builder Finance",
              closedate="2026-12-15", next_step={"title": "confirm closing", "due": "2026-12-12"}),
    ]
    for d in deals:
        d["crm"] = crm_for(d)
    # deliberate CRM gaps
    for d in deals:
        if d["id"] in ("D-1090",):
            d["crm"].pop("entity_name", None)
        if d["id"] in ("D-1085",):
            d["crm"]["submitted_date"] = None
    (DATA / "deals.json").write_text(json.dumps(deals, indent=1))
    print(f"deals.json: {len(deals)} deals")

    # ---- request items for named deals ----
    reqs = json.loads((ROOT / "config" / "doc_requirements.json").read_text())
    items = []

    def add(deal_id, lt, requested, received_keys, reminders=0, last=None):
        for r in reqs[lt]:
            got = r["key"] in received_keys
            items.append({"deal_id": deal_id, "doc_key": r["key"], "name": r["name"], "source": r["from"],
                          "status": "received" if got else "requested", "requested_at": requested,
                          "received_at": requested if got else None, "reminder_count": 0 if got else reminders,
                          "last_reminder_at": None if got else last})
    add("D-1090", "fix_flip", "2026-11-28", ["purchase_contract", "photo_id", "entity_docs", "term_sheet_signed"], 1, "2026-12-01")
    add("D-1092", "fix_flip", "2026-11-18", ["purchase_contract", "term_sheet_signed"], 3, "2026-11-30")
    all_ff = [r["key"] for r in reqs["fix_flip"]]
    add("D-1085", "fix_flip", "2026-11-05", [k for k in all_ff if k != "insurance_binder"], 2, "2026-11-20")
    add("D-1080", "ground_up", "2026-10-23", [r["key"] for r in reqs["ground_up"]])
    (DATA / "request_items.json").write_text(json.dumps(items, indent=1))
    print(f"request_items.json: {len(items)} items")

    # ---- borrower documents for the approved deal (submission package demo) ----
    docdir = DATA / "docs" / "D-1085"
    docdir.mkdir(parents=True, exist_ok=True)
    dates = {"bank_statements": "2026-09-20", "credit_auth": "2026-11-06", "track_record": "2026-11-06",
             "title_commitment": "2026-11-28", "appraisal": "2026-11-30"}
    files = []
    for r in reqs["fix_flip"]:
        if r["key"] == "insurance_binder":
            continue
        fname = f"{r['key']}.pdf"
        _tiny_pdf(docdir / fname, f"SAMPLE - {r['name']} - Herrera RE Partners LLC - 2741 Seminole St, Dallas, TX")
        files.append({"doc_key": r["key"], "filename": fname, "doc_date": dates.get(r["key"], "2026-11-06")})
    (docdir / "manifest.json").write_text(json.dumps({"deal_id": "D-1085", "files": files}, indent=1))
    print(f"docs/D-1085: {len(files)} files (insurance binder missing, bank statements stale)")

    # ---- learning history: drafts the owner approved / edited / rejected, Sep-Dec ----
    hist = []
    plan = {"2026-09": (28, .32), "2026-10": (46, .48), "2026-11": (61, .63), "2026-12": (24, .75)}
    kinds = ["lead_response", "reminder", "lender_alert", "finalize_message", "call_summary"]
    for month, (n, unedited) in plan.items():
        for _ in range(n):
            r = random.random()
            if r < unedited:
                hist.append({"kind": random.choice(kinds), "month": month, "similarity": 1.0, "outcome": "approved"})
            elif r < 0.93:
                hist.append({"kind": random.choice(kinds), "month": month, "similarity": round(random.uniform(.55, .95), 3), "outcome": "approved"})
            else:
                hist.append({"kind": random.choice(kinds), "month": month, "similarity": 0.0, "outcome": "rejected",
                             "note": random.choice(["Too long", "Don't mention rates in first email", "Wrong borrower name",
                                                    "Ask for the contract first, not the full list"])})
    hist += [
        {"kind": "lead_response", "month": "2026-11", "similarity": 0.71, "outcome": "approved",
         "before": "Hello Marcus,\n\nThank you for reaching out to Summit Bridge Capital! We offer a wide range of loan products for real estate investors...",
         "after": "Hi Marcus, thanks for the note on the Ormewood Park deal. Yes, we lend in Atlanta. Grab 15 minutes here and we'll go over numbers:"},
        {"kind": "reminder", "month": "2026-11", "similarity": 0.82, "outcome": "approved",
         "before": "Dear Borrower, this is a reminder that the following documents are outstanding:",
         "after": "Hi Angela, quick one: still need these two to keep closing on track:"},
    ]
    (DATA / "draft_history.json").write_text(json.dumps(hist, indent=1))
    print(f"draft_history.json: {len(hist)} past drafts")

    make_template(DATA / "templates" / "term_sheet_template.xlsx")


def _tiny_pdf(path: Path, text: str):
    text = text.replace("(", "[").replace(")", "]")
    stream = f"BT /F1 12 Tf 50 740 Td ({text}) Tj ET".encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offs = bytearray(b"%PDF-1.4\n"), []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    x = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offs)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x)
    path.write_bytes(out)


def make_template(path: Path):
    """A stand-in for the loan officer's own term sheet. Replace it with yours and edit config/termsheet_fields.json."""
    spec = json.loads((ROOT / "config" / "termsheet_fields.json").read_text())
    wb = Workbook()
    ws = wb.active
    ws.title = spec["sheet"]
    navy, thin = "1F2A44", Side(style="thin", color="D0D5DD")
    ws["A1"] = "SUMMIT BRIDGE CAPITAL"
    ws["A1"].font = Font(bold=True, size=16, color=navy)
    ws["A2"] = "Indicative Term Sheet: Bridge / Construction Loan"
    ws["A2"].font = Font(italic=True, color="555555")
    ws["A3"] = "Non-binding. Subject to underwriting, appraisal, title and final lender approval."
    ws["A3"].font = Font(size=9, color="777777")
    ws["A5"], ws["A23"], ws["A29"] = "DEAL DETAILS", "PRICING (Loan officer only)", "KEY RATIOS"
    for c in ("A5", "A23", "A29"):
        ws[c].font = Font(bold=True, color="FFFFFF")
        ws[c].fill = PatternFill("solid", fgColor=navy)
        ws[c.replace("A", "B")].fill = PatternFill("solid", fgColor=navy)
    for f in spec["fields"]:
        row = int(f["cell"][1:])
        ws[f"A{row}"] = f["label"]
        ws[f"A{row}"].font = Font(bold=True)
        for col in "AB":
            ws[f"{col}{row}"].border = Border(bottom=thin)
        if f["type"] == "pct":
            ws[f["cell"]].number_format = "0.00%"
    for c in spec["computed"]:
        row = int(c["cell"][1:])
        ws[f"A{row}"] = c["label"]
        ws[f"A{row}"].font = Font(bold=True)
        ws[c["cell"]] = c["formula"]
        ws[c["cell"]].number_format = c["format"]
    ws["A34"] = "Prepared by: Jordan Reyes, Summit Bridge Capital"
    ws["A35"] = "Borrower signature: ______________________   Date: __________"
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 46
    for row in ws.iter_rows(min_row=6, max_row=32):
        for cell in row:
            cell.alignment = Alignment(vertical="center")
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    print(f"template: {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
