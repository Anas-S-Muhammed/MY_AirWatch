# MY AirWatch — Engineering Audit, Roadmap and Final Report

Date: 2026-12-14 · Method: 7 parallel specialist audits (architecture, backend/API,
database, security red team, frontend/UX, QA, DevOps) + coordinator verification
against source, live DuckDB (read-only), executed test suites and builds.
Directive assumptions were treated as hypotheses and checked against the repo.

## 1. Executive summary

MY AirWatch is a **public, read-only Malaysia air-quality dashboard**: Open-Meteo
public APIs → Bronze JSON → DuckDB Silver → DuckDB Gold + CSV → FastAPI
`/api/v1` → React/TypeScript SPA (7 views, History-API routing). 9 configured
locations. No user accounts, no PII, no write endpoints.

**The original directive's central premise is false for this repo:** there is
**no Supabase, no Postgres, no authentication, no RLS** anywhere (grep-verified;
sole DB dependency is `duckdb>=1.1,<2`). All Supabase/RLS/auth work packages are
therefore N/A and were replaced by the equivalent DuckDB/file-permission audit.
Migrating to Supabase was evaluated and **rejected** (see §7).

Headline condition: the data pipeline and local stack are fundamentally sound
(39 Python + 19 frontend tests pass, builds pass, parameterized SQL, SSRF
allowlist, sanitized errors, no committed secrets), but:

1. **Production deployment is broken (P0).** Vercel builds only the frontend;
   no API runs anywhere, `VITE_API_BASE_URL` is unset in prod, and the DuckDB
   warehouse is gitignored/absent. The deployed site cannot load data.
2. **The live warehouse has silently drifted from `db/schema.sql`** (missing
   migration ledger, missing Gold columns, constraint-destroying upserts).
   A historical failed run is on record in `pipeline_runs`.
3. **Tests pollute tracked Gold CSVs** with synthetic `kl` data, which the
   Tableau workbook consumes.
4. Several API correctness/hardening gaps: `/health` returns 200 on failure,
   unbounded/duplicate endpoints, docs exposed in production, no API security
   headers, hardcoded frontend thresholds duplicating backend config.

## 2. Technology stack (verified)

| Layer | Technology |
|---|---|
| Ingestion | Python ≥3.10 (3.11 pinned in Docker/CI), httpx bounded retries, Open-Meteo (key-free) |
| Warehouse | DuckDB single file `data/warehouse/my_airwatch.duckdb`; `db/schema.sql` + code migrations |
| Gold/ML | pandas marts; scikit-learn next-day PM2.5 evaluation (research output, labelled as such) |
| API | FastAPI + Pydantic, read-only GET, CORS allowlist, per-request DuckDB read connections |
| Frontend | React 18, Vite 6, TypeScript, Leaflet, Recharts, History-API SPA routing |
| Local run | native venv/npm, or Docker Compose (`api` + `frontend`, one-shot `pipeline` profile) |
| CI | GitHub Actions: ruff + compileall + pytest; eslint + typecheck + vitest + build |
| Prod today | Vercel static frontend only — **no backend** (P0, §6 DEV-001) |

## 3. Inventories (summary; full registers in agent findings)

**Views (all functional, every control traced to an action):** `/` Landing,
`/dashboard` Overview, `/map` National map, `/analytics` Trends (+CSV export),
`/episodes`, `/data-health`, `/methodology`. No dead buttons found; loading /
empty / error / stale states exist per view. Frontend weaknesses are
accessibility and hardcoded thresholds, not missing wiring.

**API (12 handlers + docs):** `/health/live`, `/health/ready`, `/health` ≡
`/api/v1/health`, `/api/v1/locations` ≡ `/api/v1/air-quality/latest` (duplicate),
`/overview`, `/air-quality/history`, `/weather/latest`, `/episodes`, `/alerts`,
`/model-evaluation`, `/pipeline/runs`, `/data-health`. Frontend uses:
overview, data-health, episodes, model-evaluation, weather, history.
`alerts`/`pipeline/runs` are backend-only; `locations`/`latest` wrappers are dead.

**Database (live, read-only verified):** air 2,592 rows, weather 648,
source_health 90, pipeline_runs 6, Gold 9/18/9/18/6/4/1. Only 2 UNIQUE + 1 PK
constraints; zero indexes; `schema_migrations` table absent live.

