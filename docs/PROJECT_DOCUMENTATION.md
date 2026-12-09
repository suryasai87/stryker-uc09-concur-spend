# Stryker UC09 · Concur spend report: project documentation

## 1. Requirement and interpretation

> Need to merge workday, concur (SAE, DDS & ADE) & APPZen data to create a report for business. All PII / sensitive data
> should be masked. Row level security, based on workday org structure, one should be able to see spend of all the reportees.

| Source | What it is here | Bronze tables |
|---|---|---|
| **Workday** | HCM system of record: workers (with HR PII), supervisory orgs, effective-dated **manager chain**, cost centres | `bronze_workday_worker`, `_supervisory_org`, `_manager_chain`, `_cost_center` |
| **Concur SAE** | *Standard Accounting Extract*: report headers, expense entries, cost-centre **allocations** (journal grain) | `bronze_concur_sae_report`, `_sae_entry`, `_sae_allocation` |
| **Concur DDS** | Not a published Concur acronym we could pin down. **Interpreted as the "Detail Data Set"**: the detailed report extract carrying **itemizations** (hotel folios) and the **corporate-card transaction feed** | `bronze_concur_dds_itemization`, `_dds_card_transaction` |
| **Concur ADE** | *Attendee Detail Extract*: attendees per entry, incl. **healthcare professionals (HCP)** and government officials, the medtech transparency (Sunshine Act / EFPIA) angle | `bronze_concur_ade_attendee` |
| **AppZen** | AI expense audit: per-entry risk score, flags (duplicate, out-of-policy, suspicious merchant, missing receipt, ...), recommended action | `bronze_appzen_audit_result` |

"Report for business" = the app's Spend Overview / Org Drill-down / Report Explorer / Audit Queue over the gold layer.
"All PII masked" = UC column masks on every PII column of **every** layer. "Row level security by Workday org" = a UC row
filter on every spend table: own spend + every reportee at any depth, from the **current** Workday manager chain.

## 2. Architecture

```
Workday ─┐                     ┌──────────── Unity Catalog (serverless_stable_bico5u_catalog.stryker_uc09_concur_spend) ───────────┐
Concur SAE┤ extracts (landed)   │ bronze (11) ──conform──> silver (10 + 2 ref) ──> gold: spend fact · attendee spend · findings · closure │
Concur DDS┼──────────────────> │   every PII column: COLUMN MASK (9 mask_* functions)      every spend table: ROW FILTER rls_org_scope    │
Concur ADE┤                     │   security: sec_entitlement (PII_UNMASK · FINANCE_AUDIT · PIPELINE)  sec_principal_map (principal→worker) │
AppZen ───┘                     └───────────────────────────────▲───────────────────────────────────────────────────────────────────────┘
                                                                │ SQL with the VIEWER's token (Apps user authorization, scope sql)
 medallion job (serverless, PAUSED schedule) ── rebuild ────────┤
                                                       ┌────────┴────────┐        ┌──────────────── Lakebase (stryker-demo / production) ─┐
 managers · finance audit · reviewers ── browser ────> │  Databricks App │ <────> │ schema stryker_uc09_concur_spend: dispositions +      │
                                                       │ FastAPI + React │        │ history, roles + audit, outbox, entitlement audit,    │
                                                       └─────────────────┘        │ view-as audit, parity runs (NO HR PII)                │
                                                                                  └───────────────────────────────────────────────────────┘
```

- **Stack**: Modern monolith. React 19.3 + Vite 8.4 + TypeScript + Tailwind v4 HSL tokens (dark default, light toggle,
  progressive type scale) + framer-motion + lucide + recharts + @xyflow/react, built into `app/static`, served by FastAPI
  `app.py` (`/assets` mount, SPA catch-all registered after `/api/*`). TypeScript is `7.1.0-dev` (the proxy serves no 7.0.x stable).
- **Deploy**: one bundle (`databricks.yml`, `resources/app.yml`, `resources/jobs.yml`). App resources: SQL warehouse
  `CAN_USE`, Lakebase `postgres` `CAN_CONNECT_AND_CREATE`, job `CAN_MANAGE_RUN`; `user_api_scopes: [sql]`.
  `BOOTSTRAP_ADMINS` and `deployer_email` are bundle variables set by `scripts/deploy.sh` from `databricks current-user me`.
