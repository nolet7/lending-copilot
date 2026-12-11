"""Fill the owner's Excel term sheet from a call. Never guesses.

Input: Claude's extraction, where each field is {"value": ..., "quote": "<exact words from transcript>"}.
For every field the filler checks:
  - agent_may_fill is false (pricing / credit / money) -> left blank, marked "LO TO SET"
  - value missing                            -> left blank, becomes an open question
  - quote not found in the transcript        -> left blank, marked UNVERIFIED (stops hallucinations)
  - number in value not found in the quote   -> left blank, marked UNVERIFIED
  - type doesn't parse                       -> left blank, flagged
Filled cells get a comment with the source quote. Flagged cells are highlighted.
A "Copilot Review" sheet lists every field, its status and the open questions.
"""
import re
from datetime import date
from difflib import SequenceMatcher
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import Font, PatternFill

from .config import load

FILL = {"filled": "E8F5E9", "missing": "FFF59D", "unverified": "FFCDD2", "lo_to_set": "FFE0B2", "invalid": "FFCDD2"}
STATUS_TEXT = {"filled": "From call", "missing": "MISSING: ask borrower", "unverified": "UNVERIFIED: quote not in transcript",
               "lo_to_set": "LO TO SET (pricing/credit/money)", "invalid": "INVALID format", "not_required": "n/a"}


def _words(s: str) -> list[str]:
    return re.sub(r"[^a-z0-9.$%]+", " ", s.lower()).split()


def quote_in_transcript(quote: str, transcript: str) -> bool:
    q, t = " ".join(_words(quote)), " ".join(_words(transcript))
    if not q:
        return False
    if q in t:
        return True
    m = SequenceMatcher(None, t, q, autojunk=False).find_longest_match(0, len(t), 0, len(q))
    return m.size / len(q) >= 0.85


_MULT = {"k": 1e3, "thousand": 1e3, "grand": 1e3, "m": 1e6, "mil": 1e6, "million": 1e6}


def numbers_in(text: str) -> set[float]:
    out = set()
    for num, unit in re.findall(r"(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|grand|m|mil|million)?\b", text.lower()):
        v = float(num.replace(",", ""))
        out.add(round(v * _MULT.get(unit, 1), 2))
    return out


def parse(value, typ):
    if value is None or value == "":
        return None
    if typ in ("money", "num", "pct"):
        if isinstance(value, (int, float)):
            return float(value)
        s = str(value).lower().replace("$", "").replace(",", "").strip()
        m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(k|m|thousand|million)?", s)
        if not m:
            raise ValueError(value)
        return float(m.group(1)) * _MULT.get(m.group(2) or "", 1)
    if typ == "int":
        return int(float(str(value).replace(",", "")))
    if typ == "date":
        return date.fromisoformat(str(value))
    return str(value).strip()


def evaluate(loan_type: str, extraction: dict, transcript: str) -> list[dict]:
    spec = load("termsheet_fields.json")
    results = []
    for f in spec["fields"]:
        e = extraction.get(f["key"]) or {}
        val, quote = e.get("value"), (e.get("quote") or "").strip()
        r = {**f, "proposed": val, "quote": quote, "value": None}
        if loan_type not in f["required"] and val in (None, ""):
            r["status"] = "not_required"
        elif not f["agent_may_fill"]:
            r["status"] = "lo_to_set"
            r["question"] = f"Set {f['label']} ({f['reason']}). Claude does not fill this."
            if val not in (None, ""):
                r["question"] += f" Borrower mentioned: {val!r}."
        elif val in (None, ""):
            r["status"] = "missing"
            r["question"] = f"Ask borrower: {f['label']}?"
        elif not quote or not quote_in_transcript(quote, transcript):
            r["status"] = "unverified"
            r["question"] = f"Confirm {f['label']}: Claude proposed {val!r} but couldn't find it in the call."
        else:
            try:
                parsed = parse(val, f["type"])
            except ValueError:
                r["status"], r["question"] = "invalid", f"Confirm {f['label']}: {val!r} isn't a valid {f['type']}."
            else:
                nums = numbers_in(quote)
                if f["type"] in ("money", "int", "num", "pct") and not nums:
                    r["status"] = "unverified"
                    r["question"] = f"Confirm {f['label']}: the number was spoken loosely (\"{quote}\"). Claude won't guess."
                elif f["type"] in ("money", "int", "num", "pct") and not any(abs(n - parsed) < 0.01 for n in nums):
                    r["status"] = "unverified"
                    r["question"] = f"Confirm {f['label']}: {val!r} doesn't match the quote \"{quote}\"."
                else:
                    r["status"], r["value"] = "filled", parsed
        results.append(r)
    return results


def fill(deal: dict, extraction: dict, transcript: str, template: Path, out_path: Path) -> dict:
    spec = load("termsheet_fields.json")
    results = evaluate(deal["loan_type"], extraction, transcript)
    wb = load_workbook(template)
    ws = wb[spec["sheet"]]
    for r in results:
        cell = ws[r["cell"]]
        if r["status"] == "filled":
            cell.value = r["value"]
            if r["type"] == "money":
                cell.number_format = '"$"#,##0'
            elif r["type"] == "date":
                cell.number_format = "yyyy-mm-dd"
            cell.comment = Comment(f"From call: \"{r['quote'][:240]}\"", "Claude")
        elif r["status"] != "not_required":
            cell.value = None
            cell.comment = Comment(f"{STATUS_TEXT[r['status']]}\n{r.get('question', '')}", "Claude")
        if r["status"] in FILL:
            cell.fill = PatternFill("solid", fgColor=FILL[r["status"]])

    if "Copilot Review" in wb.sheetnames:
        del wb["Copilot Review"]
    rv = wb.create_sheet("Copilot Review")
    rv.append([f"Term sheet review: {deal['id']} {deal['borrower']['name']}"])
    rv["A1"].font = Font(bold=True, size=13)
    rv.append(["Draft only. Pricing, credit and money fields are left for the loan officer."])
    rv.append([])
    rv.append(["Field", "Status", "Value", "Source quote / question"])
    for c in rv[4]:
        c.font = Font(bold=True)
    for r in results:
        if r["status"] == "not_required":
            continue
        rv.append([r["label"], STATUS_TEXT[r["status"]], r["value"] if r["status"] == "filled" else "",
                   r["quote"] if r["status"] == "filled" else r.get("question", "")])
        rv.cell(rv.max_row, 2).fill = PatternFill("solid", fgColor=FILL.get(r["status"], "FFFFFF"))
    for col, w in zip("ABCD", (30, 34, 16, 90)):
        rv.column_dimensions[col].width = w
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)

    counts = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    questions = [r["question"] for r in results if r.get("question") and r["status"] in ("missing", "unverified", "invalid")]
    lo = [r["label"] for r in results if r["status"] == "lo_to_set"]
    return {"file": str(out_path), "counts": counts, "open_questions": questions, "lo_to_set": lo,
            "fields": {r["key"]: r["value"] for r in results if r["status"] == "filled"}}
