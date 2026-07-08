# CivicResolve AI â€” User Guide

**Version 1.0 â€” 2026-07-08**
**Applies to:** the working Flask application in [`civicresolve_app/`](../)
**Companion documents:** [BLUEPRINT.md](BLUEPRINT.md) (product & architecture) Â· [AI_PROMPTS.md](AI_PROMPTS.md) (AI designs) Â· [app README](../README.md) (technical notes)

---

## 1. What this application is

CivicResolve AI is a government issue-resolution and accountability platform. Citizens report public problems (potholes, water leaks, broken streetlights, garbage, corruption); AI triage classifies each report, routes it to the correct department, and attaches a resolution deadline (SLA). Officers resolve cases with photo proof, department admins assign work and approve resolutions, senior leaders monitor a live command center with risk alerts, and the public sees anonymized performance statistics.

The core principle: **every complaint gets an owner, a deadline, and a permanent record.** Nothing can be deleted or silently closed.

## 2. Getting started

### Requirements
- Windows/Mac/Linux with Python 3.10+ and Flask installed (`pip install flask`)

### Start the application
```
cd civicresolve_app
python seed.py     # first time only, or whenever you want to reset demo data
python app.py
```
Open **http://localhost:5000** in your browser. To use a different port: set the `PORT` environment variable before starting.

### Demo accounts

All demo accounts use the password **`demo123`**.

| Role | Email | What they can do |
|---|---|---|
| Citizen | citizen1@demo.gov (also citizen2, citizen3) | Report issues, track, rate, reopen |
| Officer (Roads) | officer.rpw1@demo.gov, officer.rpw2@demo.gov | Work assigned cases |
| Officer (Water) | officer.wtr1@demo.gov | Work assigned cases |
| Officer (Electrical) | officer.elc1@demo.gov | Work assigned cases |
| Officer (Sanitation) | officer.san1@demo.gov | Work assigned cases |
| Dept Admin (Roads) | admin.rpw@demo.gov | Assign, approve, manage SLAs |
| Dept Admin (Water) | admin.wtr@demo.gov | Assign, approve, manage SLAs |
| Senior Leader | leader@demo.gov | Command center, escalate with directives |
| Super Admin | super@demo.gov | Users, departments, categories, audit log |

New accounts registered on the login page are always **citizens**. Staff roles can only be granted by the Super Admin (System â†’ Users) â€” this is deliberate security design.

## 3. Pages that need no login

| Page | URL | Purpose |
|---|---|---|
| Landing page | `/` | Entry point, live stats, calls to action |
| Public transparency dashboard | `/public` | Totals, department scoreboard, monthly trends, methodology |
| Track a complaint | `/track` | Enter any case number (e.g. `CR-2026-000001`) to see its public timeline |
| Anonymous corruption report | `/anonymous-report` | Report corruption with no account and no identity stored |

## 4. Using the app as a Citizen

**Login** as `citizen1@demo.gov` (or register a new account).

### Report an issue
1. Click **+ Report an issue**.
2. Enter a **title** and **description**. Tip: safety language matters â€” a description containing "live wire" or "open manhole" is automatically raised to **critical** urgency by the AI. The AI can raise your chosen urgency but never lowers it.
3. **Category** is optional â€” leave it blank and the AI classifies the report from your text.
4. Add **ward, address/landmark**, and optionally coordinates (ðŸ“ *Use my current location* fills them from your browser). Location enables duplicate detection â€” similar open reports nearby are flagged and shown to you at submission.
5. Attach up to 5 **photos**.
6. Submit. You immediately receive: your **case number**, the AI's classification and urgency, any nearby duplicate reports, and confirmation that the case is routed with a deadline.

### Track and interact
- **My Cases** lists your reports with status badges and live SLA countdowns; filter by status using the tabs.
- Open any case to see the full **timeline** (every action, timestamped, with the acting role), evidence photos, and the AI analysis.
- You can **post a comment** on your case at any time; the assigned officer is notified.

### When your case is resolved
You are notified and see two options on the case page:
- **Confirm & rate** (1â€“5 stars + comment) â€” closes the case and feeds the public satisfaction score.
- **Reopen** (requires a reason) â€” if the problem was not actually fixed. The case goes straight back to the officer's queue flagged red, a risk flag is raised, and the reopen counts against the department's public quality metrics. This is the system's defense against false closures.