- **Lakebase ownership**: the app SP runs idempotent migrations + seed-if-empty at startup, so it owns the schema
  (verified: `schema_owner = 203835d1-…`).

### Read path: one guarded choke point (`backend/service.py`)
| Mode | When | Who UC sees | Rows | PII |
|---|---|---|---|---|
| `obo` | normal request (user token forwarded) | the **viewer** | UC row filter | UC masks (clear only with PII_UNMASK) |
| `app_rule` | no user token on the request | app SP (FINANCE_AUDIT) | `rules.scope_for_principal(viewer)` | masked (SP has no PII_UNMASK) |
| `view_as` | admin picked a persona | app SP | `rules.scope_for_worker(persona)` | always masked |
| `synthetic` | UC unreachable | none | same rule over the **bundled masked snapshot** | masked |

Every response carries `meta` (source, mode, scope, pii, note) → the navbar **source pill** (amber "Synthetic" when degraded).
Reads never 500 (decorator → labeled synthetic payload); writes fail loudly (400/403/404/409/503).

**On-behalf-of-user check (done first, documented outcome)**: user authorization is enabled in this workspace. With
`user_api_scopes: [sql]` the proxy forwards `X-Forwarded-Access-Token`; a probe returned `current_user()` = the viewer's
email via that token and the SP's application id via app credentials.

## 3. Data model

All UC tables live in one schema; logical layers are table-name prefixes. Grain decisions:
- `gold_spend_fact` is at **SAE allocation grain** (entry × cost centre). `sum(allocated_amount_usd)` = total spend exactly
  (the last allocation of an entry takes the rounding remainder). Attendee counts and AppZen risk are **entry attributes**
  on the row, never multiplied; entry counts use `count(distinct entry_id)`. Test: fact total == entry total.
- `gold_attendee_spend` is at **attendee grain** (ADE). It is a separate fact, never joined back onto spend rows, so a
  5-attendee dinner is never counted 5 times.
- DDS itemizations **detail** a parent entry (they are not added to spend). `itemization_reconciles` checks they sum to it.
- `gold_org_closure`: manager → every reportee at any depth (`depth ≥ 1`), built with a recursive CTE from the **latest**
  manager-chain relationship per worker (so the Oct-2026 reorg is honoured and a terminated worker keeps his last manager).
  Self rows come from the principal map, which keeps the closure at 88 rows (≤ 100).

Row counts (final, after the last build) are in section 8.

### UC tables (29)
| Layer | Tables |
|---|---|
| bronze (11) | `bronze_workday_worker` 31 · `bronze_workday_supervisory_org` 18 · `bronze_workday_manager_chain` 33 · `bronze_workday_cost_center` 12 · `bronze_concur_sae_report` 28 · `bronze_concur_sae_entry` 80 · `bronze_concur_sae_allocation` 88 · `bronze_concur_dds_itemization` 69 · `bronze_concur_dds_card_transaction` 79 · `bronze_concur_ade_attendee` 70 · `bronze_appzen_audit_result` 80 |
| reference (2) | `ref_fx_rate` 7 · `ref_expense_policy` 10 |
| security (2) | `sec_entitlement` 3 · `sec_principal_map` 30 |
| silver (10) | `silver_worker` 31 · `silver_supervisory_org` 18 · `silver_cost_center` 12 · `silver_expense_report` 28 · `silver_expense_entry` 80 · `silver_expense_allocation` 88 · `silver_expense_attendee` 70 · `silver_expense_itemization` 69 · `silver_card_transaction` 79 · `silver_appzen_finding` 80 |
| gold (4) | `gold_spend_fact` 88 · `gold_attendee_spend` 70 · `gold_audit_finding` 80 · `gold_org_closure` 88 |

Every table and column has a UC COMMENT (from `backend/catalog_model.py`) plus tags `uc09_layer`, `uc09_domain`,
`uc09_source_system`, `uc09_contains_pii`. The ER explorer (`/data-model`) reads the same model; 33 declared logical FKs
(+3 Lakebase) are validated by tests.

