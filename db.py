"""CivicResolve AI — database layer (SQLite)."""
import json
import os
import sqlite3
from datetime import datetime, timezone, timedelta

from flask import g

DB_PATH = os.path.join(os.path.dirname(__file__), "civicresolve.db")

STATUSES = (
    "submitted", "triaged", "assigned", "in_progress",
    "pending_approval", "resolved", "closed", "reopened", "rejected",
)
ACTIVE_STATUSES = ("submitted", "triaged", "assigned", "in_progress", "pending_approval", "reopened")
URGENCIES = ("low", "medium", "high", "critical")
ROLES = ("citizen", "officer", "dept_admin", "senior_leader", "super_admin")

# Legal status transitions: role -> {from: [to, ...]}
TRANSITIONS = {
    "officer": {
        "assigned": ["in_progress"],
        "reopened": ["in_progress"],
        "in_progress": ["pending_approval"],
    },
    "dept_admin": {
        "pending_approval": ["resolved", "in_progress"],  # approve / reject
        "submitted": ["rejected"],
        "triaged": ["rejected"],
        "resolved": ["closed"],
    },
    "citizen": {
        "resolved": ["reopened", "closed"],
    },
    "super_admin": {s: [t for t in STATUSES if t != s] for s in STATUSES},
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'citizen',
    department_id INTEGER REFERENCES departments(id),
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS departments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    code TEXT UNIQUE NOT NULL
);
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    department_id INTEGER NOT NULL REFERENCES departments(id),
    default_sla_hours INTEGER NOT NULL DEFAULT 72,
    requires_photo_proof INTEGER NOT NULL DEFAULT 0,
    keywords TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS cases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_number TEXT UNIQUE NOT NULL,
    citizen_id INTEGER REFERENCES users(id),
    is_anonymous INTEGER NOT NULL DEFAULT 0,
    access_code_hash TEXT,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    category_id INTEGER REFERENCES categories(id),
    department_id INTEGER REFERENCES departments(id),
    urgency TEXT NOT NULL DEFAULT 'medium',
    status TEXT NOT NULL DEFAULT 'submitted',
    lat REAL, lng REAL,
    address_text TEXT DEFAULT '',
    ward TEXT DEFAULT '',
    assigned_officer_id INTEGER REFERENCES users(id),
    sla_due_at TEXT,
    resolved_at TEXT,
    closed_at TEXT,
    reopen_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS case_updates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id INTEGER NOT NULL REFERENCES cases(id),
    author_id INTEGER REFERENCES users(id),
    author_role TEXT NOT NULL DEFAULT 'system',
    update_type TEXT NOT NULL,
    old_status TEXT, new_status TEXT,
    body TEXT NOT NULL DEFAULT '',
    visibility TEXT NOT NULL DEFAULT 'public',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS attachments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id INTEGER NOT NULL REFERENCES cases(id),
    update_id INTEGER REFERENCES case_updates(id),
    uploaded_by INTEGER REFERENCES users(id),
    filename TEXT NOT NULL,
    original_name TEXT NOT NULL DEFAULT '',
    is_resolution_proof INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS escalations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id INTEGER NOT NULL REFERENCES cases(id),
    level INTEGER NOT NULL DEFAULT 1,
    triggered_by TEXT NOT NULL,
    triggered_by_user INTEGER REFERENCES users(id),
    reason TEXT NOT NULL DEFAULT '',
    directive TEXT,
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id INTEGER NOT NULL REFERENCES cases(id),
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ai_analysis (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id INTEGER REFERENCES cases(id),
    analysis_type TEXT NOT NULL,
    model TEXT NOT NULL DEFAULT 'mock',
    output_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS risk_flags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id INTEGER REFERENCES cases(id),
    flag_type TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'medium',
    evidence TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recipient_id INTEGER NOT NULL REFERENCES users(id),
    case_id INTEGER REFERENCES cases(id),
    message TEXT NOT NULL,
    read_at TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_id INTEGER,
    actor_role TEXT NOT NULL DEFAULT 'system',
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id INTEGER,
    before_json TEXT,
    after_json TEXT,
    created_at TEXT NOT NULL
);
"""


# Timestamps are stored as UTC in SQLite's own text format ("YYYY-MM-DD HH:MM:SS")
# so SQL comparisons against datetime('now') work correctly.
TS_FMT = "%Y-%m-%d %H:%M:%S"


def now_iso():
    return datetime.now(timezone.utc).strftime(TS_FMT)


def hours_from_now_iso(hours):
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).strftime(TS_FMT)


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(e=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(conn=None):
    own = conn is None
    if own:
        conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA)
    if own:
        conn.commit()
        conn.close()


def next_case_number(db):
    year = datetime.now(timezone.utc).year
    n = db.execute("SELECT COUNT(*) FROM cases").fetchone()[0] + 1
    return f"CR-{year}-{n:06d}"


def audit(db, actor_id, actor_role, action, entity_type, entity_id, before=None, after=None):
    db.execute(
        "INSERT INTO audit_logs (actor_id, actor_role, action, entity_type, entity_id,"
        " before_json, after_json, created_at) VALUES (?,?,?,?,?,?,?,?)",
        (actor_id, actor_role, action, entity_type, entity_id,
         json.dumps(before) if before is not None else None,
         json.dumps(after) if after is not None else None, now_iso()),
    )


def add_update(db, case_id, author_id, author_role, update_type, body="",
               old_status=None, new_status=None, visibility="public"):
    cur = db.execute(
        "INSERT INTO case_updates (case_id, author_id, author_role, update_type,"
        " old_status, new_status, body, visibility, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
        (case_id, author_id, author_role, update_type, old_status, new_status,
         body, visibility, now_iso()),
    )
    return cur.lastrowid


def notify(db, recipient_id, case_id, message):
    if recipient_id:
        db.execute(
            "INSERT INTO notifications (recipient_id, case_id, message, created_at) VALUES (?,?,?,?)",
            (recipient_id, case_id, message, now_iso()),
        )


def set_status(db, case, new_status, actor_id, actor_role, body=""):
    """Single gatekeeper for status changes. Raises ValueError on illegal transitions."""
    old = case["status"]
    allowed = TRANSITIONS.get(actor_role, {}).get(old, [])
    if actor_role != "system" and new_status not in allowed:
        raise ValueError(f"{actor_role} cannot move a case from '{old}' to '{new_status}'.")
    extra, params = "", {"st": new_status, "id": case["id"]}
    if new_status == "resolved":
        extra, params["ts"] = ", resolved_at = :ts", now_iso()
    elif new_status == "closed":
        extra, params["ts"] = ", closed_at = :ts", now_iso()
    elif new_status == "reopened":
        extra = ", reopen_count = reopen_count + 1"
    db.execute(f"UPDATE cases SET status = :st{extra} WHERE id = :id", params)
    add_update(db, case["id"], actor_id, actor_role, "status_change",
               body=body, old_status=old, new_status=new_status)
    audit(db, actor_id, actor_role, "case.status_change", "case", case["id"],
          before={"status": old}, after={"status": new_status, "note": body})


def check_sla(db):
    """Auto-escalate active cases past their SLA deadline (called on dashboard loads)."""
    rows = db.execute(
        """SELECT c.* FROM cases c
           WHERE c.status IN ('assigned','in_progress','reopened','triaged')
             AND c.sla_due_at IS NOT NULL AND c.sla_due_at < ?
             AND NOT EXISTS (SELECT 1 FROM escalations e
                             WHERE e.case_id = c.id AND e.triggered_by='auto_sla' AND e.status='open')""",
        (now_iso(),),
    ).fetchall()
    for c in rows:
        db.execute(
            "INSERT INTO escalations (case_id, level, triggered_by, reason, created_at)"
            " VALUES (?,?,?,?,?)",
            (c["id"], 1, "auto_sla", "SLA deadline breached", now_iso()),
        )
        if c["urgency"] != "critical":
            bump = URGENCIES[min(URGENCIES.index(c["urgency"]) + 1, 3)]
            db.execute("UPDATE cases SET urgency=? WHERE id=?", (bump, c["id"]))
        add_update(db, c["id"], None, "system", "escalation",
                   body="SLA deadline breached — case auto-escalated to department admin.")
        audit(db, None, "system", "case.auto_escalated", "case", c["id"],
              after={"reason": "sla_breach"})
        admins = db.execute(
            "SELECT id FROM users WHERE role='dept_admin' AND department_id=? AND is_active=1",
            (c["department_id"],),
        ).fetchall()
        for a in admins:
            notify(db, a["id"], c["id"], f"SLA breached on {c['case_number']}: {c['title']}")
    if rows:
        db.commit()
    return len(rows)
