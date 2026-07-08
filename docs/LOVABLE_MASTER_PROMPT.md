# CivicResolve AI â€” Master Lovable Prompt (single paste)

Copy everything between the lines below into a new Lovable project **after connecting the Supabase integration**. If Lovable stalls partway, tell it "continue building the remaining pages from the spec above" â€” the spec is written so it can resume from any section.

---

# BUILD: CivicResolve AI

## 1. App name

**CivicResolve AI**

## 2. App purpose

A government issue-resolution and accountability platform. Citizens report public problems (potholes, water leaks, broken streetlights, garbage, corruption) with photos and map location. The system routes each complaint to the correct government department with a deadline (SLA). Officers resolve cases with photo proof, department admins assign work and approve resolutions, citizens track everything on a courier-style timeline and can rate or reopen cases, and the public sees anonymized performance statistics. An AI triage step (stubbed for now â€” see section 9) classifies, prioritizes, and de-duplicates complaints.

Core principle: **every complaint gets an owner, a deadline, and a permanent record.** Nothing can be deleted or silently closed.

## 3. User roles

Stored in `profiles.role`:

1. **citizen** â€” reports and tracks own issues (default role on signup)
2. **officer** â€” works cases assigned to them
3. **dept_admin** â€” manages one department: assigns officers, approves resolutions, sets SLA rules
4. **senior_leader** â€” read-only government-wide command center, can direct-escalate
5. **super_admin** â€” manages users, departments, categories, settings, audit logs
6. **public viewer** â€” not a login role; the `/public` and `/anonymous-report` pages work without authentication

After login, route by role: citizen â†’ `/app`, officer â†’ `/officer`, dept_admin â†’ `/admin`, senior_leader â†’ `/command`, super_admin â†’ `/system`. Build a shared `<RoleGuard>` component that protects each route group and redirects unauthorized users.

## 4. Pages

**Public (no auth):**
1. `/` â€” Landing: hero "Report a public problem. Track it to resolution.", 3-step how-it-works, live stats strip (total reported / resolved / avg resolution days), CTAs "Report an issue", "Track a complaint", "Public dashboard".
2. `/auth` â€” login/signup tabs (Supabase email auth).
3. `/public` â€” transparency dashboard (see section 8).
4. `/track` â€” enter a case number to see its public timeline; if the case is anonymous, also require the access code.
5. `/anonymous-report` â€” anonymous corruption reporting (see workflow 5).

**Citizen:**
6. `/app` â€” my cases as cards: case number, title, status badge, category, SLA countdown; filter by status; friendly empty state.
7. `/app/submit` â€” submission form (see workflow 1).
8. `/app/case/:id` â€” case detail: status header, vertical timeline of public updates, photo gallery, map thumbnail (lat/lng placeholder), rating widget when resolved, reopen button (â‰¤14 days after closure, requires reason).

**Officer:**
9. `/officer` â€” header stats (assigned to me, due in 24h, overdue, resolved this week) + case queue table sorted by SLA due date ascending with live countdown (amber <24h, red overdue); filters: urgency, status, category.
10. `/officer/case/:id` â€” left: case info, AI analysis panel, evidence gallery; right: actions â€” add progress update (text + photos), mark resolved (photo proof required when category demands it), request transfer (target dept + reason), request escalation. Full timeline including internal notes marked with a lock icon.

**Department admin:**
11. `/admin` â€” tabs: **Unassigned** (assign dropdown of dept officers + bulk assign), **All cases** (filterable table, detail view with reassign / approve resolution / reject with note / override category & urgency), **Overdue & Escalations** (acknowledge/resolve escalations, approve/deny transfer requests), **Officers** (list with active case count, avg resolution days, reopen rate; add/deactivate), **SLA rules** (editable category â†’ target hours, escalation hours).

**Senior leader:**
12. `/command` â€” government-wide KPI row with week-over-week deltas; department league table (open, overdue %, SLA compliance %, avg satisfaction, sortable); risk flags feed; "Weekly AI Briefing" card (renders latest ai_analysis of type weekly_report, placeholder text for now); read-only case drill-down with an "Escalate with directive" button.

**Super admin:**
13. `/system` â€” tabs: Users (change role, activate/deactivate, bind to department), Departments (CRUD), Categories (CRUD, department mapping, SLA default, requires_photo_proof toggle), AI Rules (settings form: auto_assign toggle, duplicate_radius_m, confidence_threshold), Public Dashboard (widget visibility toggles), Audit Log (paginated, filter by actor/action/entity, CSV export).

