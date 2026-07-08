# CivicResolve AI â€” Lovable Build Prompt (Section 14)

How to use: Lovable works best with an anchor prompt that sets the whole architecture, followed by incremental feature prompts. Paste **Prompt 1** into a new Lovable project with the Supabase integration connected, then run prompts 2â€“8 in order, testing between each. Do not paste everything at once â€” Lovable degrades on mega-prompts.

---

## Prompt 1 â€” Foundation (paste first)

```
Build "CivicResolve AI" â€” a government issue-resolution platform. Use Supabase
for auth, database, and storage (integration is connected).

DESIGN SYSTEM
- Clean civic-tech style: white background, deep blue primary (#1E40AF),
  amber accent for SLA warnings (#D97706), red for overdue/critical (#DC2626),
  green for resolved (#059669).
- Professional, high-trust government feel. Rounded-lg cards, generous
  whitespace, Inter font. Fully responsive, mobile-first for citizen pages.
- Status badges everywhere: submitted (gray), triaged (blue), assigned (indigo),
  in_progress (amber), pending_approval (purple), resolved (green),
  closed (dark green), reopened (red), rejected (slate).

AUTH & ROLES
- Supabase email auth. After signup create a row in `profiles` with
  role='citizen' by default.
- Roles: citizen, officer, dept_admin, senior_leader, super_admin.
- After login route by role: citizen â†’ /app, officer â†’ /officer,
  dept_admin â†’ /admin, senior_leader â†’ /command, super_admin â†’ /system.
- A shared <RoleGuard> component protects routes.

PAGES (create shells now, features come in later prompts)
1. "/" Landing: hero "Report a public problem. Track it to resolution.",
   3-step how-it-works, live public stats strip (total reported / resolved /
   avg days), CTA buttons "Report an issue" and "Track a complaint",
   link to public dashboard. No login required.
2. "/auth" login/signup with tabs.
3. "/app" citizen dashboard, "/app/submit", "/app/track", "/app/case/:id"
4. "/officer", "/officer/case/:id"
5. "/admin", "/admin/escalations"
6. "/command" senior leader
7. "/public" transparency dashboard (no auth)
8. "/map" heatmap page (no auth, anonymized)
9. "/system" super admin
10. "/anonymous-report" anonymous corruption reporting (no auth)

Create the Supabase tables via migration exactly as follows: [paste the schema
from BLUEPRINT.md Â§10 as SQL here â€” profiles, departments, categories,
officers, cases, locations, attachments, case_assignments, case_updates,
sla_rules, escalations, feedback, ai_analysis, risk_flags, notifications,
audit_logs. Enable RLS on all tables.]

Seed data: 5 departments (Roads & Public Works, Water Supply, Electrical,
Sanitation, Vigilance), 12 categories mapped to them with SLA hours
(pothole 96hâ†’Roads, water leak 48hâ†’Water, streetlight 72hâ†’Electrical,
garbage 24hâ†’Sanitation, corruption 240hâ†’Vigilance, etc.), one test user per
role.
```

## Prompt 2 â€” Citizen submission flow

```
Build the citizen issue-submission flow at /app/submit as a single scrollable
form with these fields:
- Title (required, max 120 chars)
- Description (required, textarea, live character count)
- Category dropdown (from categories table) with a prominent "Not sure? Leave
  blank â€” AI will classify it" hint
- Urgency selector (low/medium/high/critical) as segmented buttons, optional
- Location: embedded map (placeholder div for now with lat/lng inputs +
  "Use my location" via browser geolocation) + address text field
- Photo upload: up to 5 images to Supabase Storage bucket 'case-media'
  (private), with thumbnail previews and remove buttons
- Submit calls the `submit-case` edge function (POST, authenticated), NOT a
  direct table insert.
On success show a confirmation screen: big case number, "AI is analyzing your
report", expected next steps, and buttons "Track this case" / "Report another".

Also build /app (citizen dashboard): list of my cases as cards (case number,
title, status badge, category, submitted date, SLA due date with countdown),
filter by status, empty state encouraging first report.

And /app/case/:id: case detail with vertical timeline of case_updates
(public visibility only), attachment gallery, status header, map thumbnail.
When status='resolved': show rating widget (1â€“5 stars + comment â†’ feedback
table) and a "Reopen" button that requires a reason (creates a case_update
of type 'reopen'). When closed >14 days hide reopen.
```

## Prompt 3 â€” Anonymous corruption reporting

```
Build /anonymous-report (no auth):
- Warning panel first: "This report is anonymous. We do not store your name,
  account, or contact. Save your access code â€” it is shown only once and
  cannot be recovered."
- Form: description (required), location (optional), category locked to
  corruption types, file upload allowed.
- Submits to `submit-case` edge function with anonymous=true. Response shows
  case number + one-time access code in a copy-to-clipboard panel with a
  download-as-text button.
- /app/track works logged out: input case number; if the case is anonymous,
  also require the access code (verified via `verify-anonymous` edge
  function). Show the public timeline only.
```

