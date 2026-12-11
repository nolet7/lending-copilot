"""Daily voice brief, weekly funnel scoreboard, CRM required-field checks."""
import html
from datetime import date, datetime, timedelta

from . import learning
from .approvals import list_drafts
from .config import OUT, SETTINGS, load
from .requests import outstanding
from .store import Store

STAGE_LABEL = {"new_lead": "New lead", "contacted": "Contacted", "call_done": "Call done", "term_sheet_sent": "Term sheet sent",
               "docs_collecting": "Collecting docs", "lender_review": "Lender review", "approved": "Approved",
               "closing": "Closing", "funded": "Funded", "lost": "Lost"}
FUNNEL = ["new_lead", "call_done", "term_sheet_sent", "lender_review", "approved", "funded"]


def _d(s):
    return date.fromisoformat(s[:10]) if s else None


def spoken_money(v: float) -> str:
    if v >= 1e6:
        return f"{v / 1e6:.2f}".rstrip("0").rstrip(".") + " million dollars"
    return f"{round(v / 1e3)} thousand dollars"


# ---------------- daily brief ----------------
def daily_brief(store: Store, as_of: date) -> dict:
    deals = [d for d in store.deals() if d["stage"] not in ("funded", "lost")]
    calls = []
    for d in deals:
        score, why = 0, []
        nxt = d.get("next_step") or {}
        if d["stage"] == "new_lead":
            age_h = (datetime.combine(as_of, datetime.min.time()) - datetime.fromisoformat(d["created"])).total_seconds() / 3600
            if age_h > SETTINGS["lead_response_sla_hours"]:
                score += 6
                why.append("new lead not contacted yet")
        if nxt.get("due") and _d(nxt["due"]) <= as_of:
            late = (as_of - _d(nxt["due"])).days
            score += 3 + 2 * late
            why.append(f"{nxt['title']} {'due today' if late == 0 else f'overdue {late} day' + ('s' if late > 1 else '')}")
        if d.get("closedate") and 0 <= (_d(d["closedate"]) - as_of).days <= 7:
            score += 4
            why.append(f"closing {d['closedate']}")
        if score:
            score += (d.get("amount") or 0) / 250_000
            calls.append({"deal_id": d["id"], "name": d["borrower"]["name"], "phone": d["borrower"].get("phone"),
                          "stage": STAGE_LABEL[d["stage"]], "amount": d.get("amount"), "why": why, "score": round(score, 1)})
    calls.sort(key=lambda c: -c["score"])
    overdue_items = [i for i in outstanding(store, as_of) if i["days_outstanding"] >= 5 and i["source"] == "borrower"]
    pending = list_drafts(store, "pending")
    closings = sorted([d for d in deals if d.get("closedate") and 0 <= (_d(d["closedate"]) - as_of).days <= 7],
                      key=lambda d: d["closedate"])
    by_deal = {}
    for i in overdue_items:
        by_deal.setdefault(i["deal_id"], []).append(i)

    # voice script: short sentences, no tables, money spoken
    first = SETTINGS["owner_name"].split()[0]
    day = f"{as_of:%A, %B} {as_of.day}"
    lines = [f"Good morning {first}. Here's your brief for {day}.",
             f"You have {len(deals)} active deals, {len(calls)} calls to make, and {len(pending)} drafts waiting for your approval."]
    if calls:
        lines.append("Who to call, in order.")
        for i, c in enumerate(calls[:5], 1):
            amt = f", {spoken_money(c['amount'])}" if c.get("amount") else ""
            lines.append(f"{i}. {c['name']}{amt}. {'; '.join(c['why']).capitalize()}.")
    if by_deal:
        lines.append("Overdue documents.")
        names = {d['id']: d['borrower']['name'] for d in deals}
        for deal_id, its in list(by_deal.items())[:4]:
            oldest = max(i["days_outstanding"] for i in its)
            lines.append(f"{names.get(deal_id, deal_id)} owes {len(its)} item{'s' if len(its) > 1 else ''}, oldest {oldest} days.")
    if closings:
        lines.append("Closings this week: " + ", ".join(f"{d['borrower']['name']} on {_d(d['closedate']).strftime('%A')}" for d in closings) + ".")
    if pending:
        lines.append(f"Say 'read my drafts' to review the {len(pending)} pending approvals.")
    script = " ".join(lines)
    return {"as_of": as_of.isoformat(), "calls": calls, "overdue_items": overdue_items, "closings": [d["id"] for d in closings],
            "pending_drafts": len(pending), "voice_script": script, "spoken_seconds_est": round(len(script.split()) / 2.5)}