## 5. Database tables (Supabase migration â€” enable RLS on every table)

All tables: `id uuid primary key default gen_random_uuid()`, `created_at timestamptz default now()`.

- **profiles** â€” id (FK auth.users), full_name, phone, role text check in ('citizen','officer','dept_admin','senior_leader','super_admin') default 'citizen', department_id FK departments null, is_active bool default true
- **departments** â€” name, code unique, description, contact_email, is_active
- **categories** â€” name, department_id FK, default_sla_hours int, requires_photo_proof bool default false, is_active
- **officers** â€” profile_id FK profiles unique, department_id FK, skill_tags text[], max_active_cases int default 25
- **cases** â€” case_number text unique (format CR-2026-000001, generated by trigger/sequence), citizen_id FK profiles null, is_anonymous bool default false, anonymous_access_code_hash text null, title, description, category_id FK, department_id FK, urgency text check in ('low','medium','high','critical') default 'medium', status text check in ('submitted','triaged','assigned','in_progress','pending_approval','resolved','closed','reopened','rejected') default 'submitted', lat numeric, lng numeric, address_text, ward, sla_due_at timestamptz, duplicate_of FK cases null, upvote_count int default 0, resolved_at, closed_at, reopen_count int default 0
- **attachments** â€” case_id FK, update_id FK case_updates null, uploaded_by FK profiles null, storage_path, kind check in ('photo','video','audio','document'), is_resolution_proof bool default false
- **case_assignments** â€” case_id FK, officer_id FK officers, assigned_by FK profiles, assigned_at, unassigned_at null, reason, is_current bool default true
- **case_updates** â€” case_id FK, author_id FK profiles null, author_role text, update_type check in ('status_change','progress_note','citizen_comment','transfer_request','resolution_submitted','approval','rejection','reopen','escalation','system'), old_status, new_status, body text, visibility check in ('public','internal') default 'public'
- **sla_rules** â€” department_id FK, category_id FK, target_hours int, escalation_after_hours int
- **escalations** â€” case_id FK, level int default 1, triggered_by check in ('auto_sla','officer','dept_admin','senior_leader','ai'), triggered_by_profile FK null, reason, directive null, status check in ('open','acknowledged','resolved') default 'open'
- **feedback** â€” case_id FK, citizen_id FK null, rating int check between 1 and 5, comment, reopen_requested bool default false
- **ai_analysis** â€” case_id FK null, analysis_type check in ('triage','duplicate','risk','escalation','weekly_report'), model text, output jsonb, category_confidence numeric, suggested_officer_action text
- **risk_flags** â€” case_id FK null, flag_type check in ('corruption','contractor_failure','repeat_issue','sla_pattern'), severity check in ('low','medium','high'), evidence jsonb, status check in ('open','under_review','confirmed','dismissed') default 'open'
- **notifications** â€” recipient_id FK profiles, case_id FK null, template text, payload jsonb, read_at null
- **audit_logs** â€” actor_id uuid null, actor_role text, action text, entity_type text, entity_id uuid, before jsonb, after jsonb

Storage: private bucket `case-media` for all uploads.

Triggers: (a) generate case_number on insert; (b) on every cases.status change insert a case_updates row of type status_change AND an audit_logs row; (c) block DELETE on cases, case_updates, attachments, and audit_logs entirely.

## 6. Role-based permissions (enforce with RLS, not just UI)

- **cases SELECT:** citizen â†’ own rows (citizen_id = auth.uid()); officer â†’ rows where they hold the current assignment; dept_admin â†’ rows in their department; senior_leader and super_admin â†’ all rows. Anonymous cases: never expose citizen_id (it is null anyway).
- **cases INSERT:** authenticated citizens create their own (citizen_id = auth.uid(), status 'submitted'). Anonymous inserts go through the anonymous edge function only.
- **cases UPDATE:** officers may update only assigned cases and only via the allowed workflow actions; dept_admin only their department; citizens cannot update cases directly (they act via feedback and reopen).
- **case_updates:** readable per the same case visibility, and citizens see only visibility='public'. Insert allowed for the case's current officer, its dept_admin, and the citizen (type citizen_comment only).
- **attachments:** same visibility as parent case; signed URLs from the private bucket.
- **feedback INSERT:** only the case's citizen, only when status = 'resolved' or 'closed'.
- **notifications:** recipient_id = auth.uid() only.
- **profiles:** users read/update own row but can NEVER change their own role or department (enforce in RLS with a check); super_admin manages all.
- **sla_rules, categories, departments:** read for all authenticated; write dept_admin (own dept SLA rules only) and super_admin.
- **audit_logs:** SELECT super_admin and senior_leader only; no client INSERT/UPDATE/DELETE (trigger-written).
- **risk_flags, ai_analysis:** SELECT dept_admin (own dept), senior_leader, super_admin.

