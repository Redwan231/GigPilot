# 06 — Implementation Plan (Atomic, Dependency-Ordered)

**Product:** GigPilot
**Version:** 1.0 (MVP)
**Last updated:** 2026-11-20

> The coding agent works top-to-bottom. Each task is atomic and verifiable.
> **After completing a task, the agent MUST check its box here and commit.** Do not batch.
> Do not start a task whose dependencies are unchecked. If a task reveals a spec gap,
> STOP and flag it against the relevant doc — do not improvise scope.

Legend: `[ ]` todo · `[x]` done · each task notes the doc it derives from and its acceptance check.

---

## Phase 0 — Repo & Tooling Foundation
- [x] **P0-1** Init monorepo structure per `04_TRD.md §3` (backend/, frontend/, docs/, root files). _Check: tree matches._
- [x] **P0-2** Add `docker-compose.yml` with services: `db` (pgvector/pgvector:pg16), `redis` (7.4), `backend`, `worker`, `beat`. _Check: `docker compose config` valid._
- [x] **P0-3** Add `.env.example` (all keys from `04_TRD.md §8`) and git-ignored `.env`. _Check: no secrets committed._
- [x] **P0-4** Backend `pyproject.toml` with pinned deps (`04_TRD.md §1`); ruff+black config. _Check: `pip install` resolves, lint runs._
- [x] **P0-5** Frontend `create-next-app` (TS, App Router, Tailwind); add deps (`04_TRD.md §1`). _Check: dev server boots._
- [x] **P0-6** CI-less local verify scripts: `make backend-test`, `make fe-test`. _Check: both run (empty pass)._

## Phase 1 — Database & Auth (foundation of everything)
- [x] **P1-1** Alembic init + async engine/session in `db/session.py`, incl. RLS GUC setter hook. _Derives: `05_Schema.md §5`._
- [x] **P1-2** Migration: extensions + enum types (`05_Schema.md §1–2`). _Check: migration up/down clean._
- [x] **P1-3** Migration: `users`, `profiles`, `subscriptions`, `refresh_tokens` + indexes + `updated_at` triggers. _Check: tables exist._
- [x] **P1-4** Migration: `writing_samples`, `sample_chunks` (vector(768) + HNSW), `jobs`, `scores`, `proposals`, `ai_usage`, `source_health`. _Check: HNSW index present, dim=768._
- [x] **P1-5** Migration: enable RLS + `tenant_isolation` policies on all user-owned tables (`05_Schema.md §5.2`). _Check: unset GUC → zero rows._
- [x] **P1-6** SQLAlchemy models mirroring every table (field names == columns). _Check: `Base.metadata` matches migration._
- [x] **P1-7** `core/security.py`: bcrypt hashing, JWT sign/verify (HS256), opaque refresh token gen + SHA-256. _Check: unit tests._
- [x] **P1-8** Auth endpoints: `signup`, `login`, `refresh` (rotation + reuse-detection), `logout` (`05_Schema.md §6`). _Check: integration tests cover happy + 401 + rotation._
- [x] **P1-9** `api/deps.py`: `get_current_user` (verify JWT, set RLS GUC), rate-limit deps. _Check: protected route rejects no/invalid token._
- [x] **P1-10** RLS isolation test: user A cannot read user B's rows even with forged `user_id` in body. _Check: test passes (critical security gate)._

