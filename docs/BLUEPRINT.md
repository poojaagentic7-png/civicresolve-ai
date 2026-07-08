# CivicResolve AI â€” Master Build Blueprint

**Version 1.0 â€” 2026-07-08**
**Stack decision (read first):** Lovable (frontend) + **Supabase** (Postgres, Auth, Storage, Edge Functions, RLS) + Gemini API (classification/translation/routing) + Claude API (risk, policy, reports) + Google Maps Platform + Looker Studio.
**Why Supabase over Firebase:** Row-Level Security maps 1:1 to your role model, Postgres gives you real relational integrity for a 20-table schema, Lovable has native Supabase integration, and Looker Studio can read Postgres directly. Firebase would force you to re-implement RBAC in security rules and denormalize everything.

Companion documents:
- [AI_PROMPTS.md](AI_PROMPTS.md) â€” Gemini and Claude prompt designs (sections 12â€“13)
- [LOVABLE_BUILD_PROMPT.md](LOVABLE_BUILD_PROMPT.md) â€” paste-ready Lovable prompt (section 14)
- [INTEGRATIONS.md](INTEGRATIONS.md) â€” Supabase, Gemini, Claude, Maps, Looker setup (sections 15â€“19)
- [SECURITY_GOVERNANCE_ROADMAP.md](SECURITY_GOVERNANCE_ROADMAP.md) â€” security, transparency, adoption, pilot, monetization, 30-day roadmap, risks, MVP scope (sections 20â€“27)
- [USER_GUIDE.md](USER_GUIDE.md) â€” how to run and use the working application (built in [`../`](../))

---

## 1. Executive summary

CivicResolve AI is a government command-and-accountability platform, not a complaint box. Citizens report public problems through text, voice, photo, video, and location. An AI pipeline (Gemini for classification, translation, urgency, and duplicate detection; Claude for risk analysis, escalation reasoning, and policy reports) routes every issue to the correct department with an SLA clock attached. Officers work cases with evidence requirements; department admins manage assignment and performance; senior leaders get a real-time command center with corruption-risk, contractor-failure, and repeat-failure alerts; and the public gets an anonymized transparency dashboard that makes government performance visible.

The system's core mechanic is **accountability by default**: every case has an owner, a deadline, an immutable audit trail, and automatic escalation. Nothing can be silently closed, deleted, or lost between departments.

MVP is buildable in 30 days on Lovable + Supabase + Gemini, with Claude-powered leadership analytics layered in during weeks 3â€“4.

## 2. Problem statement

Governments lose public trust through a chain of small failures:

1. **Discovery failure** â€” citizens don't know which office owns a pothole vs. a water leak vs. a streetlight.
2. **Routing failure** â€” complaints reach the wrong department and die in forwarding loops; departments blame each other.
3. **Tracking failure** â€” citizens get a receipt number that leads nowhere; there is no status, no deadline, no name attached.
4. **Visibility failure** â€” senior officials see monthly summaries, not live problem maps; systemic issues (a contractor whose roads fail every monsoon, a ward where water complaints repeat weekly) are invisible in aggregate statistics.
5. **Integrity failure** â€” corruption and contractor failure are only detected after audits or scandals, never from live complaint patterns.
6. **Trust failure** â€” because none of the above is visible to the public, citizens assume the worst and stop reporting.

Existing grievance portals digitize the complaint box but not the accountability chain. CivicResolve AI digitizes the chain.

## 3. Product vision

**"Every public problem gets an owner, a deadline, and a public record."**

- For **citizens**: reporting a problem is as easy as sending a WhatsApp message, and tracking it is as clear as tracking a courier package.
- For **officers**: a prioritized work queue with evidence, deadlines, and a clean way to prove work was done.
- For **department admins**: a control room for workload, SLAs, and quality.
- For **senior leaders**: a live map of what is broken, who is slow, what is risky, and what the AI recommends this week.
- For **the public**: a transparency dashboard that turns government performance into an open scoreboard.

## 4. Unique value proposition

| Typical grievance portal | CivicResolve AI |
|---|---|
| Citizen picks the department (usually wrongly) | AI classifies and routes; citizen just describes the problem |
| Free-text complaint sits in a queue | AI summary, urgency score, duplicate merge, suggested action attached before an officer opens it |
| Closure = officer clicks "resolved" | Closure requires evidence; citizen rates it and can reopen; admin approves |
| Reports are monthly PDFs | Live command center + AI-written weekly briefing with policy recommendations |
| Corruption found by audit | Corruption-risk and contractor-failure signals detected from live complaint patterns |
| Data locked inside government | Anonymized public dashboard published by default |