**Tests at audit time:** Python 39 passed (166s cold / 20s warm), frontend 19
passed, `tsc`, `eslint`, `ruff`, `compileall`, `vite build` all pass. No E2E,
no coverage gate; 7 of 13 API handlers have zero backend tests.

## 4. Consolidated findings by severity

### P0 — deployment / data-integrity blockers
| ID | Finding |
|---|---|
| DEV-001/002/003 | Vercel serves frontend only; prod API URL unset (fail-closed); warehouse absent in prod |
| DB-001 | Upsert depends on UNIQUE constraints that `replace` writes destroy; live Binder failure on record |
| DB-002 | Gold tables governed by pandas frames, not `schema.sql`; live drift (missing `run_id`s, v2 episode cols, INTEGER-typed model metrics) |
| QA-001/DB-011 | Tests overwrite tracked `data/gold/*.csv` with synthetic data (`marts.ROOT` not patched) |

### P1 — major correctness/availability
| ID | Finding |
|---|---|
| API-001 | `/health` + `/api/v1/health` return HTTP 200 when `failed`/`unknown` |
| DB-003/004/005 | Nullable UNIQUE keys; migration ledger never applied live; non-atomic Silver→Gold, empty runs restamp Gold |
| DB-006/API-010 | Single-writer DuckDB + pipeline holds write connection across network fetches; per-request connections, ~0.6s lock retry |
| P1-1 (arch) | Three coverage definitions; served coverage is API trailing-24h, docs describe Gold daily — docs/code disagreement |
| P1-2 (arch/UI) | Frontend hardcodes PM bands duplicating `config/thresholds.yml` |
| SEC-002 | FastAPI `/docs`, `/redoc`, `/openapi.json` exposed in production |
| QA-002/003 | 7 API handlers untested; no FastAPI→DB→browser contract/E2E test |

### P2 — hardening, maintainability, UX
API-002 unbounded queries/silent history truncation · API-003 connection/YAML
fan-out · API-004 missing-table masked as empty · API-005 four error envelopes ·
API-006 strict response models vs nullable schema · API-007 unknown `location_id`
returns 200 `[]` · API-008 duplicate endpoints · API-009 settings fail-open on
unknown `APP_ENV` · API-011 retry misses 408/500, `Retry-After` date form ·
DB-007 unbounded growth/full scans, no indexes · DB-008 no PK/FK/CHECK on Gold ·
DB-009 positional `INSERT SELECT *` · DB-010 validation ignores NULL keys ·
DB-012 no backup/restore · SEC-003 no API security headers · SEC-004 CORS
`allow_headers=["*"]` · SEC-005 no rate limiting · QA-004/005/006 map/CSV/
methodology test gaps · UI-005 dark-mode contrast < AA · UI-007 humidity axis
clipped at 40 · UI-008 no error boundary · oversized `App.tsx` (1,304 lines),
minified `TrendChart.tsx`/`styles.css`, dead Streamlit `app/dashboard.py`.

### Accepted risks (explicit, with justification)
- **No authentication (SEC-001 downgraded High→Accepted).** Data is public
  Open-Meteo output, API is read-only, dashboard must be friction-free for
  recruiters/public. Adding an API key would break the product. Mitigation is
  architectural: production removes the live API attack surface entirely
  (static snapshots, §6). If the API is ever self-hosted publicly, add rate
  limiting + key auth then.
- **No Supabase migration.** DuckDB-centric pipeline (pivot/`merge_asof`/full
  Gold rebuild) would need a rewrite; scale is 9 locations × hourly points;
  snapshot publishing (§6) achieves the deployment goal without a hosted DB.
- **Docker retained for local dev only.** `frontend` container is redundant in
  production (Vercel static), `pipeline` is a one-shot tools profile, `api`
  is local-dev convenience. No background services run locally by default
  beyond explicit `docker compose up`.

## 5. What was already good (preserved)

Parameterized SQL everywhere; location-id regex + SQL-injection tests; SSRF host
allowlist, HTTPS-in-prod, no redirects, credential rejection; bounded jittered
retries with wall-clock cap; sanitized error messages (no path/secret leakage,
probe-verified); atomic Bronze/CSV writes (tmp+replace); idempotent upserts on
fresh DBs (test-proven); per-location failure isolation; honest empty/stale
states (no fabricated readings); CSV formula-injection guard; non-root Docker
users + resource limits; `persist-credentials: false` in CI; no secrets in git.