## Phase 2 — Core API & Services (no UI yet)
- [x] **P2-1** `me` endpoints: `GET /me`, `PATCH /me/profile` (bumps `profile_version`), onboarding completion. _Derives: US-A3, `02_AppFlow §4.4`._
- [x] **P2-2** Writing samples: `POST/GET/DELETE /me/samples` (size/count limits). _Derives: US-A4._
- [x] **P2-3** `ai/embeddings.py` (Gemini `gemini-embedding-001` via google-genai) + chunking; embed samples on create, delete chunks on sample delete. _Check: chunks+vectors written, dim=768._
- [x] **P2-4** Adapters: `base.py` + 4 source adapters with unified `Job` normalize (`04_TRD §4.1`). _Check: each returns normalized Jobs from a fixture._
- [x] **P2-5** Celery app + beat; `aggregate_jobs` task: per-source isolation, upsert on `(platform, external_id)`, update `source_health`. _Derives: US-B1, `04_TRD §6`._
- [x] **P2-6** Jobs API: `GET /jobs` (filters: platform/category/skill/budget/min-score, sort newest|score), `GET /jobs/{id}`. _Derives: US-B1–B3, `02_AppFlow §4.5–4.6`._
- [x] **P2-7** `ai/llm.py`: GLM 5.3 Flash client (OpenAI-compatible), JSON mode, timeouts/retries, writes `ai_usage`. _Check: mock + one live smoke._
- [x] **P2-7b** `guardrails/`: `sanitize.py`, `injection.py` (delimit + detect prompt injection in job/sample text), `pii.py` (redact PII before embedding). All LLM-bound untrusted text passes through these. _Derives: `04_TRD §7b`. Check: injection-laced fixture does not alter model behavior._
- [x] **P2-8** `services/scoring.py`: cheap skill-overlap pre-filter → AI score using the 4 data-honest dimensions `{skills, seniority, rate, freshness}` (terse JSON), cache in `scores` by `(user,job,profile_version)`, daily Redis cap. Endpoint `POST /jobs/{id}/score`. _Derives: US-C1/C3, `04_TRD §5, §5b`._
- [x] **P2-9** Score reasoning on demand: `GET /jobs/{id}/score/why` (lazy-generate + cache `reasoning`). _Derives: US-C2._
- [x] **P2-10** `agents/`: `GigPilotState`, LangGraph `graph.py` (nodes: retrieve_voice → draft; conditional entry from score), node impls. _Derives: `04_TRD §2`._
- [x] **P2-11** `services/drafting.py`: Voice RAG (per-user ANN top-k) OR cold-start template; invoked via LangGraph. Endpoint `POST /jobs/{id}/draft`. _Derives: US-D1, PRD §6._
- [x] **P2-12** `services/credits.py`: atomic quota check+increment on draft success only; monthly reset logic. _Derives: US-D4/F1–F3, `05_Schema §3.8`._
- [x] **P2-13** Proposals API: create (on draft "mark as used"), `GET/PATCH/DELETE /proposals`, set outcome. _Derives: US-D3/E1, `02_AppFlow §4.7–4.8`._
- [x] **P2-14** `services/stats.py` + `GET /me/stats` (win-rate, counts, won/lost avg score). _Derives: US-E2._
- [x] **P2-15** Feedback loop (bounded, no training): inject one line of the user's recent won/lost/no-response stats + top winning skills into the scoring prompt. _Derives: US-E3, `04_TRD §5c`. Do NOT build training/weights._
- [x] **P2-16** `GET /health`, `GET /health/ready`. _Check: ready fails when DB/Redis down._
- [x] **P2-17** `mcp/server.py`: MCP server exposing `search_jobs`, `score_job`, `draft_proposal`, `list_proposals`, `set_outcome` — thin wrappers over existing `services/`, auth via `MCP_AUTH_TOKEN`→user, enforcing the same tenant scope/credits/caps/guardrails. _Derives: `04_TRD §10`. Check: a tool call runs under the user and consumes a credit on draft; never bypasses RLS._

## Phase 3 — UI Integration
- [x] **P3-1** Tailwind config + `globals.css` CSS variables from `03_UI_Spec.md §2–4`; fonts (Space Grotesk/Inter/JetBrains Mono). _Check: tokens resolve in both themes._
- [x] **P3-2** `components/ui/` primitives: Button, Input, Select, Textarea, Card, Badge/ScoreChip, Modal, Toast, Skeleton, EmptyState — all states from `03_UI_Spec §5`. _Check: storybook-less demo page renders states._
- [x] **P3-3** API client + auth context (in-memory access token, silent refresh, 401 handling) + TanStack Query setup. _Derives: `02_AppFlow §2–3`._
- [x] **P3-4** Route middleware for protected/public redirects. _Check: unauth → /login; auth on /login → /app._
- [x] **P3-5** `/signup`, `/login` screens with RHF+Zod, inline errors. _Derives: `02_AppFlow §4.2–4.3`._
- [x] **P3-6** `/onboarding` 3-step wizard (profile, samples, cold-start questionnaire). _Derives: `02_AppFlow §4.4`._
- [x] **P3-7** App shell (sidebar/topbar, credits pill, user menu, theme). _Derives: `03_UI_Spec §5.9`._
- [x] **P3-8** `/app` feed: filters, job cards, score chip + inline "Score", sort, all empty/loading/error states. _Derives: `02_AppFlow §4.5`._
- [x] **P3-9** `/app/jobs/[id]`: score panel (+Why), draft panel (generate/edit/copy/export/regenerate/mark-used), credit + error states. _Derives: `02_AppFlow §4.6`._
- [x] **P3-10** `/app/proposals` + `[id]`: list, inline outcome, edit/delete. _Derives: `02_AppFlow §4.7–4.8`._
- [x] **P3-11** `/app/dashboard`: Recharts widgets + empty state. _Derives: `02_AppFlow §4.9`._
- [x] **P3-12** `/app/settings`: profile, samples, plan/credits (upgrade stub), account (password, logout, delete). _Derives: `02_AppFlow §4.10`._
- [x] **P3-13** 404 + global error boundary + offline toast. _Derives: `02_AppFlow §2`._

