"""CivicResolve AI — staff routes: officer, dept admin, command center, super admin."""
from flask import (Blueprint, abort, flash, g, redirect, render_template,
                   request, url_for)

import db as dbm
from ai import generate_weekly_briefing
from db import add_update, audit, get_db, notify, now_iso, set_status

staff_bp = Blueprint("staff", __name__)


def _case_or_404(case_id):
    case = get_db().execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
    if case is None:
        abort(404)
    return case


# ---------- officer ----------

@staff_bp.route("/officer")
def officer_dashboard():
    from app import require
    if (r := require("officer")):
        return r
    db = get_db()
    dbm.check_sla(db)
    urgency = request.args.get("urgency", "")
    status = request.args.get("status", "")
    q = """SELECT c.*, cat.name category_name FROM cases c
           LEFT JOIN categories cat ON cat.id=c.category_id
           WHERE c.assigned_officer_id = ?"""
    args = [g.user["id"]]
    if urgency:
        q += " AND c.urgency=?"; args.append(urgency)
    if status:
        q += " AND c.status=?"; args.append(status)
    q += " ORDER BY CASE WHEN c.status IN ('resolved','closed','rejected') THEN 1 ELSE 0 END, c.sla_due_at"
    cases = db.execute(q, args).fetchall()
    stats = db.execute(
        """SELECT COALESCE(SUM(status NOT IN ('resolved','closed','rejected')),0) open,
                  COALESCE(SUM(sla_due_at < datetime('now','+24 hours')
                      AND status NOT IN ('resolved','closed','rejected')),0) due_soon,
                  COALESCE(SUM(sla_due_at < datetime('now')
                      AND status NOT IN ('resolved','closed','rejected')),0) overdue,
                  COALESCE(SUM(status IN ('resolved','closed')
                      AND resolved_at > datetime('now','-7 days')),0) week_resolved
           FROM cases WHERE assigned_officer_id=?""", (g.user["id"],)).fetchone()
    return render_template("officer_dashboard.html", cases=cases, stats=stats,
                           urgency=urgency, status=status)


@staff_bp.route("/case/<int:case_id>/progress", methods=["POST"])
def case_progress(case_id):
    from app import require, save_photos
    if (r := require("officer")):
        return r
    db = get_db()
    case = _case_or_404(case_id)
    if case["assigned_officer_id"] != g.user["id"]:
        abort(403)
    body = request.form.get("body", "").strip()
    visibility = "internal" if request.form.get("internal") else "public"
    if body:
        uid = add_update(db, case_id, g.user["id"], "officer", "progress_note",
                         body=body, visibility=visibility)
        save_photos(request.files.getlist("photos"), case_id, uid, g.user["id"])
        if case["citizen_id"] and visibility == "public":
            notify(db, case["citizen_id"], case_id,
                   f"Progress update on your case {case['case_number']}")
        db.commit()
        flash("Progress update posted.", "success")
    return redirect(url_for("case_detail", case_id=case_id))