## 6. Target production architecture (decision)

**GitHub → Vercel (static frontend + snapshots) + scheduled GitHub Action
pipeline. No always-on backend, no background services.**

```
GitHub Actions (daily cron + manual)
  └─ python -m src.pipeline.run_all --days 30   (cache-accumulated warehouse)
  └─ python -m src.pipeline.export_snapshots    (calls the same FastAPI
       derivation functions, writes JSON per endpoint)
  └─ commit frontend/public/data/snapshots/*.json
Vercel: static SPA; /data/snapshots/*.json served same-origin
Frontend: API mode when VITE_API_BASE_URL is set (local/Docker/self-hosted),
          snapshot mode otherwise in production builds
```

Rationale: read-only public dashboard; snapshots reuse API derivations verbatim
(no metric reimplementation in JS); `vercel.json` already excludes `/data/` from
the SPA rewrite; eliminates DuckDB-on-serverless and CORS/rate-limit surface.
Alternatives rejected: external API host (always-on service + volume +
scheduling, higher ops), Docker VPS (contradicts no-background-services goal),
Supabase rewrite (cost/risk unjustified at this scale).

## 7. Prioritized roadmap (executed in this engagement)

| # | Pri | Work | Acceptance evidence |
|---|---|---|---|
| 1 | P0 | Static snapshot export + frontend snapshot mode + scheduled Action + Vercel CSP fix | Prod build loads data with no API server (runtime smoke) |
| 2 | P0 | Migration v3 + constraint-independent upserts + Gold frame fixes (`run_id`, types) + regenerate tracked Gold CSVs from live DB | New tests; live DB migrated on next writer connect; CSVs contain 9 real locations |
| 3 | P0 | Test hermeticity (`marts` output isolation) | Full pytest leaves `data/gold` untouched by tests |
| 4 | P1 | `/health` 503 semantics; docs off in prod; security headers; CORS header restriction; request-id validation | API tests incl. headers/docs/health |
| 5 | P1 | Validation rejects NULL keys; skip Gold rebuild on zero-record runs; `records_fetched` = raw count | Validation/pipeline tests |
| 6 | P1 | Contract tests for all 13 handlers on seeded warehouse | pytest green |
| 7 | P2 | Thresholds served by API (`overview.thresholds`) consumed by map; TrendChart de-minified + auto humidity domain + linear (non-smoothed) series; nav `aria-label`s; focus-visible; dark contrast; ErrorBoundary | vitest + typecheck/lint/build green |
| 8 | P2 | Docs: README deployment/env, `docs/api.md`, `docs/architecture.md` coverage definition, `docs/runbook.md` snapshots/Action | Docs match code |
| 9 | — | Full verification: pytest, ruff, compileall, typecheck, eslint, vitest, build, API + static smokes | §8 results |

Explicitly deferred (documented, not hidden): cursor pagination for history,
shared API connection pooling, incremental Gold builds, warehouse indexes/
retention, backup/restore tooling, Playwright E2E, coverage gates, `App.tsx`
decomposition, OpenAQ adapter. Each is P2/P3 at current scale (9 locations,
~2.6k rows) and listed in `docs/future_work.md` terms in the final report §9.

## 8. Implementation results (verified 2026-12-14)