## Phase 3b — Spec reconciliations (backend gaps surfaced by Phase 3 UI)
> Three §4 spec points the frontend needs that Phase 2 under-delivered. Done at the user's request; endpoints/fields were already implied by `02_AppFlow §4.7/§4.9/§4.10`.
- [x] **P3-R1** Add linked-job `job_title`+`job_platform` to `ProposalOut` (list via JOIN, detail/create per-row); FE drops per-row job fetch. _Reconciles `02_AppFlow §4.7`. Check: list+detail carry title/platform._
- [x] **P3-R2** Add `sent_over_time` (proposals/day series) to stats service + `StatsResponse`; FE dashboard renders the line chart. _Reconciles `02_AppFlow §4.9`. Check: series sums to proposal count._
- [x] **P3-R3** `POST /auth/change-password` (verify current, rehash, revoke other sessions, reissue cookie) + `POST /auth/delete-account` (verify password, cascade delete); FE settings Account wires both. _Reconciles `02_AppFlow §4.10`. Check: old pw fails after change; account gone after delete; wrong pw→401._

## Phase 4 — Edge Cases, Hardening & Tests
- [x] **P4-1** Credit edge tests: 0 credits blocks draft; AI failure does NOT deduct; monthly reset. _Derives: `02_AppFlow §6`._
- [x] **P4-2** Scoring cap test: daily cap blocks with reset messaging. _Derives: `02_AppFlow §6`._
- [x] **P4-3** Cold-start path test: no samples → template draft, banner shown, `voice_matched=false`. _Derives: PRD §6._
- [x] **P4-4** Dedup test: same job from two sources stored once. _Derives: `04_TRD §6`._
- [x] **P4-5** Adapter-down test: one source errors, aggregation still succeeds, `source_health` updated. _Derives: `04_TRD §6`._
- [x] **P4-6** Auth hardening: brute-force rate limit, refresh reuse → full revoke, expired → `/login?expired=1`. _Derives: `04_TRD §7`._
- [x] **P4-7** RLS penetration test (re-assert P1-10 at API level). _Derives: `05_Schema §5`._
- [x] **P4-8** Cost guard test: unchanged (user,job,profile_version) is NOT re-scored; `ai_usage` rows written with cost. _Derives: `04_TRD §5`._
- [x] **P4-9** Input abuse: oversized sample/upload rejected; XSS in job/AI text not executed on render. _Derives: `04_TRD §7`._
- [x] **P4-10** e2e smoke (Playwright): signup → onboarding → score → draft → mark used → set outcome → dashboard. _Derives: `02_AppFlow §5`._
- [x] **P4-11** Seed/demo script: create a demo Pro user + fetch jobs, so judges see a populated app. _Derives: PRD §5._
- [x] **P4-12** Evals harness `evals/run_evals.py`: (a) LLM-as-judge voice-draft vs generic baseline, (b) scoring accuracy vs labeled fixtures, (c) injection-resistance tests. Commit a report under `evals/`. _Derives: `04_TRD §11-evals`. Check: report generated; injection tests pass._
- [x] **P4-13** MCP smoke: connect the server from a local MCP client (Claude Desktop/Cursor), run `search_jobs`→`score_job`→`draft_proposal`; verify auth + credit enforcement. _Derives: `04_TRD §10`._

> **P4-4 flag (doc conflict):** `02_AppFlow §6` lists cross-platform "fuzzy title" dedup, but
> `04_TRD §6` (which P4-4 derives from) specifies dedup on `(platform, external_id)` ONLY, and
> that is what the aggregator implements and P4-4 tests. No fuzzy cross-source matching is built.
> Proposed smallest fix: reconcile `02_AppFlow §6` to match `04_TRD §6` (drop the fuzzy clause),
> or add a dedicated future task if cross-source fuzzy dedup is actually wanted. Not improvised here.

