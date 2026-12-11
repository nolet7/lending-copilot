#!/usr/bin/env python3
"""Load the demo pipeline into HubSpot (use a test / sandbox account for the pilot).

Creates the 'Lending Copilot' deal properties, the 'Private Lending (Copilot)' pipeline,
one contact per borrower and one deal per demo deal. Re-running skips deals that already exist.

    python scripts/seed_hubspot.py --dry-run         # show what would be created
    python scripts/seed_hubspot.py                   # active deals + last 30 days of funded/lost
    python scripts/seed_hubspot.py --all             # all 78 demo deals
    python scripts/seed_hubspot.py --delete          # archive every deal in the copilot pipeline
"""
import argparse
import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts.envfile import load_env  # noqa: E402

load_env()
from copilot.live import hubspot  # noqa: E402

DEMO_TODAY = date(2026, 12, 10)


def pick(deals, all_):
    if all_:
        return deals
    cutoff = DEMO_TODAY - timedelta(days=30)
    return [d for d in deals if d["stage"] not in ("funded", "lost")
            or date.fromisoformat(d["stage_history"][-1]["date"]) >= cutoff]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--delete", action="store_true")
    a = ap.parse_args()

    deals = pick(json.loads((ROOT / "sample_data" / "deals.json").read_text()), a.all)
    if a.dry_run:
        print(f"Would create {len(hubspot.PROPS)} properties, 1 pipeline with {len(hubspot.STAGES)} stages, "
              f"{len(deals)} deals and their contacts.")
        return

    info = hubspot.account_info()
    print(f"HubSpot portal {info.get('portalId')} ({info.get('accountType', '?')})")
    if info.get("accountType") == "STANDARD" and not os.environ.get("HUBSPOT_ALLOW_STANDARD"):
        print("This looks like a production portal. Seeding demo data there is blocked; use a developer test or sandbox "
              "account, or set HUBSPOT_ALLOW_STANDARD=1 if you are sure.")
        sys.exit(1)

    pipeline_id, stage_ids = hubspot.ensure_pipeline()
    if a.delete:
        recs = hubspot.list_deals(pipeline_id)
        for r in recs:
            hubspot.req("DELETE", f"/crm/v3/objects/deals/{r['id']}")
        print(f"Archived {len(recs)} deals from {hubspot.PIPELINE_LABEL}.")
        return

    print(f"Properties created: {hubspot.ensure_properties()} (existing ones skipped)")
    print(f"Pipeline {hubspot.PIPELINE_LABEL}: {pipeline_id}")
    existing = {r["properties"].get("copilot_deal_id") for r in hubspot.list_deals(pipeline_id)}
    made = 0
    for d in deals:
        if d["id"] in existing:
            continue
        cid = hubspot.upsert_contact(d["borrower"]["email"], d["borrower"]["name"], d["borrower"].get("phone", ""))
        hubspot.create_deal(hubspot.to_props(d, stage_ids, pipeline_id), cid)
        made += 1
        print(f"  + {d['id']} {d['borrower']['name']} [{d['stage']}]")
    print(f"Done: {made} deals created, {len(deals) - made} already there.")


if __name__ == "__main__":
    main()
