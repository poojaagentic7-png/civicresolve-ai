"""CivicResolve AI — seed demo data. Run: python seed.py  (recreates the database)."""
import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone

from werkzeug.security import generate_password_hash

import db as dbm

PW = generate_password_hash("demo123")


def ts(days_ago=0, hours=0):
    return (datetime.now(timezone.utc) - timedelta(days=days_ago) + timedelta(hours=hours)
            ).strftime(dbm.TS_FMT)


def main():
    if os.path.exists(dbm.DB_PATH):
        os.remove(dbm.DB_PATH)
    conn = sqlite3.connect(dbm.DB_PATH)
    conn.row_factory = sqlite3.Row
    dbm.init_db(conn)
    c = conn.cursor()

    # departments
    depts = [("Roads & Public Works", "RPW"), ("Water Supply", "WTR"),
             ("Electrical", "ELC"), ("Sanitation", "SAN"), ("Vigilance", "VIG")]
    dept_id = {}
    for name, code in depts:
        c.execute("INSERT INTO departments (name, code) VALUES (?,?)", (name, code))
        dept_id[code] = c.lastrowid

    # categories: (name, dept, sla_hours, photo_proof)
    cats = [
        ("Pothole", "RPW", 96, 1), ("Broken Footpath", "RPW", 168, 1),
        ("Water Leak", "WTR", 48, 0), ("No Water Supply", "WTR", 24, 0),
        ("Sewage Overflow", "SAN", 24, 0), ("Garbage Not Collected", "SAN", 24, 0),
        ("Streetlight Not Working", "ELC", 72, 1), ("Exposed Electric Wire", "ELC", 12, 1),
        ("Illegal Dumping", "SAN", 96, 0), ("Park Maintenance", "RPW", 168, 0),
        ("Corruption / Bribery", "VIG", 240, 0), ("Unclassified", "RPW", 72, 0),
    ]
    cat_id = {}
    for name, dc, sla, proof in cats:
        c.execute("INSERT INTO categories (name, department_id, default_sla_hours,"
                  " requires_photo_proof) VALUES (?,?,?,?)", (name, dept_id[dc], sla, proof))
        cat_id[name] = c.lastrowid

    # users: (email, name, role, dept)
    users = [
        ("super@demo.gov", "System Super Admin", "super_admin", None),
        ("leader@demo.gov", "Commissioner Anita Rao", "senior_leader", None),
        ("admin.rpw@demo.gov", "Meena Kulkarni", "dept_admin", "RPW"),
        ("admin.wtr@demo.gov", "Rajesh Nair", "dept_admin", "WTR"),
        ("officer.rpw1@demo.gov", "Suresh Patil", "officer", "RPW"),
        ("officer.rpw2@demo.gov", "Kavita Joshi", "officer", "RPW"),
        ("officer.wtr1@demo.gov", "Imran Shaikh", "officer", "WTR"),
        ("officer.elc1@demo.gov", "Devi Menon", "officer", "ELC"),
        ("officer.san1@demo.gov", "Arjun Gawde", "officer", "SAN"),
        ("citizen1@demo.gov", "Rekha Sharma", "citizen", None),
        ("citizen2@demo.gov", "Amit Verma", "citizen", None),
        ("citizen3@demo.gov", "Priya Desai", "citizen", None),
    ]
    uid = {}
    for email, name, role, dc in users:
        c.execute("INSERT INTO users (email, password_hash, full_name, role, department_id,"
                  " created_at) VALUES (?,?,?,?,?,?)",
                  (email, PW, name, role, dept_id[dc] if dc else None, ts(30)))
        uid[email] = c.lastrowid

    case_n = [0]

    def add_case(citizen, title, desc, cat, urgency, status, days_ago, ward,
                 officer=None, sla_offset_h=None, lat=18.52, lng=73.85, anonymous=False):
        """Insert a case and a plausible timeline for its status."""
        case_n[0] += 1
        num = f"CR-{datetime.now(timezone.utc).year}-{case_n[0]:06d}"
        cat_row = c.execute("SELECT * FROM categories WHERE id=?", (cat_id[cat],)).fetchone()
        sla_h = sla_offset_h if sla_offset_h is not None else cat_row["default_sla_hours"]
        sla_due = (datetime.now(timezone.utc) - timedelta(days=days_ago)
                   + timedelta(hours=sla_h)).strftime(dbm.TS_FMT)
        resolved_at = ts(days_ago, hours=max(sla_h - 8, 4)) if status in ("resolved", "closed") else None
        c.execute(
            """INSERT INTO cases (case_number, citizen_id, is_anonymous, title, description,
               category_id, department_id, urgency, status, lat, lng, address_text, ward,
               assigned_officer_id, sla_due_at, resolved_at, closed_at, reopen_count, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (num, None if anonymous else uid[citizen], 1 if anonymous else 0, title, desc,
             cat_id[cat], cat_row["department_id"], urgency, status, lat, lng,
             f"{ward}, Demo City", ward, uid[officer] if officer else None,
             sla_due, resolved_at,
             resolved_at if status == "closed" else None,
             1 if status == "reopened" else 0, ts(days_ago)))
        cid = c.lastrowid

        def upd(hours, utype, body, old=None, new=None, author=None, role="system", vis="public"):
            c.execute(
                "INSERT INTO case_updates (case_id, author_id, author_role, update_type,"
                " old_status, new_status, body, visibility, created_at)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                (cid, uid[author] if author else None, role, utype, old, new, body, vis,
                 ts(days_ago, hours=hours)))

        upd(0, "status_change", "Complaint submitted.", None, "submitted",
            None if anonymous else citizen, "system" if anonymous else "citizen")
        analysis = {"category": cat, "confidence": 0.85, "urgency": urgency,
                    "urgency_reason": "Seeded demo analysis.",
                    "summary": desc[:200], "corruption_signal": cat == "Corruption / Bribery",
                    "suggested_first_action": "Visit the site and verify the reported issue.",
                    "duplicate_candidates": []}
        c.execute("INSERT INTO ai_analysis (case_id, analysis_type, model, output_json,"
                  " created_at) VALUES (?, 'triage', 'mock-triage-v1', ?, ?)",
                  (cid, json.dumps(analysis), ts(days_ago, hours=0.1)))
        if status != "submitted":
            upd(0.1, "status_change",
                f"AI triage: classified as {cat} ({urgency} urgency), routed to department.",
                "submitted", "triaged")
        if status in ("assigned", "in_progress", "pending_approval", "resolved", "closed", "reopened"):
            upd(2, "status_change", f"Assigned to field officer.", "triaged", "assigned",
                "admin.rpw@demo.gov", "dept_admin")
        if status in ("in_progress", "pending_approval", "resolved", "closed", "reopened"):
            upd(5, "status_change", "Officer started work on this case.",
                "assigned", "in_progress", officer, "officer")
            upd(8, "progress_note", "Site visited and issue verified. Work scheduled.",
                author=officer, role="officer")
        if status in ("pending_approval", "resolved", "closed"):
            upd(20, "resolution_submitted", "Work completed. Submitted for approval.",
                author=officer, role="officer")
            upd(20.1, "status_change", "Resolution submitted for approval.",
                "in_progress", "pending_approval", officer, "officer")
        if status in ("resolved", "closed"):
            upd(24, "status_change", "Resolution approved by department admin.",
                "pending_approval", "resolved", "admin.rpw@demo.gov", "dept_admin")
        if status == "closed":
            upd(30, "status_change", "Citizen confirmed resolution.", "resolved", "closed",
                citizen, "citizen")
        if status == "reopened":
            upd(20, "resolution_submitted", "Repair completed.", author=officer, role="officer")
            upd(24, "status_change", "Resolution approved.", "pending_approval", "resolved",
                "admin.rpw@demo.gov", "dept_admin")
            upd(48, "status_change", "Reopened by citizen: problem returned within days.",
                "resolved", "reopened", citizen, "citizen")
        return cid

    # --- the case book ---
    add_case("citizen1@demo.gov", "Deep pothole near Central Bus Stand",
             "A deep pothole has formed on the main road near the Central Bus Stand. "
             "Two-wheelers are swerving dangerously to avoid it.", "Pothole",
             "high", "in_progress", 2, "Ward 3", officer="officer.rpw1@demo.gov",
             lat=18.521, lng=73.853)
    add_case("citizen2@demo.gov", "Streetlight pole 47 dark for a week",
             "The streetlight near house no. 12, pole 47, has been off for over a week. "
             "The whole stretch is dark and unsafe at night.", "Streetlight Not Working",
             "medium", "assigned", 1, "Ward 1", officer="officer.elc1@demo.gov",
             lat=18.516, lng=73.842)
    add_case("citizen3@demo.gov", "Water leaking from main pipeline",
             "Clean water has been leaking from the main pipeline near the market for two days. "
             "Huge wastage and the road is getting damaged.", "Water Leak",
             "high", "in_progress", 3, "Ward 2", officer="officer.wtr1@demo.gov",
             sla_offset_h=40, lat=18.53, lng=73.86)  # overdue -> auto-escalates
    add_case("citizen1@demo.gov", "Garbage not collected for 3 days",
             "The community bin at the corner of Lane 4 has not been emptied in three days. "
             "Stray animals are spreading the waste.", "Garbage Not Collected",
             "medium", "pending_approval", 2, "Ward 3", officer="officer.san1@demo.gov",
             lat=18.522, lng=73.851)
    add_case("citizen2@demo.gov", "Broken footpath slabs outside school",
             "Several paver slabs on the footpath outside the municipal school are broken. "
             "Children trip over them every day.", "Broken Footpath",
             "high", "pending_approval", 4, "Ward 4", officer="officer.rpw2@demo.gov",
             lat=18.51, lng=73.845)
    add_case("citizen3@demo.gov", "No water supply since yesterday morning",
             "Our entire lane has had no water supply since yesterday morning. "
             "Neighbouring lanes are getting water normally.", "No Water Supply",
             "high", "closed", 8, "Ward 2", officer="officer.wtr1@demo.gov",
             lat=18.529, lng=73.861)
    add_case("citizen1@demo.gov", "Sewage overflowing near vegetable market",
             "Sewage is overflowing from a manhole right next to the vegetable market. "
             "Terrible smell and a health hazard for vendors.", "Sewage Overflow",
             "critical", "closed", 10, "Ward 5", officer="officer.san1@demo.gov",
             lat=18.535, lng=73.848)
    add_case("citizen2@demo.gov", "Streetlight fixed but dark again",
             "The streetlight on the school road was repaired last week but has gone dark "
             "again. This is the second time.", "Streetlight Not Working",
             "medium", "reopened", 9, "Ward 1", officer="officer.elc1@demo.gov",
             lat=18.517, lng=73.843)
    add_case("citizen3@demo.gov", "Park swing broken and dangerous",
             "The swing set in the Ward 4 children's park has a broken chain. "
             "A child could get hurt.", "Park Maintenance",
             "medium", "resolved", 6, "Ward 4", officer="officer.rpw2@demo.gov",
             lat=18.512, lng=73.846)
    add_case("citizen1@demo.gov", "Hanging electric wire after storm",
             "A live electric wire is hanging low over the footpath after last night's storm. "
             "Extremely dangerous.", "Exposed Electric Wire",
             "critical", "assigned", 0, "Ward 3", officer="officer.elc1@demo.gov",
             sla_offset_h=12, lat=18.523, lng=73.854)
    add_case("citizen2@demo.gov", "Construction debris dumped by the river",
             "Truckloads of construction debris are being dumped near the riverbank at night.",
             "Illegal Dumping", "medium", "triaged", 1, "Ward 5",
             lat=18.537, lng=73.849)
    add_case("citizen3@demo.gov", "Pothole cluster on hospital road",
             "At least five potholes on the road leading to the district hospital. "
             "Ambulances are forced to slow down.", "Pothole",
             "high", "triaged", 0, "Ward 3", lat=18.5205, lng=73.8525)
    add_case("citizen1@demo.gov", "Dim streetlights whole colony",
             "All streetlights in our colony are extremely dim after the contractor replaced "
             "them last month. Worse than before.", "Streetlight Not Working",
             "medium", "submitted", 0, "Ward 1", lat=18.515, lng=73.841)
    add_case(None, "Anonymous corruption report",
             "A clerk at the building-permit office demanded Rs 15,000 to move my file. "
             "He said without payment it would take a year.", "Corruption / Bribery",
             "high", "triaged", 1, "Ward 2", anonymous=True, lat=None, lng=None)

    # feedback on closed cases
    for num, rating, comment in [("CR-%d-000006", 4, "Water restored quickly, thank you."),
                                 ("CR-%d-000007", 5, "Cleaned the same day. Excellent response.")]:
        y = datetime.now(timezone.utc).year
        row = c.execute("SELECT id FROM cases WHERE case_number=?", (num % y,)).fetchone()
        c.execute("INSERT INTO feedback (case_id, rating, comment, created_at) VALUES (?,?,?,?)",
                  (row["id"], rating, comment, ts(5)))

    # risk flags
    y = datetime.now(timezone.utc).year
    anon = c.execute("SELECT id FROM cases WHERE is_anonymous=1").fetchone()
    c.execute("INSERT INTO risk_flags (case_id, flag_type, severity, evidence, status,"
              " created_at) VALUES (?,?,?,?,?,?)",
              (anon["id"], "corruption", "high",
               "Anonymous report alleges bribe demand at building-permit office.", "open", ts(1)))
    reop = c.execute(f"SELECT id FROM cases WHERE case_number='CR-{y}-000008'").fetchone()
    c.execute("INSERT INTO risk_flags (case_id, flag_type, severity, evidence, status,"
              " created_at) VALUES (?,?,?,?,?,?)",
              (reop["id"], "repeat_issue", "medium",
               "Streetlight failed again within a week of repair — second failure at the "
               "same location.", "open", ts(2)))
    c.execute("INSERT INTO risk_flags (case_id, flag_type, severity, evidence, status,"
              " created_at) VALUES (NULL,?,?,?,?,?)",
              ("contractor_failure", "high",
               "3 lighting complaints in Ward 1 within 30 days of contractor's LED "
               "replacement project. Recommend quality audit before next payment.",
               "under_review", ts(3)))

    conn.commit()

    # weekly briefing (uses live stats)
    from ai import generate_weekly_briefing
    generate_weekly_briefing(conn)
    conn.commit()
    conn.close()
    print("Seeded civicresolve.db with demo data.")
    print("All demo accounts use password: demo123")
    for email, name, role, _ in users:
        print(f"  {role:14s} {email:26s} {name}")


if __name__ == "__main__":
    main()
