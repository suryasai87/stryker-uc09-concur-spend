# Stryker UC09: Concur spend report (Workday + Concur SAE / DDS / ADE + AppZen)

> *"Need to merge Workday, Concur (SAE, DDS & ADE) & AppZen data to create a report for business. All PII / sensitive data
> should be masked. Row level security, based on the Workday org structure: one should be able to see spend of all the
> reportees."* (Use-Case-9, verbatim requirement in `../stryker-usecases/requirements/uc09.md`)

A Databricks App (FastAPI + React) on a Unity Catalog medallion. **PII is masked by UC column masks on every layer**, and
**every spend table carries a UC row filter** that shows a viewer their own spend plus all reportees' spend at any depth of
the Workday org. The app queries UC **on behalf of the signed-in user**, so UC itself enforces both for the real viewer.

- App: https://stryker-uc09-concur-spend-7474646946702553.aws.databricksapps.com
- UC schema: `serverless_stable_bico5u_catalog.stryker_uc09_concur_spend` (29 tables, 14 functions)
- Lakebase: project `stryker-demo`, branch `production`, schema `stryker_uc09_concur_spend` (8 tables, workflow state only)
- Job: `stryker-uc09-concur-spend-medallion` (serverless, schedule PAUSED, triggered from Admin)

Full documentation: [docs/PROJECT_DOCUMENTATION.md](docs/PROJECT_DOCUMENTATION.md) · API: [docs/API_CONTRACT.md](docs/API_CONTRACT.md) ·
resources created: [CREATED_RESOURCES.md](CREATED_RESOURCES.md).

## Screens
How It Works · Spend Overview · Org Drill-down · Report Explorer · AppZen Audit Queue · Outbox · Governance (live proof) ·
Data Model (ER explorer) · Admin (roles, UC entitlements, medallion job). Admins get a **View as employee** switcher.

## Layout
```
app/                      deployed app source (app.py at the root, backend/ package, static/ = built frontend)
  backend/catalog_model.py  every UC table, column, comment, mask, row filter, key (one source of truth)
  backend/synth.py          deterministic synthetic Workday / Concur / AppZen sources (deployer = VP node)
  backend/medallion.py      bronze -> silver -> gold SQL, UC functions, masks, row filters, grants, JIT elevation
  backend/rules.py          THE shared rule module (org scope = Python twin of can_principal_see), SLA, insights
  backend/service.py        request identity + the guarded read choke point (OBO / app rule / view as / snapshot)
  backend/api.py            HTTP API (reads never 500, writes fail loudly)
frontend/                 React 19 + Vite 8 + Tailwind v4 tokens + framer-motion + recharts + React Flow
pipeline/medallion_job.py serverless job entry point
scripts/                  seed_uc.py, deploy.sh, export_snapshot.py, live_check.py, parity_native.py, smoke_playwright.py
tests/                    offline pytest (fakes)          frontend/src/**/*.test.ts(x)  vitest
```

## Redeploy
```bash
scripts/deploy.sh                    # npm build -> bundle validate/deploy -> start app -> status
scripts/deploy.sh --reseed           # + regenerate bronze through the job (reseed=true)
uv run --with databricks-sdk python scripts/seed_uc.py      # local full build as the deployer (first install)
```
Tests: `cd frontend && npx vitest run` · `uv run --no-project --python 3.11 --with fastapi --with httpx --with pytest
--with databricks-sdk --with "psycopg[binary]" --with psycopg-pool python -m pytest tests` · live:
`scripts/live_check.py --workflow`, `scripts/parity_native.py`, `scripts/smoke_playwright.py`.
