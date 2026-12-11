"""How the copilot gets better every month.

Every approval, edit or rejection becomes a lesson. Before drafting, Claude calls
get_lessons(kind) and sees the owner's recent edits and rejection reasons, plus the approved playbook.
Once a month Claude proposes playbook rules. Those are drafts too (kind=playbook_update),
so the agent cannot change its own behavior without approval.

Progress metric: share of drafts approved with no edits, and average similarity
between Claude's draft and what was approved, by month.
"""
from collections import defaultdict

from .config import CONFIG
from .store import Store, now_iso


def record(store: Store, kind, draft_id, before, after, similarity, outcome, note=None):
    store.x("INSERT INTO lessons(kind,month,draft_id,before,after,similarity,outcome,note,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (kind, now_iso()[:7], draft_id, before, after, similarity, outcome, note, now_iso()))


def playbook(kind: str) -> str:
    p = CONFIG / "playbook" / f"{kind}.md"
    return p.read_text() if p.exists() else ""


def get_lessons(store: Store, kind: str, limit: int = 5) -> dict:
    edits = store.q("SELECT before, after, similarity, note, month FROM lessons WHERE kind=? AND outcome='approved' AND similarity<0.98 "
                    "AND after!='' ORDER BY id DESC LIMIT ?", (kind, limit))
    rejects = store.q("SELECT note, month FROM lessons WHERE kind=? AND outcome='rejected' ORDER BY id DESC LIMIT ?", (kind, limit))
    return {"kind": kind, "playbook": playbook(kind), "recent_edits": edits, "recent_rejections": rejects,
            "instruction": "Apply the playbook rules. Write the way the owner edits: compare each before/after pair."}


def improvement_report(store: Store) -> dict:
    rows = store.q("SELECT kind, month, similarity, outcome FROM lessons ORDER BY month")
    agg = defaultdict(lambda: {"n": 0, "unedited": 0, "rejected": 0, "sim_sum": 0.0})
    for r in rows:
        a = agg[(r["month"], r["kind"])]
        a["n"] += 1
        if r["outcome"] == "rejected":
            a["rejected"] += 1
        else:
            a["sim_sum"] += r["similarity"]
            if r["similarity"] >= 0.98:
                a["unedited"] += 1
    out = []
    for (month, kind), a in sorted(agg.items()):
        approved = a["n"] - a["rejected"]
        out.append({"month": month, "kind": kind, "drafts": a["n"],
                    "approved_unedited_pct": round(100 * a["unedited"] / a["n"], 1),
                    "rejected_pct": round(100 * a["rejected"] / a["n"], 1),
                    "avg_similarity": round(a["sim_sum"] / approved, 3) if approved else None})
    by_month = defaultdict(lambda: [0, 0])
    for r in out:
        by_month[r["month"]][0] += r["drafts"]
        by_month[r["month"]][1] += round(r["drafts"] * r["approved_unedited_pct"] / 100)
    trend = [{"month": m, "drafts": n, "approved_unedited_pct": round(100 * u / n, 1)} for m, (n, u) in sorted(by_month.items())]
    return {"by_kind": out, "trend": trend}


def apply_playbook_update(kind: str, rule: str, approved_on: str):
    """Called only by the executor after a playbook_update draft is approved."""
    p = CONFIG / "playbook" / f"{kind}.md"
    with open(p, "a") as f:
        f.write(f"- {rule.strip()} (approved {approved_on})\n")
