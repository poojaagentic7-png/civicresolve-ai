"""CivicResolve AI — triage engine.

Mock keyword-based triage that mirrors the real Gemini contract, so swapping in
the real model later only means replacing `run_triage()` internals.
Real integration seam: set GEMINI_API_KEY / ANTHROPIC_API_KEY in the environment
and implement `_gemini_triage()` — the rest of the app is untouched.
"""
import json
import os

from db import add_update, audit, hours_from_now_iso, now_iso

# category name -> keywords (checked against title + description, lowercase)
CATEGORY_KEYWORDS = {
    "Pothole": ["pothole", "pot hole", "road damaged", "crater", "road broken"],
    "Broken Footpath": ["footpath", "pavement", "sidewalk", "paver"],
    "Water Leak": ["water leak", "pipe burst", "leaking pipe", "pipeline leak", "water wastage"],
    "No Water Supply": ["no water", "water supply", "dry tap", "water not coming"],
    "Sewage Overflow": ["sewage", "sewer", "drain overflow", "drainage", "manhole overflow"],
    "Garbage Not Collected": ["garbage", "trash", "waste not", "rubbish", "dustbin"],
    "Streetlight Not Working": ["streetlight", "street light", "lamp", "light not working", "dark street"],
    "Exposed Electric Wire": ["live wire", "exposed wire", "electric wire", "hanging wire", "electric shock"],
    "Illegal Dumping": ["illegal dumping", "dumping", "debris dumped", "construction waste"],
    "Park Maintenance": ["park", "playground", "garden", "swing broken"],
    "Corruption / Bribery": ["bribe", "bribery", "corruption", "demanded money", "extort", "kickback"],
}

CRITICAL_KEYWORDS = ["live wire", "electric shock", "collapse", "collapsing", "open manhole",
                     "accident", "danger to life", "child fell", "sewage in drinking",
                     "contaminated water", "fire hazard"]
HIGH_KEYWORDS = ["no water", "overflow", "unsafe", "whole street", "entire area", "many houses",
                 "outage", "school", "hospital", "days now", "week now", "weeks"]
CORRUPTION_KEYWORDS = CATEGORY_KEYWORDS["Corruption / Bribery"]


def run_triage(db, case):
    """Classify, prioritize, summarize, and de-duplicate one case.
    Returns the analysis dict and applies results to the case row."""
    text = f"{case['title']} {case['description']}".lower()

    # --- category ---
    category_row, confidence = None, 0.5
    if case["category_id"]:
        category_row = db.execute("SELECT * FROM categories WHERE id=?", (case["category_id"],)).fetchone()
        confidence = 0.95  # citizen-selected
    else:
        best, best_hits = None, 0
        for name, words in CATEGORY_KEYWORDS.items():
            hits = sum(1 for w in words if w in text)
            if hits > best_hits:
                best, best_hits = name, hits
        if best:
            category_row = db.execute("SELECT * FROM categories WHERE name=?", (best,)).fetchone()
            confidence = min(0.6 + 0.15 * best_hits, 0.9)
    if category_row is None:
        category_row = db.execute("SELECT * FROM categories WHERE name='Unclassified'").fetchone()
        confidence = 0.3

    # --- urgency (keyword scan can only raise the citizen's choice, never lower it) ---
    urgency = case["urgency"] or "medium"
    reason = "Based on citizen selection and category defaults."
    if any(w in text for w in CRITICAL_KEYWORDS):
        urgency, reason = "critical", "Detected possible danger to life or safety."
    elif any(w in text for w in HIGH_KEYWORDS) and urgency in ("low", "medium"):
        urgency, reason = "high", "Detected wide impact or prolonged outage."

    corruption = any(w in text for w in CORRUPTION_KEYWORDS)

    # --- duplicates: same category, open, within ~500m (or same ward), last 30 days ---
    dup_candidates = []
    others = db.execute(
        """SELECT id, case_number, title, lat, lng, ward FROM cases
           WHERE id != ? AND category_id = ? AND status NOT IN ('closed','rejected')
             AND created_at > datetime('now','-30 days')""",
        (case["id"], category_row["id"]),
    ).fetchall()
    for o in others:
        near = False
        if case["lat"] and o["lat"]:
            near = abs(case["lat"] - o["lat"]) < 0.005 and abs(case["lng"] - o["lng"]) < 0.005
        elif case["ward"] and o["ward"]:
            near = case["ward"].strip().lower() == o["ward"].strip().lower()
        if near:
            dup_candidates.append({"case_number": o["case_number"], "title": o["title"]})

    summary = case["description"][:220] + ("…" if len(case["description"]) > 220 else "")
    actions = {
        "critical": "Dispatch a field team immediately and secure the site before repair.",
        "high": "Visit the site within 24 hours, verify the issue, and post a first progress update.",
        "medium": "Schedule a site visit, verify the reported issue, and confirm the category.",
        "low": "Verify the issue during the next routine round in this ward.",
    }

    analysis = {
        "category": category_row["name"],
        "confidence": round(confidence, 2),
        "urgency": urgency,
        "urgency_reason": reason,
        "corruption_signal": corruption,
        "summary": summary,
        "suggested_first_action": actions[urgency],
        "duplicate_candidates": dup_candidates[:5],
        "model_note": "Mock triage (keyword-based). Set GEMINI_API_KEY and implement _gemini_triage() for real AI.",
    }

    # --- apply to case ---
    sla_due = hours_from_now_iso(category_row["default_sla_hours"])
    db.execute(
        "UPDATE cases SET category_id=?, department_id=?, urgency=?, status='triaged', sla_due_at=? WHERE id=?",
        (category_row["id"], category_row["department_id"], urgency, sla_due, case["id"]),
    )
    db.execute(
        "INSERT INTO ai_analysis (case_id, analysis_type, model, output_json, created_at) VALUES (?,?,?,?,?)",
        (case["id"], "triage", "mock-triage-v1", json.dumps(analysis), now_iso()),
    )
    add_update(db, case["id"], None, "system", "status_change",
               body=f"AI triage: classified as {category_row['name']} ({urgency} urgency), "
                    f"routed to department. Deadline set.",
               old_status="submitted", new_status="triaged")
    if corruption:
        db.execute(
            "INSERT INTO risk_flags (case_id, flag_type, severity, evidence, status, created_at)"
            " VALUES (?,?,?,?,?,?)",
            (case["id"], "corruption", "high",
             "Complaint text contains corruption-related allegations.", "open", now_iso()),
        )
    if len(dup_candidates) >= 2:
        db.execute(
            "INSERT INTO risk_flags (case_id, flag_type, severity, evidence, status, created_at)"
            " VALUES (?,?,?,?,?,?)",
            (case["id"], "repeat_issue", "medium",
             f"{len(dup_candidates)} similar open reports nearby: "
             + ", ".join(d["case_number"] for d in dup_candidates[:3]), "open", now_iso()),
        )
    audit(db, None, "system", "case.triaged", "case", case["id"], after=analysis)
    return analysis


