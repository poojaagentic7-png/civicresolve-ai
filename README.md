# CivicResolve AI

**A government issue-resolution and accountability platform.**
Citizens report public problems with photos and location → AI triage classifies each report,
routes it to the correct department, and attaches a deadline (SLA) → officers resolve with
photo proof → admins approve → citizens rate or reopen → senior leaders watch a live command
center with corruption and repeat-failure risk alerts → the public sees anonymized performance
statistics.

Core principle: **every complaint gets an owner, a deadline, and a permanent record.**
Nothing can be deleted or silently closed.

## Quick start

```bash
pip install -r requirements.txt
python seed.py     # creates civicresolve.db with demo data (re-run anytime to reset)
python app.py      # http://localhost:5000  (set PORT env var for a different port)
```

All demo accounts use the password **`demo123`**:

| Role | Account | Landing page |
|---|---|---|
| Citizen | citizen1@demo.gov | My Cases / Report an issue |
| Officer | officer.rpw1@demo.gov | SLA-sorted work queue |
| Dept Admin | admin.rpw@demo.gov | Department control room |
| Senior Leader | leader@demo.gov | Government command center |
| Super Admin | super@demo.gov | Users, categories, audit log |

No login needed for: the landing page, the public transparency dashboard (`/public`),
complaint tracking (`/track`), and anonymous corruption reporting (`/anonymous-report`).

**📖 Full walkthrough for every role: [docs/USER_GUIDE.md](docs/USER_GUIDE.md)** —
including a 10-minute guided tour following one complaint through its entire life.

## Features

- **AI triage on every submission** — category classification, department routing via a
  guardrail mapping table, urgency detection (safety language auto-raises to critical),
  duplicate detection within ~500 m, summary + suggested first action, corruption-signal
  detection. Currently a mock engine with the exact JSON contract of the production
  Gemini/Claude designs — see *Connecting real AI* below.
- **SLA engine** — every case gets a deadline from its category; overdue cases auto-escalate
  to the department admin and bump urgency. Live countdowns on every screen.
- **Photo-proof resolution** — flagged categories cannot be resolved without evidence;
  resolutions need admin approval; citizens verify and can **reopen** false closures
  (which raises a risk flag and counts against public quality metrics).
- **Anonymous corruption channel** — no identity stored at all (anonymity by absence of
  data); tracking via a one-time access code of which only a hash is kept.
- **Command center** — department league table, risk feed (corruption / contractor-failure /
  repeat-issue flags requiring human confirmation), AI-generated weekly briefing,
  leadership escalation with directives.
- **Append-only audit log** — every status change, assignment, approval, escalation,
  SLA edit, and role change, with before/after values. No deletes anywhere in case history.
- **Role-based access control enforced server-side** — citizens see own cases, officers see
  assigned, dept admins see their department, leaders see everything read-mostly.

## Project structure

```
app.py            Flask app: auth, citizen + public routes, shared guards
staff.py          Officer, dept admin, command center, super admin routes
db.py             Schema, status-transition rules, SLA monitor, audit helpers
ai.py             Mock AI triage + weekly briefing (swap-in point for Gemini/Claude)
seed.py           Demo data (5 departments, 12 categories, 12 users, 14 cases)
templates/        Jinja2 pages (15 screens)
static/           Stylesheet
docs/             Full product & build documentation:
  USER_GUIDE.md                    How to use the app, all roles + guided tour
  BLUEPRINT.md                     Product blueprint: vision, roles, features, schema, API plan
  AI_PROMPTS.md                    Production Gemini & Claude prompt designs
  INTEGRATIONS.md                  Supabase / Gemini / Claude / Maps / Looker plans
  SECURITY_GOVERNANCE_ROADMAP.md   Security, transparency, pilot strategy, 30-day roadmap
  LOVABLE_MASTER_PROMPT.md         Alternative no-code build path (Lovable + Supabase)
  LOVABLE_BUILD_PROMPT.md          Same, as 8 sequenced prompts
```

## Tech stack

Python 3.10+ · Flask · SQLite (stdlib `sqlite3`) · Jinja2 · vanilla CSS. No JS framework,
no external services, no API keys required to run.

## Connecting real AI

The mock engine in [ai.py](ai.py) mirrors the production AI contract:

1. **Gemini (triage):** replace the keyword logic inside `run_triage()` with an API call
   using the system prompt and JSON schema in [docs/AI_PROMPTS.md](docs/AI_PROMPTS.md) §12.
2. **Claude (leadership briefings):** replace `generate_weekly_briefing()` internals with an
   Anthropic API call using §13b.

Keep keys in environment variables — never in templates or client code. The production
architecture (Supabase + Edge Functions + RLS) is fully designed in
[docs/BLUEPRINT.md](docs/BLUEPRINT.md) and [docs/INTEGRATIONS.md](docs/INTEGRATIONS.md).

## Status & scope

This is the MVP build: full case lifecycle, five role dashboards, SLA + escalation engine,
anonymous reporting, audit trail, public stats. Deliberately deferred (designed, not built):
live maps/heatmaps, voice complaints, translation, email/SMS/WhatsApp notifications,
contractor registry, and real AI calls. See the risk register and 30-day roadmap in
[docs/SECURITY_GOVERNANCE_ROADMAP.md](docs/SECURITY_GOVERNANCE_ROADMAP.md).