## 5. Reporting corruption anonymously

1. Log out (or use a private browser window). Click **"Report corruption anonymously"** in the footer.
2. Read the warning panel â€” it explains exactly what anonymity means here.
3. Describe the incident (don't include your own name if you want to stay anonymous) and submit.
4. You receive a **case number** and a **one-time access code**. âš ï¸ **Copy the code immediately â€” it is shown once and can never be recovered.** Only a hash of it is stored; your identity is not stored anywhere, by design (there is no data to leak).
5. To check status later: go to **Track a Complaint** and enter the case number **and** the access code together.

The report is routed to the Vigilance department and a corruption risk flag appears in the senior leader's risk feed for human review.

## 6. Using the app as an Officer

**Login** as `officer.rpw1@demo.gov`.

- **My work queue** shows only cases assigned to you, sorted by SLA deadline. Stat cards on top: open, due within 24h, overdue, resolved this week. Countdown colors: green = time left, red = overdue. Filter by urgency or status.
- Open a case. The **AI Analysis panel** gives you a summary, the urgency reasoning, a suggested first action, and links to possible duplicates. (Always verify â€” it says so on the panel.)
- **â–¶ Mark as in progress** when you start.
- **Post progress updates** as you work â€” the citizen sees them and is notified. Tick **"Internal note (staff only)"** for notes the citizen should not see (shown with a ðŸ”’ in the timeline).
- **Mark resolved**: write a resolution note and upload a **proof photo**. Categories like Pothole and Streetlight *require* the photo â€” the system blocks resolution without it. This sends the case to your department admin for approval (`pending approval`).
- **âš  Escalate** with a reason if a case is blocked or beyond your authority.

## 7. Using the app as a Department Admin

**Login** as `admin.rpw@demo.gov`. The control room has KPI cards (open, unassigned, overdue, average resolution days) and five tabs:

| Tab | What you do there |
|---|---|
| **Unassigned** | New triaged cases. Pick an officer from the dropdown (current workload shown in brackets) and click **Assign**. Officer and citizen are both notified. |
| **All cases** | Every case in your department, filter and drill in. From a case page you can also **reassign**. |
| **Overdue & Escalations** | Cases past deadline (auto-escalated by the system) and all open escalations, including leadership directives (marked with a red **Leadership** badge). Click **Mark handled** when addressed. |
| **Officers** | Workload, resolved count, and **reopens** per officer. Reopens are the quality signal â€” closures the citizen disputed. |
| **SLA rules** | Edit the deadline hours per category. Applies to newly triaged cases; every change is audit-logged. |

**Approving resolutions:** open a case in `pending approval` â†’ **âœ“ Approve resolution** (citizen is notified and asked to rate) or **âœ— Reject** with a required note (returns to the officer's queue).

You only ever see your own department's cases. Attempting to open another department's case returns "Forbidden."

## 8. Using the app as a Senior Leader

**Login** as `leader@demo.gov`. The **command center** shows:

- **Government-wide KPIs**: total, resolved, open, overdue, citizen satisfaction.
- **Department league table** ranked by resolutions, with overdue and reopen counts exposing delay and false closures per department.
- **âš  Risk feed**: corruption signals, contractor-failure alerts, and repeat-issue flags raised by the AI. Each shows its evidence and the linked case. Use **Review / Confirm / Dismiss** â€” a flag is a lead for human judgement, never a verdict, and the AI cannot confirm its own flags.
- **ðŸ“‹ Weekly AI briefing**: headline, performance, risk watch, and five recommended actions generated from live platform data. Click **Generate fresh briefing** anytime.
- From any case (leaders can open all cases, read-mostly), use **Escalate with directive** â€” your directive lands on the department admin's escalation tab flagged as leadership.

## 9. Using the app as the Super Admin

**Login** as `super@demo.gov`. Four tabs under **System**:

- **Users** â€” change any user's role or department, activate/deactivate accounts. (Try promoting a citizen to officer and binding them to a department.) Every change is audit-logged with before/after values.
- **Departments** â€” the five departments with case and staff counts.
- **Categories** â€” the AI routing guardrail: each category maps to exactly one department, with its SLA default and photo-proof requirement. Triage can only route to departments defined here.
- **Audit log** â€” the append-only record of every status change, assignment, approval, escalation, SLA edit, and role change in the system. Nothing here can be edited or deleted. After running the guided tour below, open this tab to see your entire session recorded.

The Super Admin can also access every dashboard (Cases, Command) for oversight.

## 10. Guided tour â€” one complaint, start to finish (10 minutes)

The fastest way to understand the whole system:

1. **Citizen** (`citizen1@demo.gov`): report "Sparking live wire hanging near school gate" with a description mentioning the danger â†’ note the AI marks it **critical** and routes it to Electrical with a 12-hour deadline.
2. **Super Admin** (`super@demo.gov`): there's no Electrical dept admin seeded â€” open **Cases â†’ Unassigned** and assign the case to Devi Menon. (Or use `admin.rpw@demo.gov` with a Roads case like the pothole cluster.)
3. **Officer** (`officer.elc1@demo.gov`): open the case â†’ **Mark in progress** â†’ post a progress update â†’ **Mark resolved** with a note and proof photo (required for this category â€” try without one and watch it block you).
4. **Admin approves**: approve the resolution â€” or reject it once first to see the return-to-officer flow.
5. **Citizen verifies**: rate it 5 stars (closes the case) â€” or **reopen** it to see the accountability loop fire: back to the officer, flagged red, risk flag raised.
6. **Leader** (`leader@demo.gov`): see the case reflected in KPIs, check the risk feed, generate a fresh briefing.
7. **Super Admin**: open **System â†’ Audit log** â€” every step you just performed is there, permanently.

## 11. Behind the scenes (what the system does automatically)

- **AI triage on every submission**: category classification, department routing (via the categoryâ†’department table, never free-form), urgency detection, duplicate detection within ~500 m/same ward, summary, suggested first action, corruption-signal detection.
- **SLA monitoring**: when dashboards load, any active case past its deadline is auto-escalated to the department admin and its urgency bumped one level. The seed data includes an overdue water-leak case so you can see this immediately on `admin.wtr`'s Overdue tab.
- **Notifications** (ðŸ”” bell in the top bar): assignment, progress updates, resolution, escalations, SLA breaches â€” per user, marked read when viewed.
- **Access control on every request**: citizens see only their own cases; officers only assigned ones; dept admins only their department; leaders see all (read-mostly). Enforced server-side, not just hidden in the UI.
- **Immutability**: case history, timeline entries, and audit logs are append-only. Corrections are new entries, never edits.

## 12. Current limitations (MVP scope)

- **AI is a mock engine** â€” keyword-based, but with the exact same output contract as the real Gemini/Claude designs in [AI_PROMPTS.md](AI_PROMPTS.md). Swapping in real AI means replacing the internals of two functions in `ai.py` (instructions in the app README). The workflow, routing, and risk-flag mechanics are all real.
- No live map (coordinates are captured; heatmap is phase 2), no voice complaints, no translation, no email/SMS/WhatsApp (in-app notifications only), no contractor/project registry.
- Single-server SQLite â€” right for demo/pilot-scale, not production concurrency. The production path (Supabase/Postgres) is designed in [BLUEPRINT.md](BLUEPRINT.md).

## 13. Troubleshooting

| Problem | Fix |
|---|---|
| `python app.py` says port in use | `set PORT=8000` (Windows) then `python app.py`, open http://localhost:8000 |
| Login fails on a demo account | Password is `demo123` (all lowercase). If the DB was never seeded, run `python seed.py`. |
| Demo data is messy after experimenting | `python seed.py` resets everything (deletes and recreates the database). |
| "Forbidden" when opening a case | Working as designed â€” that role isn't allowed to see that case. Check which account you're logged into (top-right corner). |
| Photo upload rejected | Only image files (jpg/png/gif/webp) up to 10 MB are accepted. |
| Lost an anonymous access code | Unrecoverable by design â€” that's the anonymity guarantee. Submit a new report. |