def generate_weekly_briefing(db):
    """Mock of the Claude weekly leadership briefing. Replace internals with an
    Anthropic API call (ANTHROPIC_API_KEY) using the prompt in civicresolve/AI_PROMPTS.md §13b."""
    stats = db.execute(
        """SELECT COUNT(*) total,
                  SUM(status IN ('resolved','closed')) resolved,
                  SUM(status NOT IN ('resolved','closed','rejected')) open,
                  SUM(sla_due_at < datetime('now') AND status NOT IN ('resolved','closed','rejected')) overdue
           FROM cases"""
    ).fetchone()
    league = db.execute(
        """SELECT d.name, COUNT(c.id) total,
                  SUM(c.status IN ('resolved','closed')) done
           FROM departments d LEFT JOIN cases c ON c.department_id = d.id
           GROUP BY d.id ORDER BY done DESC"""
    ).fetchall()
    flags = db.execute("SELECT COUNT(*) n FROM risk_flags WHERE status='open'").fetchone()["n"]
    best = league[0]["name"] if league else "—"
    worst = league[-1]["name"] if league else "—"
    avg_rating = db.execute("SELECT ROUND(AVG(rating),1) r FROM feedback").fetchone()["r"] or "—"

    text = (
        f"**HEADLINE.** The platform holds {stats['total']} reported issues; {stats['resolved']} are "
        f"resolved and {stats['overdue'] or 0} are past their deadline. Citizen satisfaction stands at {avg_rating}/5.\n\n"
        f"**PERFORMANCE.** {best} leads on resolutions this period; {worst} has the weakest closure "
        f"rate and should be reviewed. {stats['open'] or 0} cases remain open government-wide.\n\n"
        f"**RISK WATCH.** {flags} risk flag(s) are open (corruption signals and repeat-failure clusters). "
        f"Each requires human review before any conclusion is drawn.\n\n"
        f"**RECOMMENDED ACTIONS.**\n"
        f"1. Dept Admins: clear all overdue cases or record blockers within 48 hours.\n"
        f"2. {worst} Admin: review officer workload balance this week.\n"
        f"3. Vigilance: review open corruption flags and confirm or dismiss each.\n"
        f"4. Commissioner: publish this week's public dashboard summary.\n"
        f"5. All departments: attach photo proof on every resolution — reopen rates are being tracked.\n\n"
        f"_Generated by mock analyst. Connect the Claude API for full reasoning briefings._"
    )
    db.execute(
        "INSERT INTO ai_analysis (case_id, analysis_type, model, output_json, created_at)"
        " VALUES (NULL,'weekly_report','mock-analyst-v1',?,?)",
        (json.dumps({"text": text}), now_iso()),
    )
    return text