### Lakebase tables (8, schema `stryker_uc09_concur_spend`)
`app_role`, `app_role_audit`, `finding_disposition` (optimistic `version`), `finding_history`, `outbox` (unique
`dedupe_key`), `entitlement_audit`, `view_as_audit`, `parity_run` (last 40 kept). Workers are referenced by Workday id
only; spend data deliberately stays in UC (copying it to Postgres would escape the row filter and masks).

## 4. Governance (Unity Catalog)

**Functions** (`serverless_stable_bico5u_catalog.stryker_uc09_concur_spend`):
- `principal_has_entitlement(p, ent)`: unexpired row in `sec_entitlement`.
- `pii_visible()` = PII_UNMASK or PIPELINE for `current_user()`.
- `in_org_scope(p, emp)`: p maps to a worker who **is** emp, or is an ancestor of emp in `gold_org_closure`.
- `can_principal_see(p, emp)` = FINANCE_AUDIT or PIPELINE for p, or `in_org_scope(p, emp)`.
- **Row filter** `rls_org_scope(employee_id)` = `can_principal_see(current_user(), employee_id)`, attached to **17** tables
  (every bronze/silver/gold table with employee-attributable spend).
- **Column masks** (9): `mask_person_name` (initials `M*** K***`), `mask_email` (`m***@domain`), `mask_national_id`
  (`***-**-1234`), `mask_bank_account` (`DE **** **** 1234`), `mask_card_number` (`**** **** **** 4242`), `mask_address`
  (`*** REDACTED ***`), `mask_phone`, `mask_dob` (1 Jan of the birth year), `mask_hcp_id` (NPI last 4). Attached to
  **34** columns across bronze, silver and gold.

**Entitlements** (`sec_entitlement`, a stand-in for account groups, which this builder cannot create):
| Principal | Entitlement | Effect |
|---|---|---|
| synthetic Director, Finance Compliance & T&E Audit | PII_UNMASK + FINANCE_AUDIT | clear PII, all rows |
| app service principal | FINANCE_AUDIT | all rows **masked**; the app applies the org rule itself for view-as / no-token |
| the build identity (deployer, during a build only) | PIPELINE, expires after 20 min | reads raw bronze to build silver/gold; deleted in `finally` |
| the deployer | none | an ordinary VP: own + 13 reportees, masked |

Why the time-boxed PIPELINE elevation: masks and filters are on bronze too, so a build reading bronze as a masked user
would write masked strings into silver. The build grants itself PIPELINE for ≤ 20 minutes (visible in the Delta history
of `sec_entitlement`, shown on the Governance page) and removes it when done.

**App SP grants**: `USE CATALOG`, `USE SCHEMA`, `SELECT` on the schema's tables, `EXECUTE` on the 14 functions (the
Governance page calls the masks on sample values and the parity check calls `can_principal_see`). No `MODIFY`: UC
entitlement changes from the Admin page run **with the admin's own token**, so UC authorises them.

## 5. Business rules (all in code, tested)
- **Org visibility**: own spend + all reportees at any depth from the current manager chain; FINANCE_AUDIT sees all;
  unmapped or terminated principals see nothing. One rule, two implementations: UC `can_principal_see` and
  `rules.scope_for_principal`; parity is proven live (section 8).
- **Reorg**: director 100110 moved from the International VP to the Americas VP on 2026-10-01; visibility follows the
  current line (the new VP sees her September spend, the old VP no longer does). **Transfer**: 100122 moved managers in August.
- **Termination**: 100130 (terminated 2026-10-15) keeps his last manager, so his September spend still rolls up.
- **HCP meal cap**: USD 125 per attendee (all heads) for `HCPML`; exactly one dinner breaks it (USD 144/head, 4 HCPs).
- **AppZen flags present**: DUPLICATE_EXPENSE (same vendor/date/amount on two reports), HCP_CAP_EXCEEDED, SUSPICIOUS_MERCHANT
  (MCC 7995), MISSING_RECEIPT (cash taxi over the receipt threshold), PERSONAL_ITEM (minibar in a folio), AMOUNT_MISMATCH
  (itemizations short by USD 112), LATE_SUBMISSION (96 days), WEEKEND_TRANSACTION, GOVERNMENT_OFFICIAL, OUT_OF_POLICY (business class, hotel cap).
