# CivicResolve AI â€” Integration Plans (Sections 15â€“19)

## 15. Supabase setup plan

**Project setup (day 1):**
1. Create Supabase project (choose a region legally acceptable for government data â€” check data-residency requirements first; many governments require in-country hosting, in which case use self-hosted Supabase on in-country cloud).
2. Enable extensions: `postgis` (locations, radius queries), `pgvector` (duplicate-detection embeddings), `pg_cron` (SLA monitor, nightly jobs), `pgcrypto`.
3. Run the schema migration from BLUEPRINT.md Â§10. Keep all migrations in the repo (`supabase/migrations/`) â€” never edit production schema by hand.

**Auth:**
- Email/password + email OTP for citizens. Phone OTP when SMS provider is connected (phase 2).
- Officers/admins/leaders are created by super admin (`admin-ops`), never self-signup; a DB trigger blocks self-service role changes â€” `profiles.role` is only writable by the service role.
- JWT custom claim `role` + `department_id` added via auth hook, so RLS policies don't need a join on every query.

**RLS policy sketch (the heart of the security model):**

```sql
-- cases: citizens see own; officers see assigned; dept admins see dept;
-- leaders see all (read); anonymous cases hide citizen_id from everyone.
create policy citizen_own on cases for select
  using (citizen_id = auth.uid());

create policy officer_assigned on cases for select
  using (exists (select 1 from case_assignments ca
                 join officers o on o.id = ca.officer_id
                 where ca.case_id = cases.id and ca.is_current
                   and o.profile_id = auth.uid()));

create policy dept_admin_dept on cases for select
  using ((auth.jwt()->>'role') = 'dept_admin'
     and department_id = (auth.jwt()->>'department_id')::uuid);

create policy leader_read on cases for select
  using ((auth.jwt()->>'role') in ('senior_leader','super_admin'));

-- No INSERT/UPDATE/DELETE policies on cases for authenticated users:
-- all writes go through Edge Functions using the service role.
-- audit_logs: no client policies at all (service-role INSERT only).
```

Apply the same pattern to `case_updates`, `attachments` (plus `visibility='public'` filter for citizens), `feedback`, `notifications` (`recipient_id = auth.uid()`).

**Storage:** private bucket `case-media`; access via short-lived signed URLs issued by an Edge Function that re-checks case visibility. Public bucket only for department logos etc.

**Database triggers:** `audit_on_change` (AFTER UPDATE on cases, profiles, sla_rules â†’ audit_logs), `status_transition_guard` (BEFORE UPDATE on cases.status â€” whitelist of legal transitions), `case_number_gen` (BEFORE INSERT), `updated_at` touch.