The defensible differentiators: (a) the dual-AI pipeline (fast Gemini triage + deep Claude reasoning), (b) risk-flag analytics no incumbent portal offers, (c) transparency-by-default as a trust product.

## 5. User roles and permissions

Roles are stored in `profiles.role` and enforced by Supabase RLS + Edge Function checks. One person can hold one role per account (officers who are also citizens use separate accounts or the citizen app view).

| Capability | Citizen | Officer | Dept Admin | Senior Leader | Public Viewer | Super Admin |
|---|---|---|---|---|---|---|
| Submit complaint | âœ… | â€” | â€” | â€” | â€” | â€” |
| View own complaints | âœ… | â€” | â€” | â€” | â€” | âœ… |
| View assigned complaints | â€” | âœ… | â€” | â€” | â€” | âœ… |
| View all dept complaints | â€” | â€” | âœ… (own dept) | âœ… (read, all) | â€” | âœ… |
| Add progress updates | â€” | âœ… | âœ… | â€” | â€” | âœ… |
| Assign/reassign officers | â€” | â€” | âœ… | â€” | â€” | âœ… |
| Approve/reject resolution | â€” | â€” | âœ… | â€” | â€” | âœ… |
| Escalate | auto/AI | âœ… request | âœ… | âœ… direct | â€” | âœ… |
| Manage SLA rules | â€” | â€” | âœ… (own dept) | â€” | â€” | âœ… |
| View identity of anonymous reporters | â€” | âŒ | âŒ | âŒ | â€” | âŒ (nobody; identity not stored) |
| View aggregated stats | own only | own queue | own dept | âœ… all | âœ… anonymized | âœ… |
| Manage users/departments/categories/AI rules | â€” | â€” | officers only | â€” | â€” | âœ… |
| View audit logs | own actions | own actions | dept actions | âœ… read all | â€” | âœ… full |
| Delete complaints | âŒ nobody â€” soft-archive only, Super Admin, logged | | | | | |

**Public Viewer** requires no login; it is the anonymized dashboard. **Senior Leader** is read-mostly by design: they see everything, direct-escalate anything, but do not work cases â€” this prevents the command center becoming a bypass channel.

## 6. Full feature list

### Citizen
- Email/phone OTP registration and login (Supabase Auth)
- Submit issue: title, description, category (optional â€” AI fills it), urgency (optional â€” AI overrides with reason), location (map pin + auto-detect + address text), photos/videos, voice note
- Voice complaint: record in-app â†’ transcribed (Gemini) â†’ editable text before submit
- Auto-translation: complaint accepted in any language, stored with official-language translation side by side
- Anonymous corruption reporting channel: no identity stored on the case; tracking via a one-time secret access code
- Track by complaint ID (works logged-out with ID + access code)
- Timeline view: submitted â†’ triaged â†’ assigned â†’ in progress â†’ resolved â†’ verified/closed, each with timestamp and acting role (names shown per privacy policy)
- Notifications: in-app + email (SMS/WhatsApp phase 2)
- Post-resolution satisfaction rating (1â€“5 + comment)
- Reopen within 14 days of closure with reason (auto-flags the case, resets a shorter SLA)
- "Nearby issues" view â€” see and upvote existing reports instead of duplicating

### AI (pipeline detail in Â§11 and AI_PROMPTS.md)
- Category classification with confidence score
- Department routing (with categoryâ†’department mapping table as guardrail)
- Urgency scoring (critical/high/medium/low) with justification
- Duplicate detection (embedding similarity + geo-radius + category + time window) with merge suggestion
- Complaint summarization (2â€“3 sentences, official language)
- Suggested officer first action
- Corruption-risk scoring (pattern signals: keywords, repeat contractor, repeat closure-reopen cycles, cluster of complaints after a project)
- Contractor-failure risk (complaints geo-linked to recent projects/contracts)
- Repeat-issue detection (same category + area recurring after "resolution")
- Escalation recommendation with reasoning
- Weekly AI-written government report (per department + government-wide)
- Quarterly policy recommendations for senior leaders