- **Card feed**: 12 corporate-card transactions never expensed (aging insight, > 60 days flagged), 1 disputed.
- **Approvals**: reports pending manager approval > 10 days are an insight.
- **Dispositions** (governed-but-editable): reviewer approves / flags / recovers an AppZen recommendation with a reason
  (≥ 5 chars); RECOVER needs 0 < amount ≤ entry amount and queues a RECOVERY_NOTICE; APPROVED and RECOVERY are terminal,
  FLAGGED can be approved or recovered; optimistic `expected_version` → 409 on concurrent edits; **segregation of duties**:
  you cannot review your own expense (403); a finding outside your org scope is 404; view-as is read-only (403).
- **SLA rules** (computed from `audited_at` age, deduped per finding): HIGH > 3 days → ESCALATION to the employee's current
  manager + Teams compliance channel; MEDIUM > 7 days → REMINDER to the reviewer queue; LOW > 60 days → REMINDER.
- **Notifications**: Teams adapter (Adaptive Card to `TEAMS_WEBHOOK_URL`) and SMTP adapter run only when configured;
  otherwise rows are `SIMULATED` and shown on the Outbox page. Recipients are Workday ids (no PII in Lakebase).
- **Roles**: every signed-in user is a viewer; `appzen_reviewer` dispositions findings; `admin` manages roles, UC
  entitlements, View as and the rebuild. Bootstrap admin = `BOOTSTRAP_ADMINS` (deploy-time CLI user); every grant/revoke
  audited; last-admin guard (409).

## 6. Screens
1. **How It Works**: animated flow (sources → bronze → silver → gold → UC governance → app → users; Lakebase + job lane),
   steps legend, "Where it runs" deep links built from `DATABRICKS_HOST` (app, schema, fact table, row-filter function,
   entitlements table, Lakebase project/branch, warehouse, job).
2. **Spend Overview**: KPIs, monthly trend, by expense type / country / cost centre, top spenders (masked), policy-risk
   heatmap (expense type × AppZen flag), rule-computed insights.
3. **Org Drill-down**: tree of reportees with own and roll-up spend.
4. **Report Explorer**: reports → entries with allocations, attendees (HCP badge), itemizations, masked card, AppZen chip;
   masked fields visibly masked; 404 "not in your org scope".
5. **AppZen Audit Queue**: findings with SLA age, Approve / Flag / Recover dialog, history drawer, Run SLA check.
6. **Outbox**: notifications (SIMULATED unless adapters are configured).
7. **Governance**: masks, row filters, function definitions, entitlements, access matrix, entitlement Delta history, and
   the **live proof** (as-you query, mask function output, parity table).
8. **Data Model**: ER explorer (Architecture → Domains → Entities → Columns, swimlanes, Export SVG / PNG).
9. **Admin**: app roles, UC entitlements (on behalf of the admin), medallion job runs + rebuild.

## 7. How to redeploy
```bash
cd ~/code/stryker-uc09-concur-spend
scripts/deploy.sh                       # build frontend, bundle validate --strict, deploy, start, status
uv run --with databricks-sdk python scripts/seed_uc.py            # first install / full local reseed (as deployer)
uv run --with databricks-sdk python scripts/seed_uc.py --grants-only
uv run --with databricks-sdk python scripts/export_snapshot.py    # refresh the masked fallback snapshot
```
New workspace: set the bundle target host and variables (`catalog`, `schema`, `warehouse_id`, Lakebase paths), run
`deploy.sh` first (the SP must create its Postgres schema), then `seed_uc.py` (or the job with `reseed=true`).

## 8. Test results (2026-12-09, all run against the deployed app / live workspace)