@staff_bp.route("/case/<int:case_id>/transition", methods=["POST"])
def case_transition(case_id):
    """Single gatekeeper endpoint for all staff status changes."""
    from app import require, save_photos
    if (r := require("officer", "dept_admin", "super_admin")):
        return r
    db = get_db()
    case = _case_or_404(case_id)
    role = g.user["role"]
    if role == "officer" and case["assigned_officer_id"] != g.user["id"]:
        abort(403)
    if role == "dept_admin" and case["department_id"] != g.user["department_id"]:
        abort(403)
    new_status = request.form.get("new_status", "")
    note = request.form.get("note", "").strip()

    # resolution requires photo proof when the category demands it
    if new_status == "pending_approval":
        cat = db.execute("SELECT * FROM categories WHERE id=?", (case["category_id"],)).fetchone()
        photos = [f for f in request.files.getlist("photos") if f and f.filename]
        existing_proof = db.execute(
            "SELECT COUNT(*) FROM attachments WHERE case_id=? AND is_resolution_proof=1",
            (case_id,)).fetchone()[0]
        if cat and cat["requires_photo_proof"] and not photos and not existing_proof:
            flash("This category requires a photo as proof of resolution.", "error")
            return redirect(url_for("case_detail", case_id=case_id))
        uid = add_update(db, case_id, g.user["id"], role, "resolution_submitted",
                         body=note or "Resolution submitted for approval.")
        save_photos(photos, case_id, uid, g.user["id"], is_proof=True)
    try:
        set_status(db, case, new_status, g.user["id"], role, body=note)
    except ValueError as e:
        db.rollback()
        flash(str(e), "error")
        return redirect(url_for("case_detail", case_id=case_id))

    if new_status == "resolved" and case["citizen_id"]:
        notify(db, case["citizen_id"], case_id,
               f"Your case {case['case_number']} is resolved. Please rate the resolution "
               f"or reopen within 14 days if the problem persists.")
    if new_status == "in_progress" and note and case["assigned_officer_id"] \
            and role in ("dept_admin", "super_admin"):
        notify(db, case["assigned_officer_id"], case_id,
               f"Resolution rejected on {case['case_number']}: {note}")
    db.commit()
    flash(f"Case moved to {new_status.replace('_', ' ')}.", "success")
    return redirect(url_for("case_detail", case_id=case_id))


@staff_bp.route("/case/<int:case_id>/escalate", methods=["POST"])
def case_escalate(case_id):
    from app import require
    if (r := require("officer", "dept_admin", "senior_leader", "super_admin")):
        return r
    db = get_db()
    case = _case_or_404(case_id)
    reason = request.form.get("reason", "").strip()
    directive = request.form.get("directive", "").strip() or None
    if not reason:
        flash("A reason is required to escalate.", "error")
        return redirect(url_for("case_detail", case_id=case_id))
    db.execute(
        "INSERT INTO escalations (case_id, level, triggered_by, triggered_by_user, reason,"
        " directive, status, created_at) VALUES (?,?,?,?,?,?, 'open', ?)",
        (case_id, 1, g.user["role"], g.user["id"], reason, directive, now_iso()))
    add_update(db, case_id, g.user["id"], g.user["role"], "escalation",
               body=(f"Escalated: {reason}" + (f" — Directive: {directive}" if directive else "")))
    audit(db, g.user["id"], g.user["role"], "case.escalated", "case", case_id,
          after={"reason": reason, "directive": directive})
    for a in db.execute("SELECT id FROM users WHERE role='dept_admin' AND department_id=?",
                        (case["department_id"],)).fetchall():
        notify(db, a["id"], case_id, f"Escalation on {case['case_number']}: {reason}")
    db.commit()
    flash("Case escalated to the department admin.", "success")
    return redirect(url_for("case_detail", case_id=case_id))


# ---------- department admin ----------

@staff_bp.route("/case/<int:case_id>/assign", methods=["POST"])
def case_assign(case_id):
    from app import require
    if (r := require("dept_admin", "super_admin")):
        return r
    db = get_db()
    case = _case_or_404(case_id)
    if g.user["role"] == "dept_admin" and case["department_id"] != g.user["department_id"]:
        abort(403)
    officer_id = int(request.form.get("officer_id", 0))
    officer = db.execute(
        "SELECT * FROM users WHERE id=? AND role='officer' AND department_id=? AND is_active=1",
        (officer_id, case["department_id"])).fetchone()
    if officer is None:
        flash("Choose a valid officer from this department.", "error")
        return redirect(request.referrer or url_for("staff.admin_dashboard"))
    old_officer = case["assigned_officer_id"]
    db.execute("UPDATE cases SET assigned_officer_id=? WHERE id=?", (officer_id, case_id))
    if case["status"] in ("triaged", "submitted"):
        db.execute("UPDATE cases SET status='assigned' WHERE id=?", (case_id,))
        add_update(db, case_id, g.user["id"], g.user["role"], "status_change",
                   body=f"Assigned to {officer['full_name']}.",
                   old_status=case["status"], new_status="assigned")
        audit(db, g.user["id"], g.user["role"], "case.assigned", "case", case_id,
              before={"officer": old_officer}, after={"officer": officer_id})
    else:
        add_update(db, case_id, g.user["id"], g.user["role"], "status_change",
                   body=f"Reassigned to {officer['full_name']}.")
        audit(db, g.user["id"], g.user["role"], "case.reassigned", "case", case_id,
              before={"officer": old_officer}, after={"officer": officer_id})
    notify(db, officer_id, case_id, f"You have been assigned case {case['case_number']}.")
    if case["citizen_id"]:
        notify(db, case["citizen_id"], case_id,
               f"An officer has been assigned to your case {case['case_number']}.")
    db.commit()
    flash(f"Case assigned to {officer['full_name']}.", "success")
    return redirect(request.referrer or url_for("staff.admin_dashboard"))