## 7. Main workflows

**W1 â€” Submit a complaint (citizen):** `/app/submit` form: title (required, max 120), description (required), category dropdown with hint "Not sure? Leave blank â€” AI will classify", urgency segmented buttons (optional), location (lat/lng inputs + "Use my location" browser geolocation + address text), up to 5 photos to `case-media` with previews. On submit: create case (status 'submitted'), attachments, then call the `triage-case` placeholder (section 9), which sets category/department/urgency/sla_due_at and moves status to 'triaged'. Confirmation screen: big case number, "AI is analyzing your report", buttons "Track this case" / "Report another".

**W2 â€” Assignment (dept_admin):** Unassigned tab lists triaged dept cases. Admin picks an officer (dropdown shows each officer's current active case count) â†’ creates case_assignments row (is_current true, close any previous), status â†’ 'assigned', notification to officer and citizen.

**W3 â€” Resolution (officer â†’ admin â†’ citizen):** Officer sets 'in_progress', posts progress notes (visible to citizen). To resolve: upload proof photo (required if category.requires_photo_proof) â†’ status 'pending_approval'. Dept_admin approves â†’ 'resolved', resolved_at set, citizen notified and shown rating widget; or rejects with a note â†’ back to 'in_progress'. Citizen rates 1â€“5, or reopens within 14 days with a reason â†’ status 'reopened', reopen_count +1, back to the officer's queue flagged red. If no reopen after 14 days â†’ 'closed'.

**W4 â€” SLA & escalation:** sla_due_at = triage time + category default_sla_hours (or matching sla_rules row). Countdown chips everywhere a case appears. A scheduled job (or on-load check for MVP) finds cases past sla_due_at â†’ creates an escalations row (triggered_by 'auto_sla'), bumps urgency one level, notifies dept_admin. Officers and admins can also escalate manually; senior_leader escalations carry a directive note and show a "Leadership" badge.

**W5 â€” Anonymous corruption report:** `/anonymous-report`, no auth. Warning panel first: "This report is anonymous. We do not store your name, account, or contact. Save your access code â€” shown only once, cannot be recovered." Form: description (required), optional location and files; category locked to the corruption category. On submit: case with is_anonymous=true, citizen_id null; generate a random access code like `KX7-92QM-D4`, store only a hash, display the code once with copy and download-as-text buttons. `/track` for anonymous cases requires case number + access code and shows the public timeline only.

**W6 â€” Transfer:** officer requests transfer (target department + reason) â†’ case_update type transfer_request â†’ dept_admin approves (case moves department, back to that dept's unassigned queue) or denies with note.

## 8. Dashboard requirements

- **Citizen (`/app`):** case cards with status badges and SLA countdowns; filters; empty state.
- **Officer (`/officer`):** 4 stat cards; queue sorted by SLA urgency; live countdowns.
- **Dept admin (`/admin`):** KPI row â€” open, unassigned, overdue, avg resolution days (last 30d), SLA compliance % (resolved before deadline Ã· resolved); the 5 tabs from section 4.
- **Senior leader (`/command`):** government-wide KPIs with WoW deltas; department league table; risk feed; weekly briefing card; recharts line chart of submitted vs resolved by week.
- **Public (`/public`):** 4 big counters (reported, resolved, pending, avg resolution days), department scoreboard table, monthly trend line chart (recharts), methodology footer: "Statistics are aggregated and anonymized. No personal data, complaint text, or exact locations are shown." This page must query only aggregate counts â€” never render individual case titles, descriptions, or citizen data.

## 9. AI integration placeholders

Real AI comes later via Supabase Edge Functions with server-side keys. For now build clean seams:

- Create a `triage-case` edge function stub: input case_id; MOCK logic â€” if the citizen picked a category, keep it, else assign the seeded "Unclassified" category; set department from the category mapping; keep citizen urgency or default 'medium'; write an ai_analysis row: `{analysis_type:'triage', model:'mock', output:{summary: first 200 chars of description, suggested_first_action:'Visit the site and verify the reported issue.', confidence:0.5}}`; set sla_due_at; status â†’ 'triaged'. All submission paths call this function so swapping in Gemini later touches nothing else.
- Officer case page: "AI Analysis" panel rendering ai_analysis (summary, urgency reason, suggested first action, duplicate links) with a subtle "AI-generated â€” verify before acting" caption.
- Command center: "Weekly AI Briefing" card reading the latest ai_analysis of type weekly_report; seed one sample row so the card renders.
- Risk feed reads risk_flags; seed sample rows.
- NEVER put any AI API key or direct AI API call in frontend code.

## 10. UI design style

Clean, high-trust civic-tech: white background, deep blue primary `#1E40AF`, amber `#D97706` for SLA warnings, red `#DC2626` for overdue/critical, green `#059669` for resolved. Inter font, rounded-lg cards, generous whitespace, subtle shadows. Mobile-first for citizen and public pages; officer/admin/leader optimized for desktop tables. Status badge colors: submitted gray, triaged blue, assigned indigo, in_progress amber, pending_approval purple, resolved green, closed dark green, reopened red, rejected slate. Urgency chips: low gray, medium blue, high amber, critical red. Every list gets a loading skeleton and a helpful empty state; every action gets a toast.

## 11. Security rules

- RLS enabled on ALL tables with the policies in section 6 â€” the UI is never the only guard.
- Users can never change their own role or department_id.
- No hard deletes of cases, case_updates, attachments, or audit_logs â€” blocked at the database.
- Anonymous cases store no identity anywhere; access code stored only as a hash.
- `case-media` bucket is private; files served via signed URLs after case-visibility check.
- Citizens see only visibility='public' updates; internal notes never leak to citizen or public views.
- Public dashboard renders aggregates only â€” no names, no complaint text, no exact coordinates.
- Every status change, role change, assignment, approval, and escalation writes an audit_logs row.
- No AI or external API keys in frontend code.

## 12. Sample data (seed)

- **Departments (5):** Roads & Public Works (RPW), Water Supply (WTR), Electrical (ELC), Sanitation (SAN), Vigilance (VIG).
- **Categories (12):** Potholeâ†’RPW 96h (photo proof), Broken Footpathâ†’RPW 168h (photo proof), Water Leakâ†’WTR 48h, No Water Supplyâ†’WTR 24h, Sewage Overflowâ†’SAN 24h, Garbage Not Collectedâ†’SAN 24h, Streetlight Not Workingâ†’ELC 72h (photo proof), Exposed Electric Wireâ†’ELC 12h, Illegal Dumpingâ†’SAN 96h, Park Maintenanceâ†’RPW 168h, Corruption / Briberyâ†’VIG 240h, Unclassifiedâ†’RPW 72h.
- **Users:** 1 super_admin, 1 senior_leader, 2 dept_admins (RPW, WTR), 4 officers (2 RPW, 1 WTR, 1 ELC), 3 citizens.
- **Cases (~20)** spread across statuses: 3 submitted, 3 triaged, 4 assigned, 4 in_progress, 2 pending_approval, 3 resolved (2 with 4â€“5â˜… feedback), 1 reopened, plus 1 anonymous corruption case. Two cases overdue with open escalations. Realistic titles ("Streetlight pole 47 dark near Central Bus Stand"), lat/lng spread over one city area, timelines with 2â€“4 case_updates each.
- **Extras:** 1 weekly_report ai_analysis row with 3 short paragraphs of sample briefing text; 2 risk_flags (one repeat_issue medium, one contractor_failure high with evidence JSON); a mock triage ai_analysis row per triaged+ case.

## 13. MVP limitations (do NOT build these now)

No voice recording or transcription; no video upload (photos only); no translation or multi-language UI; no live Google Maps (lat/lng fields + geolocation button + static placeholder only); no real Gemini/Claude calls (mock triage stub only); no SMS/WhatsApp/email sending (in-app notifications table only); no contractor/public-project module; no Looker Studio embeds; no heatmap page; no officer mobile PWA. Leave clean extension seams for all of these â€” especially the triage function and the notifications table.

---

**End of prompt.** Build the foundation (auth, roles, tables, RLS, seed data, landing) first, then citizen flow, then officer, then admin, then command/public/system pages.