| Suite | Command | Result |
|---|---|---|
| Offline pytest (rules, synthetic scenarios, SQL hygiene, ER model, snapshot masking, API contract with fakes: reads never 500 with UC or Lakebase down, writes 400/403/404/409/503) | `python -m pytest tests` | **50 passed** |
| vitest (shell, source pill, view-as header, overview, audit dialog + 409, governance parity + degraded proof, report masks, Where it runs, ER module) | `cd frontend && npx vitest run` | **79 passed / 17 files**; `tsc --noEmit` clean |
| Live API (`scripts/live_check.py --workflow`) | OAuth bearer | **ALL PASS (41 checks)**: `/` 200 HTML, 15 `/api/*` reads 200 with source `uc` / `uc+lakebase`, OBO mode, 5 view-as personas, parity, mask function, disposition 403 (view-as) / 400 / 409 / 200 + history + outbox, SLA run, role grant + revoke, UC PII_UNMASK grant → clear value → revoke → masked |
| Native multi-persona RLS (`scripts/parity_native.py`) | identity rebinding | **6 personas, 6 distinct row counts, all equal to the app's View-as** (see below) |
| Playwright smoke (`scripts/smoke_playwright.py`) | chrome, bearer via `context.route` | **12 pages PASS, no app console errors**; UI workflow Flag → status FLAGGED → history drawer; Lakebase row verified |
| Hygiene | `grep -rn "TODO\|FIXME\|mock" --include=*.py --include=*.ts*` (app, frontend/src, pipeline, scripts, tests) | **0 hits** |