@staff_bp.route("/admin")
def admin_dashboard():
    from app import require
    if (r := require("dept_admin", "super_admin")):
        return r
    db = get_db()
    dbm.check_sla(db)
    dept_id = g.user["department_id"]
    dept_filter = "AND c.department_id = ?" if dept_id else ""
    args = [dept_id] if dept_id else []
    tab = request.args.get("tab", "unassigned")

    kpis = db.execute(
        f"""SELECT COALESCE(SUM(c.status NOT IN ('resolved','closed','rejected')),0) open,
                   COALESCE(SUM(c.status IN ('triaged','submitted')),0) unassigned,
                   COALESCE(SUM(c.sla_due_at < datetime('now')
                       AND c.status NOT IN ('resolved','closed','rejected')),0) overdue,
                   ROUND(AVG(CASE WHEN c.resolved_at IS NOT NULL
                        THEN julianday(c.resolved_at)-julianday(c.created_at) END),1) avg_days
            FROM cases c WHERE 1=1 {dept_filter}""", args).fetchone()

    data = {}
    if tab == "unassigned":
        data["cases"] = db.execute(
            f"""SELECT c.*, cat.name category_name FROM cases c
                LEFT JOIN categories cat ON cat.id=c.category_id
                WHERE c.status IN ('triaged','submitted') {dept_filter}
                ORDER BY c.urgency='critical' DESC, c.urgency='high' DESC, c.created_at""",
            args).fetchall()
        data["officers"] = db.execute(
            """SELECT u.*, (SELECT COUNT(*) FROM cases c2 WHERE c2.assigned_officer_id=u.id
                            AND c2.status NOT IN ('resolved','closed','rejected')) load
               FROM users u WHERE u.role='officer' AND u.is_active=1"""
            + (" AND u.department_id=?" if dept_id else ""), args).fetchall()
    elif tab == "all":
        data["cases"] = db.execute(
            f"""SELECT c.*, cat.name category_name, u.full_name officer_name FROM cases c
                LEFT JOIN categories cat ON cat.id=c.category_id
                LEFT JOIN users u ON u.id=c.assigned_officer_id
                WHERE 1=1 {dept_filter} ORDER BY c.created_at DESC""", args).fetchall()
    elif tab == "overdue":
        data["cases"] = db.execute(
            f"""SELECT c.*, cat.name category_name, u.full_name officer_name FROM cases c
                LEFT JOIN categories cat ON cat.id=c.category_id
                LEFT JOIN users u ON u.id=c.assigned_officer_id
                WHERE c.sla_due_at < datetime('now')
                  AND c.status NOT IN ('resolved','closed','rejected') {dept_filter}
                ORDER BY c.sla_due_at""", args).fetchall()
        data["escalations"] = db.execute(
            f"""SELECT e.*, c.case_number, c.title FROM escalations e
                JOIN cases c ON c.id=e.case_id
                WHERE e.status='open' {dept_filter} ORDER BY e.created_at DESC""", args).fetchall()
    elif tab == "officers":
        data["officers"] = db.execute(
            """SELECT u.*,
                  (SELECT COUNT(*) FROM cases c2 WHERE c2.assigned_officer_id=u.id
                   AND c2.status NOT IN ('resolved','closed','rejected')) load,
                  (SELECT COUNT(*) FROM cases c3 WHERE c3.assigned_officer_id=u.id
                   AND c3.status IN ('resolved','closed')) resolved,
                  (SELECT COALESCE(SUM(c4.reopen_count),0) FROM cases c4
                   WHERE c4.assigned_officer_id=u.id) reopens
               FROM users u WHERE u.role='officer'"""
            + (" AND u.department_id=?" if dept_id else ""), args).fetchall()
    elif tab == "sla":
        data["categories"] = db.execute(
            "SELECT cat.*, d.name dept_name FROM categories cat JOIN departments d"
            " ON d.id=cat.department_id"
            + (" WHERE cat.department_id=?" if dept_id else "") + " ORDER BY cat.name",
            args).fetchall()
    return render_template("admin_dashboard.html", tab=tab, kpis=kpis, **data)