### Officer
- Work queue: assigned cases sorted by SLA time remaining; filters for urgency, status, category, area, deadline
- Case detail: citizen evidence gallery, AI summary + suggested action, location map, related/duplicate cases, full timeline
- Add progress update (text + photos), visible to citizen
- Upload resolution proof (photo required for physical-work categories)
- Request transfer to another department (with reason; dept admin approves)
- Request escalation for complex/blocked cases
- SLA countdown on every card; overdue cases pinned red
- Mark resolved â†’ goes to dept-admin approval, then citizen verification window

### Department Admin
- Unassigned queue with AI-suggested officer (by area + workload + category skill tags)
- Assign / reassign; bulk assign
- Department performance: open/overdue counts, avg resolution time, per-officer load and closure quality (reopen rate)
- SLA rule editor per category (target hours, escalation ladder)
- Approve/reject officer resolutions (reject returns to officer with note)
- Handle inbound escalations and transfer requests
- Department heatmap of open issues
- Manage officers (add, deactivate, set area/skill tags)

### Senior Leader (Command Center)
- Government-wide KPIs: open, resolved, overdue, avg resolution time, satisfaction score â€” trends over time
- League table: departments ranked by SLA compliance and satisfaction
- Live heatmap with layers: all issues / critical / overdue / risk-flagged
- Risk feed: corruption-risk alerts, contractor-failure alerts, repeat-failure zones â€” each linked to underlying (anonymized-reporter) case evidence
- AI weekly briefing (Claude): what got worse, what got better, top 5 recommended actions
- Drill-down: region â†’ department â†’ category â†’ case list (read-only)
- One-click direct escalation with directive note (lands on dept admin with leader flag)

### Public Transparency Dashboard (no login)
- Totals: reported / resolved / pending / avg resolution days
- Department scoreboard (SLA %, avg days, satisfaction)
- Area heatmap (grid-aggregated, no exact points, min-count threshold)
- Monthly trend charts
- Public project progress list with contractor performance indicator (on-time %, complaint density near project) â€” contractor names shown, no personal data ever
- Methodology page explaining what is and isn't shown

### Super Admin
- User management (roles, activation, department binding)
- Department & category CRUD; categoryâ†’department routing map
- SLA rule defaults; escalation ladder config
- AI rules: confidence thresholds, auto-assign on/off, duplicate radius, risk-flag sensitivity
- Public dashboard visibility toggles per widget
- Full audit log browser with filters and export
- Data retention & anonymization jobs config

## 7. MVP feature list (30 days â€” build this first)

1. Auth + profiles with roles (citizen, officer, dept admin, super admin)
2. Submit issue: text + category + photo(s) + map-pin location + urgency
3. Gemini triage Edge Function: category, department, urgency, summary, duplicate check â†’ `ai_analysis`
4. Auto-routing to department; dept admin assigns officer (AI-suggested assignee shown)
5. Officer queue + case detail + progress updates + resolution with photo proof
6. Dept admin approval of resolution; citizen notification + rating + reopen
7. SLA countdown + auto-escalation on breach (pg_cron)
8. Citizen tracking page + timeline
9. Basic dept admin dashboard (counts, overdue list, assign queue)
10. Audit log on every state change (DB trigger)
11. Anonymous corruption report (separate form, no identity, access-code tracking)
12. Minimal public stats page (4 counters + department table)

**Explicitly deferred from MVP:** voice, translation, video, WhatsApp/SMS, Claude weekly reports, contractor/project module, Looker embeds, senior-leader command center (a basic aggregate view stands in), multi-language UI.

## 8. Advanced future features (phase 2+)

