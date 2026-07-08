"""CivicResolve AI — Flask application (citizen + public routes, auth, shared helpers)."""
import functools
import json
import os
import secrets
import uuid
from datetime import datetime, timezone

from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   send_from_directory, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

import db as dbm
from ai import run_triage
from db import (add_update, audit, get_db, notify, now_iso, set_status)

UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "uploads")
ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp"}

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "civicresolve-dev-key")
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024
app.teardown_appcontext(dbm.close_db)
os.makedirs(UPLOAD_DIR, exist_ok=True)


# ---------- helpers ----------

def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    if "user" not in g:
        g.user = get_db().execute(
            "SELECT * FROM users WHERE id=? AND is_active=1", (uid,)).fetchone()
    return g.user


def role_required(*roles):
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*a, **kw):
            u = current_user()
            if u is None:
                return redirect(url_for("auth", next=request.path))
            if roles and u["role"] not in roles:
                abort(403)
            return fn(*a, **kw)
        return wrapper
    return deco


def require(*roles):
    """Imperative guard for blueprint routes: returns a redirect/abort or None."""
    u = current_user()
    if u is None:
        return redirect(url_for("auth", next=request.path))
    if roles and u["role"] not in roles:
        abort(403)
    return None


def can_view_case(user, case):
    if user is None:
        return False
    r = user["role"]
    if r in ("senior_leader", "super_admin"):
        return True
    if r == "citizen":
        return case["citizen_id"] == user["id"]
    if r == "dept_admin":
        return case["department_id"] == user["department_id"]
    if r == "officer":
        return case["assigned_officer_id"] == user["id"]
    return False


def save_photos(files, case_id, update_id, user_id, is_proof=False):
    db = get_db()
    saved = 0
    for f in files:
        if not f or not f.filename:
            continue
        ext = os.path.splitext(f.filename)[1].lower()
        if ext not in ALLOWED_EXT:
            continue
        name = f"{uuid.uuid4().hex}{ext}"
        f.save(os.path.join(UPLOAD_DIR, name))
        db.execute(
            "INSERT INTO attachments (case_id, update_id, uploaded_by, filename,"
            " original_name, is_resolution_proof, created_at) VALUES (?,?,?,?,?,?,?)",
            (case_id, update_id, user_id, name, secure_filename(f.filename),
             1 if is_proof else 0, now_iso()),
        )
        saved += 1
    return saved


def home_for(user):
    return {"citizen": "citizen_dashboard", "officer": "staff.officer_dashboard",
            "dept_admin": "staff.admin_dashboard", "senior_leader": "staff.command_center",
            "super_admin": "staff.system_admin"}.get(user["role"], "index")


# ---------- template filters / context ----------

@app.template_filter("dt")
def fmt_dt(value):
    if not value:
        return "—"
    try:
        return datetime.fromisoformat(value).strftime("%d %b %Y, %H:%M")
    except ValueError:
        return value


@app.template_filter("fromjson")
def from_json(value):
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return {}


@app.template_filter("timeleft")
def timeleft(due):
    if not due:
        return ""
    delta = datetime.fromisoformat(due) - datetime.now(timezone.utc).replace(tzinfo=None)
    hrs = delta.total_seconds() / 3600
    if hrs < 0:
        return f"overdue by {abs(hrs):.0f}h"
    if hrs < 48:
        return f"{hrs:.0f}h left"
    return f"{hrs/24:.0f}d left"


@app.context_processor
def inject_globals():
    u = current_user()
    unread = 0
    if u:
        unread = get_db().execute(
            "SELECT COUNT(*) FROM notifications WHERE recipient_id=? AND read_at IS NULL",
            (u["id"],)).fetchone()[0]
    return {"user": u, "unread_count": unread, "URGENCIES": dbm.URGENCIES}


# ---------- auth ----------