@staff_bp.route("/admin/category/<int:cat_id>/sla", methods=["POST"])
def update_sla(cat_id):
    from app import require
    if (r := require("dept_admin", "super_admin")):
        return r
    db = get_db()
    cat = db.execute("SELECT * FROM categories WHERE id=?", (cat_id,)).fetchone()
    if cat is None:
        abort(404)
    if g.user["role"] == "dept_admin" and cat["department_id"] != g.user["department_id"]:
        abort(403)
    hours = max(1, int(request.form.get("hours", cat["default_sla_hours"])))
    db.execute("UPDATE categories SET default_sla_hours=? WHERE id=?", (hours, cat_id))
    audit(db, g.user["id"], g.user["role"], "sla.updated", "category", cat_id,
          before={"hours": cat["default_sla_hours"]}, after={"hours": hours})
    db.commit()
    flash(f"SLA for {cat['name']} set to {hours}h.", "success")
    return redirect(url_for("staff.admin_dashboard", tab="sla"))


@staff_bp.route("/escalation/<int:esc_id>/close", methods=["POST"])
def close_escalation(esc_id):
    from app import require
    if (r := require("dept_admin", "super_admin")):
        return r
    db = get_db()
    db.execute("UPDATE escalations SET status='resolved' WHERE id=?", (esc_id,))
    audit(db, g.user["id"], g.user["role"], "escalation.closed", "escalation", esc_id)
    db.commit()
    return redirect(url_for("staff.admin_dashboard", tab="overdue"))


# ---------- senior leader ----------

@staff_bp.route("/command")
def command_center():
    from app import require
    if (r := require("senior_leader", "super_admin")):
        return r
    db = get_db()
    dbm.check_sla(db)
    kpis = db.execute(
        """SELECT COUNT(*) total,
                  COALESCE(SUM(status IN ('resolved','closed')),0) resolved,
                  COALESCE(SUM(status NOT IN ('resolved','closed','rejected')),0) open,
                  COALESCE(SUM(sla_due_at < datetime('now')
                      AND status NOT IN ('resolved','closed','rejected')),0) overdue,
                  (SELECT ROUND(AVG(rating),1) FROM feedback) satisfaction
           FROM cases""").fetchone()
    league = db.execute(
        """SELECT d.name, COUNT(c.id) total,
                  COALESCE(SUM(c.status IN ('resolved','closed')),0) resolved,
                  COALESCE(SUM(c.sla_due_at < datetime('now')
                      AND c.status NOT IN ('resolved','closed','rejected')),0) overdue,
                  ROUND(AVG(f.rating),1) rating,
                  COALESCE(SUM(c.reopen_count),0) reopens
           FROM departments d
           LEFT JOIN cases c ON c.department_id=d.id
           LEFT JOIN feedback f ON f.case_id=c.id
           GROUP BY d.id ORDER BY resolved DESC""").fetchall()
    flags = db.execute(
        """SELECT r.*, c.case_number, c.title FROM risk_flags r
           LEFT JOIN cases c ON c.id=r.case_id
           WHERE r.status IN ('open','under_review') ORDER BY
             r.severity='high' DESC, r.created_at DESC LIMIT 15""").fetchall()
    briefing = db.execute(
        "SELECT * FROM ai_analysis WHERE analysis_type='weekly_report'"
        " ORDER BY created_at DESC LIMIT 1").fetchone()
    return render_template("command.html", kpis=kpis, league=league, flags=flags,
                           briefing=briefing)