# ---------------- weekly scoreboard ----------------
def _reached(d, stage, start, end):
    return any(h["stage"] == stage and start <= _d(h["date"]) <= end for h in d.get("stage_history", []))


def weekly_scoreboard(store: Store, week_end: date) -> dict:
    deals = store.deals()
    start, prev_start, prev_end = week_end - timedelta(days=6), week_end - timedelta(days=13), week_end - timedelta(days=7)
    metrics = {}
    for label, stage in [("New leads", "new_lead"), ("Calls held", "call_done"), ("Term sheets sent", "term_sheet_sent"),
                         ("Submitted to lender", "lender_review"), ("Lender approvals", "approved"), ("Funded", "funded")]:
        metrics[label] = {"this_week": sum(_reached(d, stage, start, week_end) for d in deals),
                          "last_week": sum(_reached(d, stage, prev_start, prev_end) for d in deals)}
    funded_vol = sum(d.get("funded_amount") or 0 for d in deals if _reached(d, "funded", start, week_end))

    # 90-day cohort funnel: of leads created in the window, how many reached each stage (ever)
    cohort = [d for d in deals if _d(d["created"]) >= week_end - timedelta(days=90)]
    funnel = []
    for st in FUNNEL:
        n = sum(any(h["stage"] == st for h in d.get("stage_history", [])) for d in cohort)
        funnel.append({"stage": STAGE_LABEL[st], "count": n})
    for i, f in enumerate(funnel):
        f["pct_of_leads"] = round(100 * f["count"] / max(funnel[0]["count"], 1), 1)
        f["step_conversion"] = round(100 * f["count"] / max(funnel[i - 1]["count"], 1), 1) if i else 100.0

    def days_between(d, a, b):
        da = next((_d(h["date"]) for h in d["stage_history"] if h["stage"] == a), None)
        db = next((_d(h["date"]) for h in d["stage_history"] if h["stage"] == b), None)
        return (db - da).days if da and db else None
    speeds = [x for x in (days_between(d, "new_lead", "term_sheet_sent") for d in cohort) if x is not None]
    lost = [d.get("lost_reason", "unknown") for d in cohort if d["stage"] == "lost"]
    trend = learning.improvement_report(store)["trend"]

    sb = {"week": f"{start} to {week_end}", "metrics": metrics, "funded_volume": funded_vol, "funnel_90d": funnel,
          "avg_days_lead_to_term_sheet": round(sum(speeds) / len(speeds), 1) if speeds else None,
          "lost_reasons": {r: lost.count(r) for r in set(lost)}, "copilot_learning_trend": trend}
    sb["slack_markdown"] = _scoreboard_md(sb)
    sb["html"] = _scoreboard_html(sb, week_end)
    return sb


def _arrow(a, b):
    return "▲" if a > b else ("▼" if a < b else "•")


def _scoreboard_md(sb):
    lines = [f"*Weekly scoreboard: {sb['week']}*", "```"]
    for k, v in sb["metrics"].items():
        lines.append(f"{k:<22}{v['this_week']:>3}  {_arrow(v['this_week'], v['last_week'])} last wk {v['last_week']}")
    lines.append(f"{'Funded volume':<22}${sb['funded_volume']:,.0f}")
    lines += ["```", "*90-day funnel*"]
    lines += [f"• {f['stage']}: {f['count']} ({f['pct_of_leads']}% of leads, {f['step_conversion']}% from prior step)" for f in sb["funnel_90d"]]
    if sb["avg_days_lead_to_term_sheet"] is not None:
        lines.append(f"Avg days from lead to term sheet: *{sb['avg_days_lead_to_term_sheet']}*")
    if sb["copilot_learning_trend"]:
        t = sb["copilot_learning_trend"]
        lines.append("Copilot drafts approved with no edits: " + " → ".join(f"{x['month']}: {x['approved_unedited_pct']}%" for x in t[-3:]))
    return "\n".join(lines)