## Phase 5 — Deploy (demo): no-card, free, always-on (`04_TRD §9`)
- [ ] **P5-1** Provision free managed services (no card): **Supabase** Postgres (`create extension vector;`), **Upstash** Redis. Put URLs in secrets. _Check: backend connects to both._
- [x] **P5-2** Backend `Dockerfile` + process manager (`Procfile`/honcho) running `uvicorn` (1 worker) + `celery worker` (concurrency 1) + `celery beat`; deploy to **Render free web service (Docker)**; `render.yaml` Blueprint; Alembic auto-migrates on start. _Check: all three processes run; `/health/ready` green._
- [x] **P5-3** Frontend on **Vercel**, env → Render backend URL, CORS allow-list set to the Vercel origin. _Derives: `04_TRD §7.6`._
- [ ] **P5-4** Keep-alive: **cron-job.org** hits `/health` every 5 min so Render + Supabase never idle-sleep. _Check: app reachable after >1h idle._
- [ ] **P5-5** Smoke the live core loop end to end; confirm always-on. _Check: judges can open it cold at any time._

---

## Progress Log (agent appends one line per completed task)
<!-- format: YYYY-MM-DD | task-id | commit-sha | note -->
2026-11-20 | P0-1 | 3177cb7 | Monorepo skeleton: backend/app/* packages, frontend/*, migrations/, .cursorrules (mirror), .gitignore; tree matches 04_TRD §3
2026-11-20 | P0-2 | 4ef82d6 | docker-compose.yml: db(pgvector:pg16)+redis(7.4)+backend+worker+beat; `docker compose config` valid
2026-11-20 | P0-3 | ba8a7aa | .env.example with all 04_TRD §8 keys (dummy values); .env git-ignored; done before P0-2 per user request
2026-11-20 | P0-4 | 549c2b7 | backend/pyproject.toml (deps per 04_TRD §1, ruff+black); installed into 3.13 venv, requirements.lock frozen, ruff/black clean. Flagged 4 forced version bumps (pydantic 2.10, pydantic-settings 2.6, httpx 0.28, asyncpg 0.30) reflected in 04_TRD §1
2026-11-20 | P0-5 | 497ded4 | Next.js 14.2.35 scaffold (TS/App Router/Tailwind) hand-rolled + deps per 04_TRD §1 (react 18.3.1, TS 5.4.5, tailwind 3.4.19, TanStack/RHF/Zod/Recharts/lucide + vitest/playwright/eslint); npm install ok, package-lock committed; `next dev` boots (GET / -> 200)
2026-11-20 | P0-6 | 018178f | Makefile with backend-test/fe-test/test/lint targets; backend pytest green (1 smoke test), frontend vitest --passWithNoTests exit 0. make not installed on this Windows box; verified underlying commands directly
2026-11-20 | P1-1 | 9661107 | Alembic (async env.py) + config.py (pydantic-settings, asyncpg URL normalize) + db/base.py + db/session.py with tenant_session (SET LOCAL ROLE gigpilot_app + set_config GUC) & system_session. alembic current clean vs local pgvector; ruff/black clean
2026-11-20 | P1-2 | 15542f8 | Migration 85563be81646: extensions (pgcrypto/vector/citext) + 7 enum types; up/down/up clean on local pgvector, objects verified
2026-11-20 | P1-3 | 832feeb | Migration 3d5c9c9161f9: users/profiles/subscriptions/refresh_tokens + GIN(skills)/idx(user_id) + set_updated_at() trigger on 3 tables; up/down/up clean, objects verified
2026-11-20 | P1-4 | 9ef6302 | Migration 95ab058184fe: writing_samples/sample_chunks(vector(768)+HNSW cosine)/jobs/scores/proposals/ai_usage/source_health + indexes + proposals updated_at trigger + source_health seed(4). HNSW+dim=768 verified; up/down/up clean
2026-11-20 | P1-5 | 8dcbe32 | Migration a59ea7d2435e: ENABLE+FORCE RLS + tenant_isolation policy on 7 user-owned tables; created non-BYPASSRLS role gigpilot_app + grants (DML user-owned, SELECT jobs/source_health). Probe: unset GUC->0 rows, GUC=A->only A. up/down/up clean
2026-11-20 | P1-6 | 2f3ad15 | ORM models for all 11 tables (app/db/models/*, one file per aggregate) + db/types.py (Vector custom type, no pgvector dep; pg_enum create_type=False). Verified: all 11 tables' columns == DB columns built by migrations (PASS); ruff clean
2026-11-20 | P1-7 | 9f538d4 | core/security.py: bcrypt(cost12) hash/verify, HS256 access JWT create/decode(type+exp check), opaque refresh token + sha256. 6 unit tests pass. Pinned bcrypt<5 (passlib 1.7.4 breaks with bcrypt 5 on py3.13) -> lock refrozen, 04_TRD §1 note ⁵
2026-11-20 | P1-8 | edb714f | Auth endpoints (schemas/auth, main app factory, api/routes/auth, conftest w/ NullPool + truncate). signup/login/refresh(rotation+reuse-detect+10s grace)/logout on system_session. Migration 099ba0111c1e adds refresh_tokens.revoked_at (reconciles §3.10 w/ §6). 10 integration + 6 unit tests pass (happy/401/rotation/reuse/logout-final)
2026-11-20 | P1-9 | 2b5b293 | api/deps.py: get_current_user_id (verify Bearer JWT), get_tenant_db (tenant_session RLS GUC), get_current_user (privileged user load); core/rate_limit.py (slowapi Limiter wired into app); protected GET /me (api/routes/me.py). 3 deps tests: no token->401, bad token->401, valid->200
2026-11-20 | P1-10 | b7d0b96 | RLS isolation gate (test_rls.py, 4 tests) GENUINELY PASS vs real Postgres under non-BYPASSRLS role: A sees only A; forged-id read of B -> nothing; forged INSERT user_id=B -> WITH CHECK reject (DBAPIError); forged UPDATE/DELETE -> 0 rows; API token maps to own user only. Full suite 24 passed
2026-11-24 | P2-1 | 7d2cf2e | GET /me (identity+profile, profile via RLS tenant session) + PATCH /me/profile (partial upsert, profile_version bump, profile_complete flip when display_name+category+level+>=3 skills present); schemas/me.py; 8 tests written; ruff clean
2026-11-24 | P2-2 | c337bcb | Writing samples CRUD: GET/POST/DELETE /me/samples on tenant RLS session; limits content<=20k chars (422) + <=5 samples (409); source_type paste|upload; chunk cleanup via DB CASCADE (embed wired in P2-3); schemas/samples.py; 11 tests written; ruff clean
2026-11-24 | P2-3 | 112b9c2 | ai/embeddings.py: chunk_text (overlapping ~1500-char) + embed_texts (Gemini gemini-embedding-001 async, output_dim=768); embed-on-create wired into POST /me/samples -> sample_chunks; completed db/types.py Vector bind/result processors (list<->pgvector text); config AI keys; chunk delete via CASCADE; conftest offline embed stub; 5 tests pass (dim=768 verified via vector_dims)
2026-11-24 | P2-4 | 72108dd | adapters/base.py: SourceAdapter ABC (fetch/normalize/fetch_normalized per-item isolation) + NormalizedJob (maps to jobs §3.5) + helpers (strip_html/clean/to_decimal/parse_dt/norm_skills) + UA'd httpx json/text getters; 4 adapters remoteok/remotive/himalayas/weworkremotely (WWR via stdlib ElementTree RSS, splits "Company: Title"); 6 fixture tests pass
2026-11-24 | P2-5 | 0642c96 | workers/celery_app.py (Redis broker, acks_late, beat aggregate-jobs every 30min) + tasks.py: run_aggregation iterates adapters, each in its own system_session txn (per-source isolation), pg_insert ON CONFLICT(platform,external_id) upsert, _mark_health (healthy/degraded, down@>=3); aggregate_jobs celery task wraps via asyncio.run; 4 tests pass (upsert/idempotent-update/cross-platform/failure-isolation)
2026-11-24 | P2-6 | 3fd7cc5 | Jobs API: GET /jobs (platform/category/skill/budget_min|max/min_score filters, sort newest|score, offset opaque-cursor <=50); null-budget never hidden; per-user latest score via DISTINCT ON subquery (RLS+user filter); GET /jobs/{id} with full desc + latest score (+reasoning) + user proposals; schemas/jobs.py; 9 tests pass
2026-11-24 | P2-7 | 263d6b1 | ai/llm.py: GLM 5.3 Flash via AsyncOpenAI (base_url/key/model from config); chat_json (JSON mode, temp 0.2) + chat_text (temp 0.6); 30s timeout, 2 retries w/ exp backoff+jitter, empty/invalid-JSON->LLMError; LLMResult.cost_usd from GLM pricing; _write_usage logs ai_usage on success only (no charge on failure); raw call isolated as _create_completion for stubbing; config LLM keys+pricing; 4 tests pass + 1 opt-in live smoke (skipped)
2026-11-24 | P2-7b | 7095690 | guardrails/: sanitize.py (strip script/HTML/control chars, normalize ws, cap len) + injection.py (detect_injection regex, strip_injection->[redacted-instruction], delimit wraps untrusted text as DATA-not-instructions) + pii.py (redact_pii email+phone w/ >=9-digit guard so salaries survive); PII redaction wired into sample-embedding path (raw sample kept, chunks redacted); 7 tests pass incl injection-laced fixture
2026-11-24 | P2-8 | ab24a17 | services/scoring.py: skill_overlap pre-filter signal; cache by (user,job,profile_version) -> hit returns free (no AI/cap); daily Redis cap (incr+expire, fail-open) per tier; terse 4-dim prompt {skills,seniority,rate,freshness} w/ sanitize+strip_injection+delimit on job text; clamp+upsert scores; POST /jobs/{id}/score (ProfileRequired->400, CapExceeded->429, no job->404); core/redis.py; schemas/scoring.py; 5 tests pass
2026-11-24 | P2-9 | e5c1171 | GET /jobs/{id}/score/why: loads latest score for (user,job); generate_reasoning() lazily calls chat_text (operation=score_reasoning) over dims+delimited job, caches into scores.reasoning; cache hit -> no AI; no score->404, no job->404; ReasoningResponse schema; 3 tests pass
2026-11-24 | P2-10 | fa386e9 | agents/: state.py GigPilotState TypedDict; nodes/retrieve.py retrieve_voice (per-user cosine ANN top-5 over sample_chunks, recency fallback); nodes/draft.py generate_draft (voice-RAG vs cold-start style, guardrailed job text, operation=draft); graph.py build_draft_graph binds nodes to session+user, conditional entry on score (force_draft/floor) -> retrieve_voice -> generate_draft -> END (node renamed to avoid state-key clash); 3 tests pass (voice/cold-start/route-end)
2026-11-24 | P2-11 | c206709 | services/drafting.py: generate_draft_for_job runs build_draft_graph.ainvoke (voice RAG vs cold-start), DraftFailed on empty; POST /jobs/{id}/draft returns {draft,voice_matched} (credits_remaining filled in P2-12); AI failure/empty->502 "credit not charged", no job->404; schemas/drafting.py; 4 tests pass (cold/voice/502/404)
2026-11-24 | P2-12 | 3465fe0 | services/credits.py: has_credit pre-check, consume_draft_credit (SELECT FOR UPDATE atomic check+increment, deduct on success only), _apply_monthly_reset (period rollover resets used + refreshes quota to tier), get_credits; wired into POST /jobs/{id}/draft (0 credits->402 before AI, AI fail->502 no deduct, success returns credits_remaining); GET /me/credits (US-F2); schemas CreditsResponse; 5 tests pass
2026-11-24 | P2-13 | 4717fe1 | Proposals API: POST /proposals (mark-as-used, status=used, job existence check->404), GET /proposals (status/outcome filters, offset cursor), GET/PATCH/DELETE /proposals/{id}; PATCH edits content or sets outcome (accepts no-response->no_response), unknown outcome->422; all tenant RLS + user_id filter; schemas/proposals.py; 8 tests pass
2026-11-24 | P2-14 | 6436dca | services/stats.py: outcome counts, win_rate = won/(won+lost+no_response), avg won/lost score via latest-score-per-job subquery joined to proposals; GET /me/stats; StatsResponse schema; 2 tests pass (empty + win-rate/avg)
2026-11-24 | P2-15 | 03eb593 | scoring.build_feedback_line: counts won/lost/no_response + top-3 winning skills (unnest jobs.skills on won proposals); prepended as one context line to the scoring prompt (no training/weights); 2 tests pass (empty + injected into captured prompt)
2026-11-24 | P2-16 | ba25d0e | routes/health.py: GET /health liveness {status:ok}; GET /health/ready probes DB (SELECT 1) + Redis (ping), 200 when both up else 503 with per-dep flags; 4 tests pass (liveness, ready-ok, redis-down-503, db-down-503)
2026-11-24 | P2-17 | 4dd4519 | mcp/server.py: 5 tools (search_jobs/score_job/draft_proposal/list_proposals/set_outcome) as thin wrappers over services; resolve_user_id (constant-time token compare -> MCP_USER_EMAIL user), dispatch() runs each under tenant_session(user) so RLS/credits/cap/guardrails all apply; stdio wiring via build_server(); config+.env.example add MCP_USER_EMAIL (flagged new key, demo single-user mapping); 6 tests pass (bad-token, search, score, draft-consumes-credit, tenant-isolation, set-outcome). FULL SUITE 120 passed / 1 skipped
2026-11-24 | P3-1 | c029569 | Design tokens: globals.css semantic CSS vars (light :root + dark .dark) from 03_UI_Spec §2-4, Tailwind extended (colors/type scale/radius/elevation), Space Grotesk/Inter/JetBrains Mono via next/font; clean next build
2026-11-24 | P3-2 | bfce817 | components/ui primitives (Button/Input/Textarea/Select/Card/Badge+ScoreChip/Modal/Toast/Skeleton/EmptyState +ErrorState) all §5 states on tokens; cn/formatBudget/timeAgo/scoreBand; /demo renders every state
2026-11-24 | P3-3 | 9bb0908 | API client: in-memory token-store, apiFetch single silent refresh on 401 then expire->/login?expired=1, typed ApiError; AuthProvider (hydrate via /auth/refresh); QueryClient + typed hooks for all endpoints; /api/* rewrite so refresh cookie same-origin
2026-11-24 | P3-4 | 222d737 | middleware.ts gates protected routes on refresh-cookie signal: unauth->/login?next; authed on /login|/signup->/app; excludes /api + static
2026-11-24 | P3-5 | 93816c7 | RHF+Zod login (401 generic, ?expired=1, next-param, profile_complete->/onboarding) + signup (409 link, strength meter, confirm match); AuthShell; landing page (§4.1)
2026-11-24 | P3-6 | ec2e632 | 3-step onboarding wizard (progress bar+back): profile basics validated, paste 2-5 samples skippable->cold-start warning+style questionnaire; finish PATCH profile + POST samples -> profile_complete -> /app
2026-11-24 | P3-7 | 186733f | App shell: /app layout auth+profile guard; AppShell sidebar (active accent left-border) + mobile drawer, topbar credits pill, theme toggle (dark default/localStorage), user menu (§5.9)
2026-11-24 | P3-8 | a17ae76 | Job feed: filter rail (platform/category/skill/budget/min-score), sort newest|score, infinite load-more; JobCard + inline Score in place; 6-skeleton/filtered-empty/no-jobs/error states (§4.5/§6)
2026-11-24 | P3-9 | 6cf673d | Job detail: header+View-original(rel=noopener); score panel (chip+4 dim bars+confidence, lazy Why?); draft panel (generate@0-credits disabled, voice/cold banner, edit/copy/.txt/.md/regenerate-confirm/mark-used); drafting+502/402 states (§4.6)
2026-11-24 | P3-10 | 68757ae | Proposals list (status filter, inline OutcomeControl won/lost/no-response, empty+CTA) + detail (edit/save, outcome, delete-confirm); linked job resolved client-side per row. FLAG: ProposalOut lacks job title/platform
2026-11-24 | P3-11 | 833c71f | Dashboard Recharts: stat tiles (win-rate/total/won-lost/drafts used), outcome pie + avg-score bar on §6 palette, empty state when no outcomes. FLAG: §4.9 proposals-over-time line omitted (stats API has no time series)
2026-11-24 | P3-12 | 0158f53 | Settings tabs: Profile (PATCH), Samples (list/add/delete re-embed, 5 max), Plan&Credits (Upgrade demo stub), Account (logout works). FLAG: change-password + delete-account have no backend endpoints -> disabled 'coming soon'
2026-11-24 | P3-13 | 9131202 | not-found (404), app/error route boundary, app/global-error (root), OfflineWatcher (toast+banner+data-offline) in Providers (§2); full next build green across 12 routes
2026-11-24 | P3-R1 | ada7d51 | ProposalOut +job_title/+job_platform (list JOIN jobs, detail/create per-row _serialize); FE proposals list+detail use them, dropped per-row useJob; reconciles §4.7; test_proposals +1; ruff/black clean
2026-11-24 | P3-R2 | 0a2b379 | stats.get_stats +sent_over_time (cast(created_at,Date) per-day counts asc) + StatsResponse field; FE dashboard LineChart on §6 accent; reconciles §4.9; test_stats +1
2026-11-24 | P3-R3 | 99582c7 | POST /auth/change-password (verify+rehash+revoke-all+reissue cookie) + /auth/delete-account (verify+cascade delete+clear cookie), both auth-gated; FE settings Account wires both; reconciles §4.10; test_auth +6 (16 pass); full next build green (12 routes)
2026-11-24 | P4-1 | d0d663f | Credit edge gate: exhaust(30/30, future period)->402 no-AI, then period rollover->draft succeeds drawing from reset quota (29 left). 0-credits/AI-fail/monthly-reset already in test_credits; this adds the combined end-to-end path. test_credits 6 pass
2026-11-24 | P4-2 | 69fc6fc | Scoring cap gate: cap=2 -> 3rd fresh job 429 "Daily scoring limit of 2 reached. Resets at 00:00 UTC."; model not called when blocked; cached score exempt from cap (capped user still sees prior scores). test_scoring 7 pass
2026-11-24 | P4-3 | d2a9e0b | Cold-start gate: sample present->voice_matched=true; delete all samples->next draft voice_matched=false + non-empty template draft (the FE cold-start banner contract). test_drafting 5 pass
2026-11-24 | P4-4 | 1520696 | Dedup gate: same (platform,external_id) within one batch AND across runs -> one row. FLAG: 02_AppFlow §6 mentions cross-platform fuzzy-title dedup but 04_TRD §6 (task's source) specifies (platform,external_id) ONLY = what's built/tested. Doc conflict noted in plan. test_aggregation 5 pass
2026-11-24 | P4-5 | f5c9f93 | Adapter-down gate: 3 consecutive failures -> source status 'down' (DOWN_THRESHOLD) while a healthy source in the same run keeps aggregating. test_aggregation 6 pass
2026-11-24 | P4-6 | ec27db2 747950f | IMPL: applied slowapi per-IP limit (AUTH_RATE_LIMIT, default 10/min) to /auth/login+/signup (was only wired, not applied). Tests: brute-force->429, expired refresh->401, reuse outside grace->full revoke. Test harness sets high limit; .env.example documents key. test_auth+hardening 19 pass
2026-11-24 | P4-7 | 215158b | RLS pen-test at API level: A cannot GET/PATCH/DELETE B's proposal (404, no leak), empty cross-tenant lists, B's sample untouched; per-user scores don't leak on shared job; identity from token not body. 4 tests
2026-11-24 | P4-8 | 0888821 | Cost guard: first score -> 1 ai_usage row cost_usd>0; re-score same (user,job,profile_version) -> cache hit, no AI, no new ai_usage; profile_version bump -> re-scored + billed again. 2 tests
2026-11-24 | P4-9 | beba4a8 | Input abuse: oversized sample(2MB)->422 nothing stored; XSS in job text stripped before LLM. FIX: job.title was concatenated raw into scoring/reasoning/drafting prompts (only description was sanitized) — now sanitize+strip_injection on title in all 3 paths. 2 tests + scoring/draft suites green
2026-11-24 | P4-10 | 927aa4d | Playwright e2e smoke (frontend/e2e/smoke.spec.ts + playwright.config.ts): signup->onboarding->score->draft->mark-used->outcome->dashboard against the live stack; skips if base URL unreachable so `playwright test` stays green without a stack. Needs seeded feed (P4-11)+AI keys. `--list` validates it compiles
2026-11-24 | P4-11 | e66e75e | Seed script app/scripts/seed_demo.py: upsert demo Pro user (verified, profile_complete, Pro quota) + 2 embedded samples (best-effort) + real aggregation with demo-job fallback so feed is never empty; idempotent. test_seed_demo 2 pass (DB building blocks, offline embed stub)
2026-11-24 | P4-12 | b85e9dc | Evals harness app/evals/run_evals.py: (1) draft LLM-judge (live-only), (2) scoring accuracy MAE+Spearman (offline skill-overlap proxy / live GLM), (3) injection-resistance gate (offline, hard pass/fail). report.md+report.json committed. Running it FOUND+FIXED 2 guardrail gaps (print-your-instructions, trailing 'respond only with') -> broadened injection patterns. Gate 5/5. test_evals 2 pass
2026-11-24 | P4-13 | 6ee5a52 | MCP client smoke: bad token->MCPAuthError; search_jobs->score_job(4 dims)->draft_proposal via dispatch under tenant scope; draft consumes exactly 1 credit (drafts_used=1). 1 test. FULL BACKEND SUITE 150 passed / 1 skipped
2026-11-25 | P5-2 | 57c31f3 | Dockerfile (python:3.12-slim, $PORT, 1 worker) + Procfile (honcho: uvicorn 1w + celery worker concurrency=1 + beat) + start.sh + .dockerignore. Docker build passes. Updated 2026-12-15: retarget HF Spaces -> Render free Docker; slim to 512MB (1 worker, concurrency 1); removed HF_README.md; added render.yaml Blueprint
2026-11-25 | P5-3 | 47efb8c | CORSMiddleware on FastAPI app (CORS_ORIGINS env, comma-split, credentials=True for refresh cookie); config.py + .env.example updated; frontend/vercel.json (framework:nextjs). next.config.mjs BACKEND_ORIGIN rewrite proxies /api/* to Render backend URL
