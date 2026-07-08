# CivicResolve AI â€” Security, Governance, Launch & Roadmap (Sections 20â€“27)

## 20. Security and privacy plan

**Key handling**
- All AI/Maps-server/notification keys live only in Edge Function secrets. The browser gets: Supabase anon key (safe by design with RLS) and a referrer-restricted Maps JS key. CI secret-scans the frontend bundle.

**Access control (defense in depth â€” three layers)**
1. RLS policies on every table (see INTEGRATIONS.md Â§15) â€” even a compromised client can only read what its role allows.
2. Edge Functions re-validate role + ownership before privileged writes; all state changes go through `transition-case`.
3. UI RoleGuards â€” convenience only, never trusted.

**Anonymous reporter protection (strongest guarantee in the system)**
- `citizen_id` is never written for anonymous cases â€” anonymity by *absence of data*, not by access control.
- Access code: generated client-visible once, stored only as bcrypt hash. Unrecoverable by design; the UI says so.
- Edge Function for anonymous submission does not log IP with the case; rate limiting uses a salted, rotating IP hash held separately for 24h only.
- Attachments from anonymous reports get EXIF fully stripped (GPS, device serial) server-side before storage.
- Internal notes on vigilance cases default to `visibility='internal'`.

**Immutability & audit**
- `audit_logs`: INSERT-only (no UPDATE/DELETE grants for anyone including service role via a `BEFORE` trigger that raises). Nightly export to WORM storage (e.g., GCS bucket with retention lock) so even a DB admin can't rewrite history.
- `cases`/`case_updates`: `REVOKE DELETE`; corrections are new rows.
- Every role change, SLA edit, resolution approval, escalation, and AI-rule change is audited with before/after JSON.

**Data protection**
- EXIF stripped from all uploads; PII patterns (phone numbers, ID numbers) in public-visible text auto-masked before public exposure.
- TLS everywhere; encryption at rest (Supabase default); DB backups with tested restore.
- Data residency: verify hosting-region legality before pilot (often the deal-breaker for government procurement â€” decide early, see Â§26).
- Retention policy: personal identifiers separable from case statistics; configurable anonymize-after-N-years job.

