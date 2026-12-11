"""Borrower checklist (dashboard view), and the lender submission package with a gap check."""
import html
import json
import shutil
import zipfile
from datetime import date
from pathlib import Path

from .config import DATA, OUT, load
from .requests import items, requirements
from .store import Store

STAGES = ["new_lead", "contacted", "call_done", "term_sheet_sent", "docs_collecting", "lender_review", "approved", "closing", "funded"]
BORROWER_STEPS = [
    ("Intro call with your loan officer", "call_done"),
    ("Review and sign your term sheet", "docs_collecting"),
    ("Upload your documents", "lender_review"),
    ("Appraisal and title (we order these)", "approved"),
    ("Lender approval", "approved"),
    ("Schedule closing with title", "closing"),
    ("Funded", "funded"),
]


def borrower_checklist(store: Store, deal_id: str) -> dict:
    """Builds the borrower-facing checklist. Borrower-safe: no internal notes, pricing or lender names."""
    deal = store.get_deal(deal_id)
    idx = STAGES.index(deal["stage"]) if deal["stage"] in STAGES else 0
    steps = [{"step": s, "done": idx >= STAGES.index(gate)} for s, gate in BORROWER_STEPS]
    docs = [{"name": i["name"], "status": i["status"], "you_provide": i["source"] == "borrower"} for i in items(store, deal_id)]
    data = {"deal_id": deal_id, "borrower_first_name": deal["borrower"]["name"].split()[0],
            "property": deal["property"]["address"], "steps": steps, "documents": docs}

    rows = "".join(
        f"<li class='{'done' if s['done'] else ''}'><span>{'✓' if s['done'] else '○'}</span>{html.escape(s['step'])}</li>" for s in steps)
    drows = "".join(
        f"<tr><td>{html.escape(d['name'])}</td><td class='{d['status']}'>"
        f"{'Received' if d['status'] == 'received' else ('Needed from you' if d['you_provide'] else 'We are ordering this')}</td></tr>"
        for d in docs)
    got = sum(d["status"] == "received" for d in docs)
    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Your loan checklist</title><style>