**(a) Masks are applied in UC**, queried as the deployer (no entitlement, `pii_visible() = false`) through the SQL warehouse:
```
worker_id | full_name | work_email                | national_id | date_of_birth | home_address     | bank_account
100101    | E*** W*** | e***@stryker-demo.example | ***-**-8791 | 1985-01-01    | *** REDACTED *** | US **** **** 2891
100107    | L*** H*** | l***@stryker-demo.example | ***-**-5104 | 1997-01-01    | *** REDACTED *** | DE **** **** 8861
attendee: Healthcare Professional | R*** H*** | Emory University Hospital | ******0122      card: S*** T*** | **** **** **** 2727
mask_email('jane.doe@stryker.com') -> j***@stryker.com · mask_person_name('Jane Q Doe') -> J*** Q*** D*** · mask_dob(1980-06-15) -> 1980-01-01
information_schema: 34 masked columns, 17 row-filtered tables
```
Unmask path: the live workflow granted `PII_UNMASK` to the deployer from the Admin page (executed with the admin's token),
the report detail then returned a clear national id (`meta.pii = unmasked`); after revoke it was `***-**-0151` again.

**(b) Row filter returns different counts per persona and matches the app rule.**
Native (UC evaluates `current_user()` = the deployer, rebound to each persona's Workday worker):

| Persona (worker) | UC native allocation rows | UC entries | UC spend USD | UC findings | App View-as entries / spend / findings | match |
|---|---|---|---|---|---|---|
| VP Sales Americas, deployer (100102) | 48 | 43 | 20,386.68 | 43 | 43 / 20,386.68 / 43 | ✓ |
| Group President (100101) | 88 | 80 | 37,658.61 | 80 | 80 / 37,658.61 / 80 | ✓ |
| VP Finance & Compliance (100104) | 5 | 5 | 2,016.35 | 5 | 5 / 2,016.35 / 5 | ✓ |
| Director DACH (100107) | 13 | 12 | 4,876.63 | 12 | 12 / 4,876.63 / 12 | ✓ |
| Regional Sales Manager NE (100111) | 11 | 11 | 1,868.80 | 11 | 11 / 1,868.80 / 11 | ✓ |
| Sales Rep (100119) | 6 | 6 | 892.80 | 6 | 6 / 892.80 / 6 | ✓ |

In-app live proof (`/api/governance/proof`, stored in `parity_run`): UC `can_principal_see(p, employee_id)` vs
`rules.scope_for_principal` for 7 personas: 88/88, 48/48, 5/5, 88/88 (compliance director, FINANCE_AUDIT), 13/13, 11/11,
6/6 and "as you" (OBO) 48/48, all match (rows and USD).

**Row counts** (all within 1–100): UC: bronze 31 · 18 · 33 · 12 · 28 · 80 · 88 · 69 · 79 · 70 · 80; ref 7 · 10;
security 3 · 30; silver 31 · 18 · 12 · 28 · 80 · 88 · 70 · 69 · 79 · 80; gold 88 · 70 · 80 · 88. Lakebase: app_role 3 ·
app_role_audit 5 · finding_disposition 9 · finding_history 10 · outbox 36 · entitlement_audit 2 · view_as_audit 6 · parity_run 5.

**Deployment**: `databricks apps get` → compute ACTIVE, app RUNNING, active deployment SUCCEEDED, `user_api_scopes: [sql]`.
Medallion job runs: 2 × TERMINATED SUCCESS (347 s, 292 s), triggered from the app's Admin rebuild.

Screenshots: `docs/screenshots/` (01 How It Works · 02 Overview · 03 Org · 04 Reports · 05 Report detail · 06 Audit queue ·
07 Disposition dialog · 08 History · 09 Outbox · 10 Governance · 11 Live proof · 12 Data model · 13 Admin · 14 View as
director · 15 Overview light theme).

## 9. Found and fixed
| # | Found | Fix |
|---|---|---|
| 1 | Masks on bronze would make the medallion build read masked strings into silver | Time-boxed `PIPELINE` entitlement for the build identity, removed in `finally` |
| 2 | Spark SQL treats `''` as concatenation, corrupting names like `Max's` | Literals escape with backslash; test asserts no `''` |
| 3 | Closure with self rows needed 119 rows (> 100) | Closure stores strict ancestry (`depth ≥ 1`); self comes from the principal map |
| 4 | A terminated worker has no open manager relationship, so his spend vanished from his manager's view | Current manager = **latest** relationship per worker, not `effective_to IS NULL` |
| 5 | HCP cap detail said "per HCP" while the rule is per attendee | Detail + recovery amount aligned to per-attendee (5 heads) |
| 6 | Snapshot export leaked the deployer email via `granted_by` | Masked in the export; exporter refuses to write any clear email (and a test checks it) |
| 7 | Request body models defined inside the router factory → 422 under postponed annotations | Models moved to module level |
| 8 | App SP lacked SELECT on bronze and EXECUTE on functions → proof / data-model degraded | Grants extended; applied with `seed_uc.py --grants-only` and by every build |
| 9 | `CREATE OR REPLACE FUNCTION` on every rebuild dropped EXECUTE grants until the end of the build | Functions carry a DDL hash in their comment; replaced only when changed and re-granted immediately |
| 10 | Governance page crashed (`a.mode` of null) when the proof payload was degraded | Degraded notice + vitest |
| 11 | A degraded data-model payload was cached for 2 minutes | Only complete payloads are cached |
| 12 | Writes with Lakebase down returned 403 (roles unknown) | 503 "role cannot be verified" |
| 13 | LOW-risk SLA of 30 days produced 53 reminders | LOW SLA set to 60 days |

## 10. Decisions, limitations, deviations
- **Extra identities**: creating persona service principals was refused by the environment's permission policy. Native
  multi-persona RLS proof therefore uses **identity rebinding** (`scripts/parity_native.py`): the deployer's principal is
  rebound in `sec_principal_map` to each persona's worker, UC evaluates the row filter with the real `current_user()`, the
  result is compared with the app's View-as for that persona, and the binding is restored. Entitlements are per principal,
  so the compliance persona's FINANCE_AUDIT is proven through the UC function path (`can_principal_see`), not rebinding.
- **Entitlements table instead of account groups**: account groups cannot be created here; `sec_entitlement` is read by
  the functions exactly as `is_account_group_member()` would be. Swapping to groups is a one-line change per function.
- **DDS** is an interpretation (Detail Data Set: itemizations + card feed); documented above and in UC comments.
- **No AI agent / Genie**: the requirement is a governed report; none was added.
- Notifications are SIMULATED (no Teams webhook / SMTP in the demo workspace).
- During a medallion build (~6 minutes) the deployer is temporarily elevated (PIPELINE): the app shows all rows unmasked
  to the deployer for that window. This is visible in the entitlement history.