**Application security**
- Rate limiting on submit endpoints (per-user and per-IP) against spam floods.
- File upload validation: type allowlist, size caps, image re-encode server-side (kills embedded payloads), malware scan if budget allows.
- Prompt-injection defense: complaint text fenced in prompts, models instructed to ignore embedded instructions, AI output validated against schema + code-side guardrails (department from mapping table, status transitions whitelisted). AI never directly mutates case state â€” Edge Function code does, after validation.
- Admin actions require recent re-auth for destructive-ish operations (role changes, dept deletion).
- Pre-launch: independent penetration test; RLS test suite (a CI job that logs in as each role and asserts exactly what's visible â€” this is your single highest-value security test).

## 21. Public transparency plan

- **Default-public aggregates:** totals, resolution rates, times, department scoreboard, category trends, area heatmap (geohash cells, kâ‰¥3, no exact points), project/contractor performance.
- **Never public:** citizen identity, free-text descriptions, exact locations, photos, officer names (department-level accountability publicly; individual accountability internally), anything about anonymous reports beyond category-level counts.
- **Anti-gaming:** publish reopen rate and satisfaction next to resolution rate â€” closing cases falsely makes the public numbers *worse*, aligning incentives.
- **Methodology page:** what's counted, how anonymization works, data freshness, known limitations. Transparency about the transparency.
- **Monthly open-data drop:** CSV of anonymized aggregates under an open license â€” invites civil-society scrutiny, which is the point.
- **Governance:** widget-level visibility toggles (super admin) so a government can start conservative and open up â€” but the platform's default posture is open, and toggling a widget off is itself an audited action.

## 22. Government adoption strategy

1. **Sell to the leader, deliver to the officer.** The buyer is a commissioner/collector who wants the command center and public-trust story; the daily users are officers. Demo the command center to leadership; co-design the officer queue with actual field officers so it *reduces* their paperwork (auto-generated reports, evidence in one place) rather than adding surveillance.
2. **Land on one visible pain.** Enter with the categories that are high-volume, low-politics, photo-verifiable: potholes, streetlights, garbage. Corruption reporting and contractor analytics come after trust is established â€” leading with them triggers institutional antibodies.
3. **Champion + mandate.** You need one senior champion (the commissioner) and one written directive making the platform the official channel for the pilot categories. Without the mandate, officers ignore it; without the champion, the mandate never issues.
4. **Fit the accountability framing carefully.** Position dashboards as "helps your department show its good work" (SLA compliance up = public credit via the transparency dashboard), not "catches your people." The public scoreboard gives good departments something to win.
5. **Procurement reality:** offer a pilot MOU (free/cheap, 90 days, one zone) that sidesteps full tender processes; use pilot results to justify the tendered contract. Have data-residency and security documentation ready â€” it's asked for on day one.
6. **Integration posture:** export APIs and CSV from day one; governments fear lock-in. Promise (and deliver) that their data is theirs.

## 23. Pilot launch strategy (90 days, one municipality)

- **Scope:** one city zone/ward cluster (~50â€“150k residents), 4 departments, 8â€“12 categories, 15â€“30 officers.
- **Phase A (weeks 1â€“3) â€” internal:** onboard departments, train officers (1-hour session + WhatsApp support group), seed SLA rules with realistic targets agreed by dept admins (targets they set are targets they defend), dry-run with staff-submitted real issues.
- **Phase B (weeks 4â€“8) â€” soft public launch:** announce via municipal channels + posters with QR codes at the actual problem sites (bus stops, markets); local press story angle: "track your complaint like a courier." Target: 300+ real reports.
- **Phase C (weeks 9â€“12) â€” accountability on:** public dashboard goes live, weekly Claude briefing to the commissioner starts, first monthly public report published.
- **Success metrics (agree with the champion up front):** â‰¥60% of pilot-category complaints arriving via platform by week 12; median resolution time down 25% vs baseline; â‰¥70% citizen satisfaction (rating â‰¥4); â‰¥90% of cases with SLA outcome recorded; zero anonymity breaches; commissioner uses the briefing in at least one staff meeting per week (ask them).
- **Feedback loops:** weekly officer standup notes â†’ backlog; in-app citizen micro-survey; watch the human-triage queue to tune Gemini thresholds on real local language data.
- **Kill risks early:** if officers double-enter into a legacy system, get the directive amended (single system of record) by week 4 â€” dual entry kills pilots.

## 24. Monetization / sustainability model

Government SaaS â€” the customer is the government, never the citizen (citizen-side must stay free forever; charging citizens to report problems destroys the mission and adoption).

- **Tier 1 â€” Pilot:** free/nominal 90-day pilot (customer-acquisition cost).
- **Tier 2 â€” Municipal license:** annual SaaS per municipality, banded by population (e.g., small ULB / city / metro). Includes hosting, standard AI quota, public dashboard, support.
- **Tier 3 â€” State/Province:** multi-tenant deployment across municipalities + state-level command center; per-municipality pricing with volume discount.
- **Add-ons:** WhatsApp/IVR intake channel, advanced analytics pack (contractor risk, predictive hotspots), on-premise/in-country dedicated hosting, integration services (legacy ERP/e-gov), training & change management.
- **Pass-through costs:** AI tokens and SMS metered with a generous included quota â€” protects margin from usage spikes.
- **Alternative sustainability paths** (if not a company): CSR/philanthropy grants (civic-tech funders like Omidyar, Luminate, national digital-mission funds), or open-source core + paid hosting/support (strong fit for government trust and procurement).
- **Unit economics to watch:** Gemini flash triage is fractions of a cent per case; Claude weekly/risk work is dollars per week per city; Maps is the cost to police. AI+Maps should stay under ~5% of license price.

## 25. 30-day development roadmap

**Week 1 â€” Foundation (days 1â€“7)**
- D1â€“2: Supabase project, extensions, full schema migration, seed data; Lovable Prompt 1 (foundation + auth + shells).
- D3â€“4: RLS policies + the role-based RLS test suite; auth flows for all roles.
- D5â€“7: Lovable Prompt 2 (citizen submit + dashboard + case detail); `submit-case` Edge Function; storage bucket + signed URLs.

**Week 2 â€” Case lifecycle (days 8â€“14)**
- D8â€“9: `triage-case` with Gemini (category/urgency/summary/duplicates); prototype prompt in AI Studio with 20 sample complaints first.
- D10â€“11: Officer workspace (Prompt 4); `transition-case` with transition guard + proof requirement.
- D12â€“13: Dept admin dashboard (Prompt 5); `assign-case`; approval/rejection flow.
- D14: End-to-end walkthrough: submit â†’ triage â†’ assign â†’ progress â†’ resolve â†’ approve â†’ rate. Fix the seams.

**Week 3 â€” Accountability engine (days 15â€“21)**
- D15â€“16: SLA engine: `sla_due_at` on triage, `sla-monitor` cron, escalations + ladder, countdown UI.
- D17: Reopen flow + feedback; audit triggers on everything; verify audit log completeness.
- D18â€“19: Anonymous corruption channel (Prompt 3) + `verify-anonymous`; EXIF stripping; anonymity review.
- D20â€“21: Notifications (in-app + email via Resend); Realtime timeline updates.

**Week 4 â€” Visibility & hardening (days 22â€“30)**
- D22â€“23: Public stats page + `public-stats` with materialized views + k-anonymity; Maps: submit-form pin, reverse geocoding, admin map view.
- D24â€“25: Basic command-center view (KPIs + dept league + risk list); first Claude integration: `weekly-report` (even if leaders are future users, the Monday email demos brilliantly).
- D26â€“27: Super admin panel (Prompt 7); AI-rules config wired to triage thresholds.
- D28: Security pass: RLS suite green for all roles, rate limits, upload validation, secret scan of bundle.
- D29: Seed a realistic demo dataset (200 cases across statuses/areas); polish pass (Prompt 8).
- D30: Full demo run-through per role; deploy; write the pilot one-pager.

Deliberately excluded (schedule killers for a 30-day build): voice, translation UI, WhatsApp, Looker embeds, contractor module, multi-language UI. All are phase 2.

## 26. Risks and solutions

| # | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| 1 | AI misclassification routes cases wrongly, eroding trust | High early | Medium | Confidence threshold â†’ human triage queue; dept admin override (1 click, feeds tuning data); categoryâ†’dept mapping table caps blast radius |
| 2 | Officers game the system (false closures) | High | High | Photo proof requirements; citizen verification window + reopen; reopen rate published on dashboards; admin approval step |
| 3 | Department resistance / non-adoption | High | Fatal | Champion + written mandate (Â§22); officer co-design; frame as credit engine not surveillance; make it less work than the old process |
| 4 | Anonymity breach of a corruption reporter | Low | Catastrophic | Anonymity by data-absence design; no IP-case linkage; EXIF stripping; pre-launch privacy review; treat as a release-blocking test |
| 5 | Complaint spam / fake reports | Medium | Medium | Rate limits; account verification for non-anonymous; duplicate merge absorbs pile-ons; officer "invalid" disposition with audit |
| 6 | Data residency / procurement blocks deployment | Medium | High | Decide hosting region before pilot; self-hosted Supabase path documented; security docs pack prepared early |
| 7 | AI cost blowout | Medium | Medium | Flash-tier for volume, Claude only where it earns it; daily budget circuit breaker; caching; token metrics per function |
| 8 | Political backlash from public dashboard (numbers look bad) | Medium | High | Start dashboard at pilot scope; frame around improvement trends; methodology page; leader sees numbers before public (weekly briefing precedes monthly publication) |
| 9 | Corruption-risk flags misused politically or unfairly | Medium | High | Human confirmation required before any flag is "confirmed"; role/office not individual names; flags are leads, never verdicts â€” stated in UI |
| 10 | Lovable-generated code weak on security-critical paths | High | High | Treat Lovable output as UI scaffold; hand-write RLS + Edge Functions; RLS test suite in CI; pen test before public launch |
| 11 | SLA targets set unrealistically â†’ everything overdue â†’ learned helplessness | Medium | Medium | Dept admins set initial targets from their own baseline; review at week 4; escalation ladder tuned to signal, not spam |
| 12 | Citizen adoption stalls (no reports) | Medium | High | QR posters at problem sites; visible early wins publicized; track-like-a-courier UX; WhatsApp channel in phase 2 |

## 27. Final recommended MVP scope

Build exactly this, in this order, and say no to everything else until it ships:

1. **Auth + 4 roles** (citizen, officer, dept admin, super admin) with RLS enforced and tested.
2. **Citizen submit** (text + photos + map pin + optional category/urgency) and **case tracking** with timeline.
3. **Gemini triage**: category, department routing via mapping table, urgency, summary, duplicate detection â€” with human-triage fallback queue.
4. **Officer queue and case workspace** with progress updates and photo-proof resolution.
5. **Dept admin**: assignment (AI-suggested), approval/rejection, overdue view, SLA rule editor.
6. **SLA engine**: deadlines, live countdowns, auto-escalation ladder.
7. **Citizen verification loop**: rating + 14-day reopen.
8. **Anonymous corruption channel** with access-code tracking and anonymity-by-absence.
9. **Audit log on every state change**, delete-proof case history.
10. **Minimal public stats page** (4 counters + department scoreboard, k-anonymized).

**Success bar:** a real complaint travels submit â†’ AI triage â†’ assign â†’ field work with proof â†’ approval â†’ citizen rating, untouched by a developer, with every step visible in the timeline and audit log â€” and a false closure gets caught by a reopen.

Everything else â€” voice, translation, Claude briefings, command center, contractor risk, WhatsApp, Looker â€” is phase 2+ and already designed in these documents, so nothing built for MVP has to be thrown away to get there.
