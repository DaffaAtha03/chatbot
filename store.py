"""Metadata Assistant: audit (append-only), feedback, pertanyaan tak terjawab."""
import re, sqlite3, time
from contextlib import closing
from datetime import datetime, timezone
from config import STATE

DB = STATE / "assistant.db"

def _conn():
    c = sqlite3.connect(DB, timeout=5)
    c.row_factory = sqlite3.Row
    return c

def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def init():
    with closing(_conn()) as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, ts TEXT, user TEXT, app_id TEXT, action TEXT, resource TEXT, decision TEXT, trace_id TEXT);
        CREATE TABLE IF NOT EXISTS feedback(id INTEGER PRIMARY KEY, ts TEXT, user TEXT, app_id TEXT, message_id TEXT, rating INTEGER, comment TEXT);
        CREATE TABLE IF NOT EXISTS unanswered(id INTEGER PRIMARY KEY, ts TEXT, app_id TEXT, text TEXT);
        CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit BEGIN SELECT RAISE(ABORT, 'audit bersifat append-only'); END;
        CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit BEGIN SELECT RAISE(ABORT, 'audit bersifat append-only'); END;
        """)
        c.commit()

def _exec(sql, args=()):
    with closing(_conn()) as c:
        c.execute(sql, args)
        c.commit()

def audit(user, app_id, action, resource="", decision="allow", trace_id=""):
    _exec("INSERT INTO audit(ts,user,app_id,action,resource,decision,trace_id) VALUES (?,?,?,?,?,?,?)",
          (_now(), user, app_id, action, resource[:300], decision, trace_id[:60]))

def add_feedback(user, app_id, message_id, rating, comment):
    _exec("INSERT INTO feedback(ts,user,app_id,message_id,rating,comment) VALUES (?,?,?,?,?,?)",
          (_now(), user, app_id, message_id[:40], rating, (comment or "")[:300]))

def log_unanswered(app_id, text):
    text = re.sub(r"\d{4,}", "#", text)  # masking angka panjang
    text = re.sub(r"\S+@\S+", "<email>", text)[:200]
    _exec("INSERT INTO unanswered(ts,app_id,text) VALUES (?,?,?)", (_now(), app_id, text))

def summary():
    with closing(_conn()) as c:
        q = lambda s, a=(): [dict(r) for r in c.execute(s, a)]
        return {
            "audit_counts": {r["action"]: r["n"] for r in q("SELECT action, COUNT(*) n FROM audit GROUP BY action ORDER BY n DESC")},
            "denied": q("SELECT COUNT(*) n FROM audit WHERE decision='deny'")[0]["n"],
            "feedback": {"up": q("SELECT COUNT(*) n FROM feedback WHERE rating>0")[0]["n"],
                         "down": q("SELECT COUNT(*) n FROM feedback WHERE rating<0")[0]["n"]},
            "unanswered": q("SELECT lower(text) text, COUNT(*) n FROM unanswered GROUP BY lower(text) ORDER BY n DESC, id DESC LIMIT 15"),
            "recent_audit": q("SELECT ts,user,app_id,action,resource,decision FROM audit ORDER BY id DESC LIMIT 25"),
            "recent_feedback": q("SELECT ts,app_id,rating,comment FROM feedback WHERE comment!='' ORDER BY id DESC LIMIT 10"),
        }