- Voice complaints with Gemini transcription + auto-translation (phase 2, week 5â€“8 â€” it's mostly wiring)
- Claude weekly briefings, policy recommendations, escalation analysis
- Contractor/project registry + contractor-failure risk engine
- WhatsApp bot intake (biggest citizen-adoption lever in most regions) via WhatsApp Business API
- IVR phone intake for non-smartphone citizens
- Field-officer mobile PWA with offline capture
- Predictive maintenance: forecast issue hotspots from seasonal patterns
- Budget linkage: cost-of-resolution tracking per case/category
- Open Data API + civil-society read access
- Citizen "verify resolution" crowdsourcing (nearby citizens confirm a fix)
- RTI/FOIA-style document request workflow
- Multi-tenant: one deployment serving many municipalities

## 9. User journeys

**Citizen â€” Rekha reports a broken streetlight (2 minutes):**
Opens app â†’ "Report an issue" â†’ types "streetlight near the bus stand has been off for a week, unsafe at night" â†’ adds photo â†’ map auto-pins her location, she drags it 50m to the exact pole â†’ skips category (AI will fill) â†’ submits â†’ sees "Case CR-2026-004521 created. AI classified: Street Lighting â†’ Electrical Dept. Expected resolution: 72h." â†’ gets notified at assignment, at officer's progress note ("replacement scheduled Thursday"), and at resolution with the officer's photo â†’ rates 5 stars. If it goes dark again in a week, she reopens with one tap; the case is risk-flagged as a repeat failure.

**Citizen â€” anonymous corruption report:**
Chooses "Report corruption (anonymous)" â†’ warned clearly what anonymity means â†’ describes demand for bribe at a permit office, attaches audio â†’ no login required; system generates access code `KX7-92QM-D4` shown once â†’ case routed to vigilance department with `is_anonymous=true`, reporter identity never captured â†’ she checks status later by entering case ID + access code.

**Officer â€” Suresh's morning:**
Logs in â†’ queue shows 11 cases, 2 red (SLA < 12h) â†’ opens the streetlight case â†’ reads AI summary and suggested action ("verify pole ID, check feeder line; 3 similar reports within 300m suggest feeder fault, not single lamp") â†’ the 3 duplicates are already merged, so one fix closes four reports â†’ posts progress update â†’ after the repair uploads photo proof â†’ marks resolved â†’ dept admin approves â†’ citizen notified.

**Department Admin â€” Meena's control room:**
Dashboard shows 34 unassigned (AI-suggested assignees pre-filled â€” she bulk-accepts 30, hand-routes 4), 6 overdue (2 auto-escalated overnight), one officer at 2.3Ã— median load (rebalances), one resolution rejected (proof photo shows incomplete work â€” returns to officer), one transfer request approved to Water Dept. Reviews weekly SLA compliance: 87%, up 4 points.

**Senior Leader â€” Commissioner's Monday:**
Command center â†’ satisfaction 3.9 (â–²0.2), overdue down 12% â†’ risk feed shows contractor-failure alert: 23 road complaints clustered on segments resurfaced by Contractor X in the last 90 days â†’ opens Claude's weekly briefing: "Recommend independent quality audit of Contractor X works before next payment milestone; recommend 2 additional electrical crews in Ward 14 where lighting SLA compliance is 41% vs 88% citywide" â†’ direct-escalates the contractor issue to PWD admin with a directive note. Every action is in the audit log.

**Public Viewer:** opens the public URL â†’ sees 12,482 issues resolved this year, avg 4.2 days, Water Dept slipping, own ward's heatmap â†’ trust comes from seeing pending numbers published too.

**Super Admin:** onboards a new "Parks" department, maps 3 categories to it, sets 120h SLA, adds the dept admin account, checks the audit log of yesterday's role changes, tunes duplicate-detection radius from 200m to 150m after false merges.

## 10. Database schema (Supabase / Postgres)

Conventions: all tables have `id uuid primary key default gen_random_uuid()`, `created_at timestamptz default now()`; `updated_at` via trigger. `auth.users` is Supabase-managed. Human-readable case number `CR-YYYY-NNNNNN` generated by sequence.

```
profiles                 -- 1:1 with auth.users
  id uuid PK -> auth.users.id
  full_name, phone, avatar_url
  role text CHECK (role IN ('citizen','officer','dept_admin','senior_leader','super_admin'))
  department_id uuid FK -> departments (NULL for citizens/leaders)
  preferred_language text default 'en'
  is_active bool default true

departments
  id, name, code (unique), description
  parent_id uuid FK -> departments (hierarchy)
  contact_email, is_active

categories
  id, name, description
  department_id FK -> departments          -- routing guardrail
  default_sla_hours int
  requires_photo_proof bool default false
  is_active

officers                 -- officer-specific attributes (profile row is the identity)
  id, profile_id FK -> profiles (unique)
  department_id FK -> departments
  skill_tags text[]                        -- category codes they handle
  service_area geography(Polygon)          -- optional
  max_active_cases int default 25

cases                    -- the core entity
  id, case_number text unique              -- CR-2026-000123
  citizen_id uuid FK -> profiles NULL      -- NULL when anonymous
  is_anonymous bool default false
  anonymous_access_code_hash text          -- bcrypt; code shown once, never stored plain
  title, description text
  original_language text, translated_description text
  category_id FK -> categories             -- AI-set, admin-overridable
  department_id FK -> departments
  urgency text CHECK (IN ('low','medium','high','critical'))
  status text CHECK (IN ('submitted','triaged','assigned','in_progress',
                         'pending_approval','resolved','closed','reopened','rejected'))
  location_id FK -> locations
  sla_due_at timestamptz
  duplicate_of uuid FK -> cases NULL       -- merged-into pointer
  upvote_count int default 0
  resolved_at, closed_at timestamptz
  reopen_count int default 0
  -- No DELETE: revoke DELETE from all roles; status 'rejected' + audit instead.

locations
  id, case_id FK -> cases
  point geography(Point) NOT NULL          -- PostGIS
  address_text, ward text, district text, pincode text
  geohash6 text                            -- for public grid aggregation

attachments
  id, case_id FK, update_id FK -> case_updates NULL
  uploaded_by FK -> profiles NULL          -- NULL for anonymous
  storage_path text                        -- Supabase Storage (private bucket)
  kind text CHECK (IN ('photo','video','audio','document'))
  is_resolution_proof bool default false
  ai_metadata jsonb                        -- EXIF-stripped flag, moderation result

case_assignments         -- history-preserving assignment log
  id, case_id FK, officer_id FK -> officers
  assigned_by FK -> profiles
  assigned_at, unassigned_at timestamptz NULL
  reason text                              -- 'initial','reassign','transfer','escalation'
  is_current bool

case_updates             -- append-only timeline
  id, case_id FK
  author_id FK -> profiles NULL
  author_role text
  update_type text CHECK (IN ('status_change','progress_note','citizen_comment',
                              'transfer_request','resolution_submitted','approval',
                              'rejection','reopen','escalation','system'))
  old_status, new_status text NULL
  body text
  visibility text CHECK (IN ('public','internal')) default 'public'

sla_rules
  id, department_id FK, category_id FK
  target_hours int
  escalation_after_hours int
  escalation_ladder jsonb                  -- [{level:1, notify:'dept_admin'},{level:2,...}]
  active_from date

escalations
  id, case_id FK
  level int, triggered_by text CHECK (IN ('auto_sla','officer','dept_admin','senior_leader','ai'))
  triggered_by_profile FK -> profiles NULL
  reason text, directive text NULL
  status text CHECK (IN ('open','acknowledged','resolved'))
  resolved_at

feedback
  id, case_id FK (unique per closure cycle), citizen_id FK NULL
  rating int CHECK (1..5), comment text
  reopen_requested bool default false

ai_analysis
  id, case_id FK
  model text                               -- 'gemini-2.x','claude-fable-5'
  analysis_type text CHECK (IN ('triage','duplicate','risk','escalation','weekly_report'))
  input_hash text
  output jsonb                             -- full structured result
  category_confidence numeric, urgency_score numeric
  suggested_department_id FK NULL, suggested_officer_action text
  duplicate_candidates uuid[]
  created_at

risk_flags
  id, case_id FK NULL, contractor_id FK NULL, area_geohash text NULL
  flag_type text CHECK (IN ('corruption','contractor_failure','repeat_issue','sla_pattern'))
  severity text CHECK (IN ('low','medium','high'))
  evidence jsonb                           -- case ids, stats, AI reasoning
  status text CHECK (IN ('open','under_review','confirmed','dismissed'))
  reviewed_by FK -> profiles NULL

public_projects
  id, name, department_id FK, contractor_id FK
  description, budget numeric, status
  start_date, planned_end_date, actual_end_date
  area geography(Polygon) NULL

contractors
  id, name, registration_no, contact
  performance_score numeric               -- computed nightly

contracts
  id, contractor_id FK, project_id FK, department_id FK
  value numeric, signed_date, terms_summary text

notifications
  id, recipient_id FK -> profiles
  case_id FK NULL
  channel text CHECK (IN ('in_app','email','sms','whatsapp'))
  template text, payload jsonb
  sent_at, read_at timestamptz NULL

audit_logs               -- append-only; INSERT-only for service role, no UPDATE/DELETE ever
  id bigserial, actor_id uuid NULL, actor_role text
  action text                              -- 'case.status_change','user.role_change',...
  entity_type text, entity_id uuid
  before jsonb, after jsonb
  ip_hash text, created_at
```

**Key relationships:** `cases` is the hub â€” 1:N to `case_updates`, `attachments`, `case_assignments`, `escalations`, `ai_analysis`, `risk_flags`; N:1 to `categories`, `departments`, `locations` (1:1 actually), `profiles` (citizen). `categories.department_id` is the routing guardrail: Gemini proposes a category; the department comes from the mapping table, so AI can never route to a nonexistent department. `duplicate_of` self-reference merges duplicates while preserving every original report (upvote_count on the parent).

**Integrity rules enforced in DB:** trigger writes `audit_logs` + `case_updates` on every `cases.status` change; `REVOKE DELETE` on `cases`, `case_updates`, `audit_logs`, `attachments` for all client roles; status transitions validated by trigger (e.g. `resolved` requires an `is_resolution_proof` attachment when `categories.requires_photo_proof`).

## 11. API / backend function plan (Supabase Edge Functions)

Direct table access via RLS handles most reads and simple writes. Edge Functions (Deno, service-role key server-side only) handle anything involving AI keys, multi-table transactions, or privileged transitions:

| Function | Trigger | What it does |
|---|---|---|
| `submit-case` | POST from app | Validates input, strips EXIF GPS from images into `locations` then removes it, creates `cases`+`locations`+`attachments` in a transaction, generates case_number, enqueues triage. For anonymous: generates access code, stores bcrypt hash, returns code once. |
| `triage-case` | DB webhook on case insert (or queue) | Calls Gemini (structured JSON): category, urgency, summary, translation, duplicate candidates (after a pgvector similarity + PostGIS radius pre-filter). Writes `ai_analysis`, sets category/department/urgency/sla_due_at, links duplicates below threshold for human confirm, above threshold auto-merge. Suggests officer (skill + area + load). Notifies dept admin + citizen. |
| `assign-case` | Dept admin action | Validates admin owns dept, closes previous assignment row, inserts new one, updates status, notifies officer + citizen. |
| `transition-case` | Officer/admin action | Single gatekeeper for all status changes: validates role + legal transition + proof requirements; writes update + audit; on `resolved`â†’ notifies citizen and opens 14-day verification window. |
| `sla-monitor` | pg_cron every 15 min | Finds breaches/approaching breaches â†’ creates `escalations` per ladder, bumps urgency, notifies. Also closes verification windows (auto-close after 14 days without reopen). |
| `risk-scan` | pg_cron nightly | Aggregates patterns (reopen cycles, geo-clusters near projects, keyword signals) â†’ calls Claude for risk assessment on candidates â†’ writes `risk_flags`. |
| `weekly-report` | pg_cron Monday 06:00 | Compiles per-dept + citywide stats â†’ Claude writes the leadership briefing â†’ stores + notifies leaders. |
| `transcribe-voice` (P2) | On audio upload | Gemini transcription + translation â†’ returns editable text. |
| `send-notification` | Internal | Fan-out to in-app + email (Resend/SES); SMS/WhatsApp adapters phase 2. |
| `public-stats` | Public GET, cached 15 min | Serves only pre-aggregated, k-anonymized numbers (see security doc). Backed by materialized views refreshed hourly. |
| `verify-anonymous` | Public POST | case_number + access code â†’ bcrypt compare â†’ returns status timeline only (no internal notes). Rate-limited. |
| `admin-ops` | Super admin | User/dept/category/SLA/AI-rule management with audit logging. |

**AI workflow (end-to-end, matches your 10 steps):**
1. `submit-case` stores everything (status `submitted`).
2. Webhook fires `triage-case` with text, category hint, location, attachment metadata (never raw files to start; image analysis optional per config).
3. Gemini returns structured JSON: `{category, confidence, urgency, urgency_reason, department_code, summary, translation, duplicate_candidate_ids, suggested_first_action}`.
4. If urgency=critical, corruption-related, or Gemini confidence < threshold â†’ Claude second-pass: escalation need, risk assessment, recommended handling. (For normal cases Claude runs only in nightly `risk-scan` â€” keeps cost and latency down.)
5. Both outputs land in `ai_analysis` (one row per analysis_type).
6. Case auto-moves to `triaged` with department + SLA set; dept admin sees AI-suggested officer; auto-assign optional per AI rules.
7. Notifications to citizen ("classified, routed, due byâ€¦") and dept admin/officer.
8. `sla_due_at` drives the countdown everywhere.
9. `sla-monitor` escalates on breach per ladder.
10. Dashboards read live tables/materialized views â€” no extra step needed.