@app.route("/auth", methods=["GET", "POST"])
def auth():
    if request.method == "POST":
        db = get_db()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if request.form.get("mode") == "register":
            name = request.form.get("full_name", "").strip()
            if not (email and password and name):
                flash("All fields are required.", "error")
                return render_template("auth.html")
            if db.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
                flash("An account with this email already exists.", "error")
                return render_template("auth.html")
            cur = db.execute(
                "INSERT INTO users (email, password_hash, full_name, role, created_at)"
                " VALUES (?,?,?,'citizen',?)",
                (email, generate_password_hash(password), name, now_iso()))
            audit(db, cur.lastrowid, "citizen", "user.registered", "user", cur.lastrowid)
            db.commit()
            session["user_id"] = cur.lastrowid
            flash("Welcome to CivicResolve AI!", "success")
            return redirect(url_for("citizen_dashboard"))
        u = db.execute("SELECT * FROM users WHERE email=? AND is_active=1", (email,)).fetchone()
        if u and check_password_hash(u["password_hash"], password):
            session["user_id"] = u["id"]
            return redirect(request.args.get("next") or url_for(home_for(u)))
        flash("Invalid email or password.", "error")
    return render_template("auth.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


# ---------- public ----------

@app.route("/")
def index():
    db = get_db()
    s = db.execute(
        """SELECT COUNT(*) total, SUM(status IN ('resolved','closed')) resolved FROM cases"""
    ).fetchone()
    return render_template("index.html", total=s["total"] or 0, resolved=s["resolved"] or 0)


@app.route("/public")
def public_dashboard():
    db = get_db()
    s = db.execute(
        """SELECT COUNT(*) total,
                  SUM(status IN ('resolved','closed')) resolved,
                  SUM(status NOT IN ('resolved','closed','rejected')) pending
           FROM cases"""
    ).fetchone()
    avg_days = db.execute(
        """SELECT ROUND(AVG(julianday(resolved_at) - julianday(created_at)), 1)
           FROM cases WHERE resolved_at IS NOT NULL"""
    ).fetchone()[0]
    board = db.execute(
        """SELECT d.name, COUNT(c.id) total,
                  COALESCE(SUM(c.status IN ('resolved','closed')),0) resolved,
                  COALESCE(SUM(c.sla_due_at < datetime('now')
                       AND c.status NOT IN ('resolved','closed','rejected')),0) overdue,
                  ROUND(AVG(f.rating),1) rating
           FROM departments d
           LEFT JOIN cases c ON c.department_id = d.id
           LEFT JOIN feedback f ON f.case_id = c.id
           GROUP BY d.id ORDER BY resolved DESC"""
    ).fetchall()
    trend = db.execute(
        """SELECT strftime('%Y-%m', created_at) month, COUNT(*) submitted,
                  SUM(status IN ('resolved','closed')) resolved
           FROM cases GROUP BY month ORDER BY month DESC LIMIT 6"""
    ).fetchall()
    return render_template("public.html", s=s, avg_days=avg_days, board=board,
                           trend=list(reversed(trend)))


@app.route("/track", methods=["GET", "POST"])
def track():
    result, updates = None, []
    if request.method == "POST":
        db = get_db()
        num = request.form.get("case_number", "").strip().upper()
        case = db.execute("SELECT * FROM cases WHERE case_number=?", (num,)).fetchone()
        if case is None:
            flash("No case found with that number.", "error")
        elif case["is_anonymous"]:
            code = request.form.get("access_code", "").strip()
            if code and check_password_hash(case["access_code_hash"], code):
                result = case
            else:
                flash("This is an anonymous case — enter the correct access code.", "error")
        else:
            result = case
        if result:
            updates = db.execute(
                "SELECT * FROM case_updates WHERE case_id=? AND visibility='public'"
                " ORDER BY created_at", (result["id"],)).fetchall()
    return render_template("track.html", case=result, updates=updates)


@app.route("/anonymous-report", methods=["GET", "POST"])
def anonymous_report():
    db = get_db()
    if request.method == "POST":
        description = request.form.get("description", "").strip()
        if len(description) < 20:
            flash("Please describe the incident in at least 20 characters.", "error")
            return render_template("anonymous.html")
        code = f"{secrets.token_hex(2).upper()}-{secrets.token_hex(3).upper()}-{secrets.token_hex(1).upper()}"
        cat = db.execute("SELECT * FROM categories WHERE name='Corruption / Bribery'").fetchone()
        cur = db.execute(
            """INSERT INTO cases (case_number, citizen_id, is_anonymous, access_code_hash,
               title, description, category_id, department_id, urgency, status,
               address_text, ward, created_at)
               VALUES (?,NULL,1,?,?,?,?,?, 'high','submitted',?,?,?)""",
            (dbm.next_case_number(db), generate_password_hash(code),
             "Anonymous corruption report", description, cat["id"], cat["department_id"],
             request.form.get("address_text", ""), request.form.get("ward", ""), now_iso()))
        case_id = cur.lastrowid
        add_update(db, case_id, None, "system", "status_change",
                   body="Anonymous report received. Reporter identity is not stored.",
                   old_status=None, new_status="submitted")
        case = db.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
        run_triage(db, case)
        audit(db, None, "system", "case.anonymous_created", "case", case_id)
        db.commit()
        case = db.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
        return render_template("anonymous.html", done=case, access_code=code)
    return render_template("anonymous.html")


# ---------- citizen ----------

@app.route("/app")
@role_required("citizen")
def citizen_dashboard():
    db = get_db()
    dbm.check_sla(db)
    status = request.args.get("status", "")
    q = """SELECT c.*, cat.name category_name FROM cases c
           LEFT JOIN categories cat ON cat.id = c.category_id
           WHERE c.citizen_id = ?"""
    args = [g.user["id"]]
    if status:
        q += " AND c.status = ?"
        args.append(status)
    cases = db.execute(q + " ORDER BY c.created_at DESC", args).fetchall()
    return render_template("citizen_dashboard.html", cases=cases, status=status)


@app.route("/app/submit", methods=["GET", "POST"])
@role_required("citizen")
def submit_case():
    db = get_db()
    categories = db.execute("SELECT * FROM categories WHERE name != 'Unclassified' ORDER BY name").fetchall()
    if request.method == "POST":
        title = request.form.get("title", "").strip()[:120]
        description = request.form.get("description", "").strip()
        if not title or len(description) < 10:
            flash("Please provide a title and a description (at least 10 characters).", "error")
            return render_template("submit.html", categories=categories)
        cat_id = request.form.get("category_id") or None
        lat = request.form.get("lat") or None
        lng = request.form.get("lng") or None
        cur = db.execute(
            """INSERT INTO cases (case_number, citizen_id, title, description, category_id,
               urgency, status, lat, lng, address_text, ward, created_at)
               VALUES (?,?,?,?,?,?,'submitted',?,?,?,?,?)""",
            (dbm.next_case_number(db), g.user["id"], title, description,
             int(cat_id) if cat_id else None, request.form.get("urgency", "medium"),
             float(lat) if lat else None, float(lng) if lng else None,
             request.form.get("address_text", "").strip(),
             request.form.get("ward", "").strip(), now_iso()))
        case_id = cur.lastrowid
        add_update(db, case_id, g.user["id"], "citizen", "status_change",
                   body="Complaint submitted.", old_status=None, new_status="submitted")
        save_photos(request.files.getlist("photos"), case_id, None, g.user["id"])
        case = db.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
        analysis = run_triage(db, case)
        audit(db, g.user["id"], "citizen", "case.created", "case", case_id)
        # notify the department admins
        case = db.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
        for a in db.execute("SELECT id FROM users WHERE role='dept_admin' AND department_id=?",
                            (case["department_id"],)).fetchall():
            notify(db, a["id"], case_id, f"New case {case['case_number']}: {title}")
        notify(db, g.user["id"], case_id,
               f"Your case {case['case_number']} was classified as {analysis['category']} and routed.")
        db.commit()
        return render_template("submitted.html", case=case, analysis=analysis)
    return render_template("submit.html", categories=categories)


@app.route("/case/<int:case_id>")
@role_required()
def case_detail(case_id):
    db = get_db()
    case = db.execute(
        """SELECT c.*, cat.name category_name, cat.requires_photo_proof, d.name department_name,
                  u.full_name officer_name
           FROM cases c
           LEFT JOIN categories cat ON cat.id=c.category_id
           LEFT JOIN departments d ON d.id=c.department_id
           LEFT JOIN users u ON u.id=c.assigned_officer_id
           WHERE c.id=?""", (case_id,)).fetchone()
    if case is None:
        abort(404)
    if not can_view_case(g.user, case):
        abort(403)
    staff = g.user["role"] != "citizen"
    updates = db.execute(
        "SELECT cu.*, u.full_name author_name FROM case_updates cu"
        " LEFT JOIN users u ON u.id=cu.author_id WHERE cu.case_id=?"
        + ("" if staff else " AND cu.visibility='public'") + " ORDER BY cu.created_at",
        (case_id,)).fetchall()
    attachments = db.execute("SELECT * FROM attachments WHERE case_id=?", (case_id,)).fetchall()
    analysis = db.execute(
        "SELECT * FROM ai_analysis WHERE case_id=? AND analysis_type='triage'"
        " ORDER BY created_at DESC LIMIT 1", (case_id,)).fetchone()
    fb = db.execute("SELECT * FROM feedback WHERE case_id=? ORDER BY created_at DESC LIMIT 1",
                    (case_id,)).fetchone()
    officers = []
    if g.user["role"] in ("dept_admin", "super_admin"):
        officers = db.execute(
            """SELECT u.*, (SELECT COUNT(*) FROM cases c2 WHERE c2.assigned_officer_id=u.id
                            AND c2.status NOT IN ('resolved','closed','rejected')) load
               FROM users u WHERE u.role='officer' AND u.department_id=? AND u.is_active=1""",
            (case["department_id"],)).fetchall()
    can_reopen = (case["status"] == "resolved" and g.user["role"] == "citizen")
    return render_template("case_detail.html", case=case, updates=updates,
                           attachments=attachments, analysis=analysis, feedback=fb,
                           officers=officers, can_reopen=can_reopen)


@app.route("/case/<int:case_id>/comment", methods=["POST"])
@role_required("citizen")
def case_comment(case_id):
    db = get_db()
    case = db.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
    if case is None or case["citizen_id"] != g.user["id"]:
        abort(403)
    body = request.form.get("body", "").strip()
    if body:
        add_update(db, case_id, g.user["id"], "citizen", "citizen_comment", body=body)
        if case["assigned_officer_id"]:
            notify(db, case["assigned_officer_id"], case_id,
                   f"Citizen comment on {case['case_number']}")
        db.commit()
    return redirect(url_for("case_detail", case_id=case_id))


@app.route("/case/<int:case_id>/rate", methods=["POST"])
@role_required("citizen")
def case_rate(case_id):
    db = get_db()
    case = db.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
    if case is None or case["citizen_id"] != g.user["id"] or case["status"] not in ("resolved", "closed"):
        abort(403)
    rating = int(request.form.get("rating", 0))
    if 1 <= rating <= 5:
        db.execute("INSERT INTO feedback (case_id, rating, comment, created_at) VALUES (?,?,?,?)",
                   (case_id, rating, request.form.get("comment", "").strip(), now_iso()))
        if case["status"] == "resolved":
            set_status(db, case, "closed", g.user["id"], "citizen",
                       body=f"Citizen confirmed resolution and rated {rating}/5.")
        db.commit()
        flash("Thank you for your feedback!", "success")
    return redirect(url_for("case_detail", case_id=case_id))


@app.route("/case/<int:case_id>/reopen", methods=["POST"])
@role_required("citizen")
def case_reopen(case_id):
    db = get_db()
    case = db.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
    if case is None or case["citizen_id"] != g.user["id"]:
        abort(403)
    reason = request.form.get("reason", "").strip()
    if case["status"] != "resolved" or not reason:
        flash("A reason is required to reopen a resolved case.", "error")
        return redirect(url_for("case_detail", case_id=case_id))
    set_status(db, case, "reopened", g.user["id"], "citizen", body=f"Reopened by citizen: {reason}")
    db.execute(
        "INSERT INTO risk_flags (case_id, flag_type, severity, evidence, status, created_at)"
        " VALUES (?,?,?,?,?,?)",
        (case_id, "repeat_issue", "medium", f"Case reopened by citizen: {reason}", "open", now_iso()))
    if case["assigned_officer_id"]:
        notify(db, case["assigned_officer_id"], case_id, f"Case {case['case_number']} was reopened.")
    db.commit()
    flash("Case reopened. The department has been notified.", "success")
    return redirect(url_for("case_detail", case_id=case_id))


@app.route("/uploads/<path:filename>")
@role_required()
def uploaded_file(filename):
    db = get_db()
    att = db.execute("SELECT * FROM attachments WHERE filename=?", (filename,)).fetchone()
    if att is None:
        abort(404)
    case = db.execute("SELECT * FROM cases WHERE id=?", (att["case_id"],)).fetchone()
    if not can_view_case(g.user, case):
        abort(403)
    return send_from_directory(UPLOAD_DIR, filename)


@app.route("/notifications")
@role_required()
def notifications():
    db = get_db()
    rows = db.execute(
        """SELECT n.*, c.case_number FROM notifications n
           LEFT JOIN cases c ON c.id=n.case_id
           WHERE n.recipient_id=? ORDER BY n.created_at DESC LIMIT 50""",
        (g.user["id"],)).fetchall()
    db.execute("UPDATE notifications SET read_at=? WHERE recipient_id=? AND read_at IS NULL",
               (now_iso(), g.user["id"]))
    db.commit()
    return render_template("notifications.html", rows=rows)


from staff import staff_bp  # noqa: E402
app.register_blueprint(staff_bp)


if __name__ == "__main__":
    if not os.path.exists(dbm.DB_PATH):
        print("Database not found — run `python seed.py` first for demo data,")
        print("or an empty database will be created now.")
        dbm.init_db()
    app.run(debug=True, port=int(os.environ.get("PORT", 5000)))