## Prompt 4 â€” Officer workspace

```
Build /officer:
- Header stats: assigned to me, due in 24h, overdue, resolved this week.
- Case queue table sorted by sla_due_at ascending: case number, title,
  category, urgency badge, status, SLA countdown (live, turns amber <24h,
  red when overdue), location ward. Filters: urgency, status, category.
- Only cases where I am the current assignee (case_assignments.is_current
  and officer = me).

Build /officer/case/:id:
- Left: full case info, AI panel (from ai_analysis: summary, urgency reason,
  suggested first action, duplicate links), evidence gallery, map.
- Right: action panel â€”
  - "Add progress update" (text + optional photos â†’ case_updates type
    progress_note, visible to citizen)
  - "Mark resolved": requires at least one photo upload flagged
    is_resolution_proof when the category requires it; calls `transition-case`
    edge function with new_status='pending_approval'
  - "Request transfer" (target department + reason)
  - "Request escalation" (reason)
- Full timeline including internal notes (visibility='internal' shown with a
  lock icon).
All status changes go through the `transition-case` edge function, never
direct table updates.
```

## Prompt 5 â€” Department admin

```
Build /admin (dept_admin sees only their department's data):
- KPI row: open, unassigned, overdue, avg resolution days (30d), SLA
  compliance %.
- Tab "Unassigned": queue with AI-suggested officer pre-selected in an assign
  dropdown (officers of this department), Assign button per row + bulk assign.
  Calls `assign-case` edge function.
- Tab "All cases": filterable table, click-through to a case detail view with
  admin actions: reassign, approve resolution (â†’ resolved), reject resolution
  (requires note, â†’ back to in_progress), override category/urgency.
- Tab "Overdue & Escalations": escalations list with acknowledge/resolve
  actions; transfer requests with approve/deny.
- Tab "Officers": officer list with active case count, avg resolution time,
  reopen rate; add/deactivate officer.
- Tab "SLA rules": editable table of category â†’ target hours, escalation
  hours for this department.
```

## Prompt 6 â€” Command center + public dashboard

```
Build /command (senior_leader, read-mostly):
- Government-wide KPI row with week-over-week deltas.
- Department league table: rank, department, open, overdue %, SLA compliance,
  avg satisfaction â€” sortable, red/green delta arrows.
- Risk feed panel: risk_flags list (type icon, severity, one-line evidence
  summary, status) with drill-in.
- "Weekly AI Briefing" card rendering the latest weekly_report from
  ai_analysis as formatted sections.
- Direct escalation: from any case drill-down, a "Escalate with directive"
  button (creates escalation with triggered_by='senior_leader' and a
  directive note).

Build /public (no auth):
- Big counters: reported, resolved, pending, avg resolution days.
- Department scoreboard table.
- Monthly trend line chart (submitted vs resolved) using recharts.
- All data from the `public-stats` edge function only â€” never query cases
  directly from this page.
- Methodology footer explaining anonymization.
```

## Prompt 7 â€” Super admin

```
Build /system (super_admin):
- Tabs: Users (role management, activate/deactivate, bind to department),
  Departments (CRUD), Categories (CRUD + department mapping + SLA default +
  requires_photo_proof toggle), AI Rules (thresholds form: auto-assign
  toggle, duplicate radius meters, confidence threshold, daily AI budget cap),
  Public Dashboard (visibility toggles per widget), Audit Log (paginated
  table with actor/action/entity filters and CSV export).
All mutations via `admin-ops` edge function.
```

## Prompt 8 â€” Notifications & polish

```
- In-app notification bell: unread count from notifications table, dropdown
  list, mark-as-read, click-through to case.
- Realtime: subscribe to case_updates for the open case detail page so the
  timeline updates live (Supabase Realtime).
- Toasts on all actions. Loading skeletons on all dashboards. Error
  boundaries. Empty states with helpful copy on every list.
- Accessibility pass: labels on all inputs, focus states, color contrast.
```

---

**After Lovable scaffolds the UI**, implement the Edge Functions (`submit-case`, `triage-case`, `transition-case`, `assign-case`, `sla-monitor`, `public-stats`, `verify-anonymous`, `admin-ops`) per [BLUEPRINT.md Â§11](BLUEPRINT.md) and the RLS policies per [SECURITY_GOVERNANCE_ROADMAP.md](SECURITY_GOVERNANCE_ROADMAP.md) â€” write these yourself or with Claude Code rather than trusting Lovable to get security-critical code right, then wire the UI calls to them.