**Environment secrets (Edge Function env, never client):** `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `MAPS_SERVER_KEY`, `RESEND_API_KEY`, `SUPABASE_SERVICE_ROLE_KEY`.

## 16. Gemini integration plan

- **Where:** only inside Edge Functions (`triage-case`, `transcribe-voice`). The browser never sees the key.
- **Models:** flash-tier for triage/translation/transcription; embedding model (`gemini-embedding` family) for duplicate-detection vectors stored in a `pgvector` column on `cases`.
- **Structured output:** always set `responseMimeType: application/json` + `responseSchema` (schema in AI_PROMPTS.md Â§12). Reject/retry once on schema-invalid responses, then fall back to human triage queue â€” never block case creation on AI availability.
- **Duplicate pipeline:** on submit â†’ embed title+description â†’ pgvector cosine top-10 within (same category family, 250 m PostGIS radius, 30 days, open) â†’ those candidates go into the Gemini prompt for semantic confirmation â†’ thresholds from `ai_rules`.
- **Safety settings:** civic complaints legitimately describe violence, accidents, harassment â€” set safety thresholds to block-only-high so real complaints aren't refused; log any safety blocks to the human triage queue.
- **Ops:** per-case `input_hash` in `ai_analysis` for idempotency (webhook retries won't double-spend); daily token budget counter with circuit breaker; log latency + model version per call.
- **Get started:** prototype prompts in Google AI Studio with 20 real-ish complaints across languages, export as code, paste into the Edge Function.

## 17. Claude integration plan

- **Where:** Edge Functions `risk-scan`, `weekly-report`, and the second-pass branch of `triage-case`. Server-side only.
- **Model:** current top-tier Claude model via the Anthropic API (`/v1/messages`). Low volume, high stakes â€” do not downgrade to a small model for the risk/report work; quality of reasoning is the product here.
- **Structured output:** use tool-use/JSON schema for 13a (risk assessment); plain markdown for 13b/13c briefings (they render as documents).
- **Prompt caching:** system prompts + category/department context are stable â€” cache them; only the case pack varies.
- **Batching:** nightly `risk-scan` groups candidates by cluster (one call per geographic/contractor cluster, not per case). Weekly report is a single large-context call with the full stats pack.
- **Human-in-the-loop rule:** Claude outputs create `risk_flags` with status `open` â€” a human (dept admin or vigilance officer) must move them to `confirmed` before anything appears on leader dashboards as confirmed. AI never adjudicates; it surfaces.
- **Auditability:** store the complete input pack and output in `ai_analysis.output` so every AI-generated claim in a leadership briefing can be traced to source data.

## 18. Google Maps integration plan

- **Client (JS API, browser key restricted by HTTP referrer + API scoping):**
  - Submit form: map with draggable pin + `Geolocation` API + Places Autocomplete for address.
  - Case detail: static map thumbnail (Static Maps API â€” cheaper) linking to interactive map.
  - Officer/admin/leader maps: markers colored by urgency/status, clustered (`@googlemaps/markerclusterer`).
  - Heatmaps: `visualization` library HeatmapLayer fed with weighted points (weight = urgency score).
- **Server (separate key, IP-restricted, in Edge Functions):** reverse geocoding on submit â†’ ward/district/pincode into `locations` (this powers all area analytics); compute `geohash6` for public aggregation.
- **Public map privacy:** the public heatmap never receives raw coordinates â€” `public-stats` returns geohash-cell centroids + counts, only for cells with â‰¥ 3 cases (k-anonymity), jittered to cell center.
- **Cost control:** static maps for thumbnails, cache reverse-geocodes by rounded coordinate, cap heatmap queries to 15-min cached materialized views. Maps is usually the sneakiest bill in civic apps.
- **Ward boundaries:** load government ward/district polygons as GeoJSON into a `boundaries` table (PostGIS) for point-in-polygon assignment â€” more reliable than geocoder wards.

## 19. Looker Studio dashboard plan

Looker Studio reads Postgres directly (Supabase connection string with a **read-only reporting role** that can see only reporting views â€” never the service role).

**Reporting layer:** create SQL views (refuse Looker access to base tables):
- `v_public_stats` â€” anonymized aggregates only (no citizen ids, no free text, no exact coords)
- `v_dept_performance` â€” per-dept per-week KPIs
- `v_category_trends`, `v_area_stats` (geohash level), `v_contractor_scorecard`, `v_sla_compliance`

**Dashboards:**
1. **Public transparency report** (published link, embedded in `/public` as an alternative to custom widgets): counters, dept scoreboard, monthly trends, geo heatmap from `v_area_stats`. Set data freshness 1h.
2. **Leadership pack** (access-controlled by Google account): everything in the command center plus long-horizon trends, cohort views (resolution time distribution, reopen funnel), contractor scorecards. Scheduled PDF email every Monday to leaders â€” pairs with the Claude briefing.
3. **Department ops report** (one template, department filter parameter): officer workloads, SLA funnel, overdue aging buckets.

**Division of labor:** the in-app dashboards (Lovable/recharts) serve real-time operational views; Looker serves analytical/scheduled/printable reporting. Don't rebuild one in the other.