@staff_bp.route("/command/briefing", methods=["POST"])
def new_briefing():
    from app import require
    if (r := require("senior_leader", "super_admin")):
        return r
    db = get_db()
    generate_weekly_briefing(db)
    audit(db, g.user["id"], g.user["role"], "briefing.generated", "ai_analysis", None)
    db.commit()
    flash("Weekly briefing generated.", "success")
    return redirect(url_for("staff.command_center"))


@staff_bp.route("/flag/<int:flag_id>/status", methods=["POST"])
def flag_status(flag_id):
    from app import require
    if (r := require("dept_admin", "senior_leader", "super_admin")):
        return r
    db = get_db()
    new = request.form.get("status", "")
    if new in ("under_review", "confirmed", "dismissed"):
        db.execute("UPDATE risk_flags SET status=? WHERE id=?", (new, flag_id))
        audit(db, g.user["id"], g.user["role"], "risk_flag.status", "risk_flag", flag_id,
              after={"status": new})
        db.commit()
    return redirect(request.referrer or url_for("staff.command_center"))


# ---------- super admin ----------

@staff_bp.route("/system")
def system_admin():
    from app import require
    if (r := require("super_admin")):
        return r
    db = get_db()
    tab = request.args.get("tab", "users")
    data = {}
    if tab == "users":
        data["users"] = db.execute(
            """SELECT u.*, d.name dept_name FROM users u
               LEFT JOIN departments d ON d.id=u.department_id ORDER BY u.role, u.full_name"""
        ).fetchall()
        data["departments"] = db.execute("SELECT * FROM departments ORDER BY name").fetchall()
    elif tab == "departments":
        data["departments"] = db.execute(
            """SELECT d.*, (SELECT COUNT(*) FROM cases c WHERE c.department_id=d.id) cases,
                  (SELECT COUNT(*) FROM users u WHERE u.department_id=d.id) staff
               FROM departments d ORDER BY d.name""").fetchall()
    elif tab == "categories":
        data["categories"] = db.execute(
            """SELECT cat.*, d.name dept_name FROM categories cat
               JOIN departments d ON d.id=cat.department_id ORDER BY cat.name""").fetchall()
    elif tab == "audit":
        data["logs"] = db.execute(
            """SELECT a.*, u.full_name actor_name FROM audit_logs a
               LEFT JOIN users u ON u.id=a.actor_id
               ORDER BY a.created_at DESC LIMIT 200""").fetchall()
    return render_template("system.html", tab=tab, **data)


@staff_bp.route("/system/user/<int:user_id>/update", methods=["POST"])
def system_user_update(user_id):
    from app import require
    if (r := require("super_admin")):
        return r
    db = get_db()
    u = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if u is None:
        abort(404)
    role = request.form.get("role", u["role"])
    dept = request.form.get("department_id") or None
    active = 1 if request.form.get("is_active") else 0
    if role not in dbm.ROLES:
        abort(400)
    db.execute("UPDATE users SET role=?, department_id=?, is_active=? WHERE id=?",
               (role, int(dept) if dept else None, active, user_id))
    audit(db, g.user["id"], "super_admin", "user.updated", "user", user_id,
          before={"role": u["role"], "dept": u["department_id"], "active": u["is_active"]},
          after={"role": role, "dept": dept, "active": active})
    db.commit()
    flash(f"User {u['full_name']} updated.", "success")
    return redirect(url_for("staff.system_admin", tab="users"))
