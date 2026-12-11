"""SQLite store for deals, drafts, items, tasks, lessons and the audit log.

In production HubSpot is the system of record for deals; this store holds the
copilot's working state (approval queue, request lists, lessons) and a synced
copy of deal data. It seeds itself from sample_data/ on first run.
"""
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .config import DATA, STATE

SCHEMA = """
CREATE TABLE IF NOT EXISTS deals (id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS drafts (
  id INTEGER PRIMARY KEY AUTOINCREMENT, deal_id TEXT, kind TEXT, risk TEXT, channel TEXT,
  recipient TEXT, subject TEXT, body TEXT, body_hash TEXT, warnings TEXT,
  status TEXT, code_hash TEXT, created_at TEXT, created_by TEXT,
  decided_at TEXT, final_body TEXT, final_hash TEXT, similarity REAL, decision_note TEXT,
  executed_at TEXT, execution_result TEXT);
CREATE TABLE IF NOT EXISTS items (
  id INTEGER PRIMARY KEY AUTOINCREMENT, deal_id TEXT, doc_key TEXT, name TEXT, source TEXT,
  status TEXT, requested_at TEXT, received_at TEXT, last_reminder_at TEXT, reminder_count INTEGER DEFAULT 0,
  UNIQUE(deal_id, doc_key));
CREATE TABLE IF NOT EXISTS tasks (
  id INTEGER PRIMARY KEY AUTOINCREMENT, deal_id TEXT, title TEXT, due TEXT, status TEXT DEFAULT 'open');
CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY AUTOINCREMENT, deal_id TEXT, created_at TEXT, text TEXT);
CREATE TABLE IF NOT EXISTS lessons (
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, month TEXT, draft_id INTEGER, before TEXT, after TEXT,
  similarity REAL, outcome TEXT, note TEXT, created_at TEXT);
-- the owner's private channel: approval codes. No MCP tool reads this table.
CREATE TABLE IF NOT EXISTS owner_messages (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, draft_id INTEGER, code TEXT, summary TEXT);
CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, actor TEXT, action TEXT, ref TEXT, detail TEXT);
"""


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, path: Path | None = None, seed: bool = True):
        STATE.mkdir(parents=True, exist_ok=True)
        self.path = path or STATE / "copilot.db"
        self.db = sqlite3.connect(self.path, timeout=30, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")  # required for Litestream replication in the pilot
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        if seed and not self.db.execute("SELECT 1 FROM deals LIMIT 1").fetchone():
            self._seed()

    # ---------- seeding ----------
    def _seed(self):
        deals = json.loads((DATA / "deals.json").read_text())
        for d in deals:
            self.save_deal(d)
        items_file = DATA / "request_items.json"
        if items_file.exists():
            for it in json.loads(items_file.read_text()):
                self.db.execute(
                    "INSERT OR IGNORE INTO items(deal_id,doc_key,name,source,status,requested_at,received_at,last_reminder_at,reminder_count)"
                    " VALUES(?,?,?,?,?,?,?,?,?)",
                    (it["deal_id"], it["doc_key"], it["name"], it["source"], it["status"], it.get("requested_at"),
                     it.get("received_at"), it.get("last_reminder_at"), it.get("reminder_count", 0)))
        hist = DATA / "draft_history.json"
        if hist.exists():
            for h in json.loads(hist.read_text()):
                self.db.execute(
                    "INSERT INTO lessons(kind,month,draft_id,before,after,similarity,outcome,note,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                    (h["kind"], h["month"], None, h.get("before", ""), h.get("after", ""), h["similarity"],
                     h["outcome"], h.get("note"), h["month"] + "-15"))
        self.db.commit()

    # ---------- deals ----------
    def save_deal(self, d: dict):
        self.db.execute("INSERT OR REPLACE INTO deals(id,data) VALUES(?,?)", (d["id"], json.dumps(d)))
        self.db.commit()

    def get_deal(self, deal_id: str) -> dict:
        r = self.db.execute("SELECT data FROM deals WHERE id=?", (deal_id,)).fetchone()
        if not r:
            raise KeyError(f"unknown deal {deal_id}")
        return json.loads(r["data"])

    def deals(self) -> list[dict]:
        return [json.loads(r["data"]) for r in self.db.execute("SELECT data FROM deals ORDER BY id")]

    # ---------- generic ----------
    def audit(self, actor, action, ref="", detail=""):
        self.db.execute("INSERT INTO audit(ts,actor,action,ref,detail) VALUES(?,?,?,?,?)",
                        (now_iso(), actor, action, str(ref), detail if isinstance(detail, str) else json.dumps(detail)))
        self.db.commit()

    def q(self, sql, params=()):
        return [dict(r) for r in self.db.execute(sql, params)]

    def x(self, sql, params=()):
        cur = self.db.execute(sql, params)
        self.db.commit()
        return cur.lastrowid