def _scoreboard_html(sb, week_end):
    mx = max(f["count"] for f in sb["funnel_90d"]) or 1
    bars = "".join(
        f"<div class='row'><div class='lbl'>{html.escape(f['stage'])}</div><div class='track'><div class='fill' style='width:{100 * f['count'] / mx:.0f}%'></div></div>"
        f"<div class='num'>{f['count']} <small>({f['step_conversion']:.0f}%)</small></div></div>" for f in sb["funnel_90d"])
    tiles = "".join(
        f"<div class='tile'><div class='k'>{html.escape(k)}</div><div class='v'>{v['this_week']}</div>"
        f"<div class='d {('up' if v['this_week'] > v['last_week'] else 'dn' if v['this_week'] < v['last_week'] else '')}'>{_arrow(v['this_week'], v['last_week'])} {v['last_week']} last week</div></div>"
        for k, v in sb["metrics"].items())
    trend = "".join(f"<div class='row'><div class='lbl'>{t['month']}</div><div class='track'><div class='fill alt' style='width:{t['approved_unedited_pct']}%'></div></div>"
                    f"<div class='num'>{t['approved_unedited_pct']}%</div></div>" for t in sb["copilot_learning_trend"])
    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Weekly scoreboard</title><style>
body{{font-family:system-ui,-apple-system,Segoe UI,sans-serif;background:#f5f6f8;color:#1b2330;margin:0}} main{{max-width:960px;margin:auto;padding:24px}}
h1{{font-size:22px;margin:0}} .sub{{color:#5b6573;margin:4px 0 18px}} .tiles{{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px}}
.tile,.card{{background:#fff;border-radius:12px;padding:16px;box-shadow:0 1px 3px #0001}} .k{{font-size:12px;color:#5b6573;text-transform:uppercase;letter-spacing:.04em}}
.v{{font-size:30px;font-weight:650;font-variant-numeric:tabular-nums}} .d{{font-size:12px;color:#5b6573}} .d.up{{color:#1e8e3e}} .d.dn{{color:#c5221f}}
.card{{margin-top:16px}} .row{{display:grid;grid-template-columns:150px 1fr 90px;align-items:center;gap:10px;margin:8px 0}}
.track{{background:#eef0f3;border-radius:4px;height:14px}} .fill{{background:#1a73e8;height:14px;border-radius:4px}} .fill.alt{{background:#188038}}
.num{{font-variant-numeric:tabular-nums}} small{{color:#5b6573}}
</style></head><body><main><h1>Weekly scoreboard</h1><div class="sub">{sb['week']} · Funded volume ${sb['funded_volume']:,.0f} · Avg {sb['avg_days_lead_to_term_sheet']} days lead → term sheet</div>
<div class="tiles">{tiles}</div>
<div class="card"><h2>90-day funnel <small>(step conversion)</small></h2>{bars}</div>
<div class="card"><h2>Copilot learning: drafts approved with no edits</h2>{trend}</div>
</main></body></html>"""
    p = OUT / "scoreboards" / f"scoreboard_{week_end}.html"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(page)
    return str(p)


# ---------------- CRM required fields ----------------
def crm_field_check(store: Store) -> list[dict]:
    cfg = load("crm_required_fields.json")
    order = cfg["stage_order"]
    out = []
    for d in store.deals():
        if d["stage"] not in order:
            continue
        needed = [p for st in order[: order.index(d["stage"]) + 1] for p in cfg["required"][st]]
        missing = [p for p in needed if d.get("crm", {}).get(p) in (None, "")]
        if missing:
            out.append({"deal_id": d["id"], "borrower": d["borrower"]["name"], "stage": STAGE_LABEL[d["stage"]], "missing": missing})
    return out