body{{font-family:system-ui,-apple-system,Segoe UI,sans-serif;margin:0;background:#f5f6f8;color:#1b2330}}
main{{max-width:720px;margin:auto;padding:24px}} .card{{background:#fff;border-radius:12px;padding:20px;margin-bottom:16px;box-shadow:0 1px 3px #0001}}
h1{{font-size:22px;margin:0 0 4px}} p.sub{{color:#5b6573;margin:0}} ul{{list-style:none;padding:0;margin:0}}
li{{padding:10px 0;border-bottom:1px solid #eef0f3;display:flex;gap:12px}} li span{{width:20px;color:#9aa3af}} li.done span{{color:#1e8e3e;font-weight:700}}
li.done{{color:#5b6573}} table{{width:100%;border-collapse:collapse}} td{{padding:9px 4px;border-bottom:1px solid #eef0f3}}
td.received{{color:#1e8e3e}} td.requested{{color:#b06000;font-weight:600}} .bar{{height:8px;background:#e6e9ee;border-radius:4px;margin-top:10px}}
.bar div{{height:8px;background:#1a73e8;border-radius:4px;width:{round(100 * got / max(len(docs), 1))}%}}
</style></head><body><main>
<div class="card"><h1>Hi {html.escape(data['borrower_first_name'])}, here's your loan checklist</h1><p class="sub">{html.escape(data['property'])}</p></div>
<div class="card"><h2>Steps</h2><ul>{rows}</ul></div>
<div class="card"><h2>Documents ({got} of {len(docs)} received)</h2><div class="bar"><div></div></div><table>{drows}</table></div>
<p class="sub">Questions? Reply to your loan officer's last email.</p>
</main></body></html>"""
    out = OUT / "borrower_checklists" / f"{deal_id}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    data["html"] = str(out)
    return data


def _manifest(deal_id: str) -> dict:
    p = DATA / "docs" / deal_id / "manifest.json"
    return json.loads(p.read_text()) if p.exists() else {"files": []}


def check_package(store: Store, deal_id: str, as_of: date, termsheet_report: dict | None = None) -> dict:
    deal = store.get_deal(deal_id)
    files = {f["doc_key"]: f for f in _manifest(deal_id)["files"]}
    gaps, warnings, included = [], [], []
    for r in requirements(deal["loan_type"]):
        f = files.get(r["key"])
        if not f or not (DATA / "docs" / deal_id / f["filename"]).exists():
            gaps.append(f"Missing: {r['name']} (from {r['from']})")
            continue
        age = (as_of - date.fromisoformat(f["doc_date"])).days
        if r["max_age_days"] and age > r["max_age_days"]:
            gaps.append(f"Stale: {r['name']} is {age} days old (limit {r['max_age_days']})")
        included.append({**f, "name": r["name"]})
    if termsheet_report and termsheet_report.get("open_questions"):
        gaps.append(f"Term sheet has {len(termsheet_report['open_questions'])} open question(s)")

    # Lender guideline flags. These are information for the LO, not decisions.
    g = load("lender_guidelines.json").get(deal.get("lender_name") or "")
    if g:
        cost = (deal.get("purchase_price") or 0) + (deal.get("rehab_budget") or 0)
        if cost and deal.get("amount") and deal["amount"] / cost > g["max_ltc"]:
            warnings.append(f"LTC {deal['amount'] / cost:.0%} is above {deal['lender_name']} max {g['max_ltc']:.0%}")
        if deal.get("arv") and deal.get("amount") and deal["amount"] / deal["arv"] > g["max_ltarv"]:
            warnings.append(f"Loan-to-ARV {deal['amount'] / deal['arv']:.0%} is above max {g['max_ltarv']:.0%}")
        if deal["borrower"].get("experience", 0) < g["min_experience"]:
            warnings.append(f"Experience {deal['borrower'].get('experience', 0)} is below lender minimum {g['min_experience']}")
        if deal["loan_type"] not in g["loan_types"]:
            warnings.append(f"{deal['lender_name']} doesn't list {deal['loan_type']} loans")
    elif deal.get("lender_name"):
        warnings.append(f"No guidelines on file for lender {deal['lender_name']}")
    else:
        gaps.append("No lender selected")
    return {"deal_id": deal_id, "ready": not gaps, "gaps": gaps, "warnings": warnings, "included": included}


def assemble_package(store: Store, deal_id: str, as_of: date, termsheet_file: str | None = None,
                     termsheet_report: dict | None = None) -> dict:
    deal = store.get_deal(deal_id)
    chk = check_package(store, deal_id, as_of, termsheet_report)
    work = OUT / "packages" / deal_id
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    index = [f"# Submission package: {deal['borrower']['entity']} | {deal['property']['address']}",
             f"Lender: {deal.get('lender_name') or 'TBD'} | Loan type: {deal['loan_type']} | Requested: ${deal.get('amount', 0):,.0f}",
             f"Status: {'READY FOR LO REVIEW' if chk['ready'] else 'NOT READY: see gaps'} (prepared {as_of})", "", "## Contents"]
    n = 1
    if termsheet_file:
        shutil.copy(termsheet_file, work / f"{n:02d}_term_sheet.xlsx")
        index.append(f"{n:02d}. Term sheet (draft from copilot)")
        n += 1
    for f in chk["included"]:
        dst = f"{n:02d}_{f['doc_key']}{Path(f['filename']).suffix}"
        shutil.copy(DATA / "docs" / deal_id / f["filename"], work / dst)
        index.append(f"{n:02d}. {f['name']} (dated {f['doc_date']})")
        n += 1
    index += ["", "## Gaps"] + ([f"- {g}" for g in chk["gaps"]] or ["- None"])
    index += ["", "## Lender guideline flags (for LO judgment)"] + ([f"- {w}" for w in chk["warnings"]] or ["- None"])
    (work / "00_INDEX.md").write_text("\n".join(index) + "\n")
    zpath = OUT / "packages" / f"{deal_id}_submission_package.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(work.iterdir()):
            z.write(p, p.name)
    return {**chk, "zip": str(zpath), "index": "\n".join(index)}