| # | Result | Evidence |
|---|---|---|
| 1 | Static snapshot publishing: `src/pipeline/export_snapshots.py` reuses FastAPI derivations; frontend snapshot mode; daily `pipeline.yml` Action (cache-accumulated warehouse, commits snapshots); Vercel CSP `http:` removed; CI prod build exercises snapshot mode | Snapshots generated for 9 locations; static smoke: `overview.json` (9 locs, thresholds), `history-kuala_lumpur.json` (288 rows), index 200 — all with **no API server** |
| 2 | Migration v3 (Gold `run_id` reconciliation, silver-key NOT NULL where clean); constraint-independent upserts (key-based delete+insert, explicit column alignment); Gold frames pinned (`run_id` on alerts/associations, DOUBLE model metrics); live warehouse migrated (ledger v3) and Gold CSVs regenerated from real Silver (**9 real locations, no synthetic `kl`**) | `test_storage` (incl. constraint-free upsert), `test_migrations` v3, `test_marts` column/type asserts; live `latest_location_status.csv` lists the 9 configured locations |
| 3 | Test hermeticity: `marts.build(..., output_dir=...)`; pipeline passes its (patchable) `ROOT/data/gold`; marts test writes to `tmp_path` | Full pytest run leaves tracked Gold CSVs containing real locations only |
| 4 | `/health`·`/api/v1/health` return 503 unless healthy; docs/redoc/OpenAPI disabled under `APP_ENV=production\|staging`; API security headers (nosniff/DENY/CSP/Referrer/Permissions) on success **and** error responses; CORS headers restricted; request-ID validated; unknown `APP_ENV` raises; provider-URL credentials rejected; thresholds hoisted/cached | New tests + runtime: prod `/docs`→404, `/openapi.json`→404, `/health/live`→200; headers asserted |
| 5 | Validation rejects NULL natural keys; zero-record runs skip Gold rebuild (previous Gold preserved, warning recorded); fetch-before-connect (no writer lock during network); `records_fetched` = raw fetched count (+`records_valid` in report) | New validation test; pipeline resilience tests green |
| 6 | Contract tests for all 13 handlers on a schema-seeded warehouse; bounded `weather/latest` (`limit`) and `model-evaluation` (`LIMIT 100`); episodes expose `observation_count`/`elapsed_hours`; history filters NULL values; response models tolerate nullable schema fields | `test_seeded_warehouse_endpoint_contracts` green |
| 7 | Map consumes `overview.thresholds` from the API (fallback defaults retained); TrendChart de-minified, data-driven right-axis domain (humidity no longer clipped at 40%), linear (unsmoothed) series; nav `aria-label`/`aria-current`; location buttons `aria-pressed`; global `:focus-visible`; light/dark token contrast raised; `ErrorBoundary` around map + lazy chart | MalaysiaMap band test, App tests, lint/typecheck/build green |
| 8 | Docs corrected: coverage dual-definition, snapshot publishing, health semantics, env/deploy instructions | README, `docs/api.md`, `docs/architecture.md`, `docs/runbook.md` updated |
| 9 | Full verification | **pytest 46 passed** (was 39); **ruff, compileall clean**; **vitest 22 passed** (was 19, +snapshot×2, thresholds, strengthened CSV blob-content assert); **eslint + tsc clean**; **prod build succeeds**; live API smoke (overview 200, thresholds served, honest `stale` state for the Dec-09 warehouse); static snapshot smoke; YAML workflows parse |

Live-data note: the local warehouse's newest observations are from 2026-12-09,
so the dashboard correctly reports `stale`/`unknown` freshness rather than
fabricating current readings. Refresh with
`python -m src.pipeline.run_all --days 30` (network to Open-Meteo required).

## 9. Residual limitations (honest backlog, priority order)

- **P2** History pagination is `limit`-based with silent truncation at 5,000
  rows; add cursor pagination if history depth grows.
- **P2** API still opens a DuckDB connection per query (~6 per overview) and
  the pipeline rebuilds all Gold from full Silver scans; fine at 9 locations /
  ~2.6k rows, revisit with connection pooling + incremental Gold + silver
  indexes/retention when ingestion keeps >90 days.
- **P2** No warehouse backup/restore tooling (regeneration from Bronze +
  re-ingestion is the current recovery path) and no E2E/browser test; add
  Playwright smoke against snapshot mode if the UI grows.
- **P2** `App.tsx` (1,300 lines) should be decomposed per view; `styles.css`
  remains minified legacy. Cosmetic/architectural only — no functional impact.
- **P2** Scheduled Action accumulates history via warehouse cache (best
  effort); cache eviction would truncate trends to the fetch window (30d).
  Acceptable for the public dashboard; a persistent artifact store would
  remove the caveat.
- **P3** Dead Streamlit prototype (`app/dashboard.py`) and duplicate
  `/locations`≡`/air-quality/latest` wrappers retained for compatibility;
  remove in a breaking-change window. OpenAQ adapter remains unimplemented
  (documented direction only). OpenAPI docs are dev-only by design (SEC-002).
- **Deployment:** pushing this branch and connecting Vercel + enabling the
  `pipeline-snapshots` workflow (see README Deployment) is the only remaining
  step to go live; no code blockers remain. Nothing was pushed or deployed by
  this engagement.
