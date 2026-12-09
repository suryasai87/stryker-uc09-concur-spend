# Resources created by the UC09 builder (stryker-uc09-concur-spend)

Workspace: https://fevm-serverless-stable-bico5u.cloud.databricks.com (id 7474646946702553)

| Type | Name / id | Link | Notes |
|---|---|---|---|
| Databricks App | `stryker-uc09-concur-spend` | https://stryker-uc09-concur-spend-7474646946702553.aws.databricksapps.com | Bundle `concur_spend`; SP client id `203835d1-e95e-4f8a-ab1a-00d121b98c57`; user authorization scope `sql` |
| App service principal | `app-…` (auto-created with the app), client id `203835d1-e95e-4f8a-ab1a-00d121b98c57` | | UC grants: USE CATALOG, USE SCHEMA, SELECT on the 29 tables, EXECUTE on the 14 functions; UC entitlement FINANCE_AUDIT (rows only, masked) |
| UC schema | `serverless_stable_bico5u_catalog.stryker_uc09_concur_spend` | /explore/data/serverless_stable_bico5u_catalog/stryker_uc09_concur_spend | 29 tables (bronze 11, ref 2, security 2, silver 10, gold 4), all with table + column comments and `uc09_*` tags |
| UC functions | 14 in the schema: `principal_has_entitlement`, `pii_visible`, `in_org_scope`, `can_principal_see`, `rls_org_scope` (row filter), 9 `mask_*` column masks | | attached as masks on PII columns + row filter on 17 spend tables |
| Job | `stryker-uc09-concur-spend-medallion` (id 1036628834762689) | /jobs/1036628834762689 | serverless, environment v3, schedule 06:00 UTC **PAUSED**, parameter `reseed` (default false); app SP has CAN_MANAGE_RUN |
| Lakebase Postgres schema | `stryker_uc09_concur_spend` in `projects/stryker-demo` / branch `production` / db `databricks_postgres` | /lakebase/projects/c2cf0a69-5bb0-418d-9332-58ec191a43e0 | owned by the app SP; 8 tables |
| Lakebase role | app SP role `203835d1-e95e-4f8a-ab1a-00d121b98c57` (LAKEBASE_OAUTH_V1), auto-created by the app's `postgres` resource | | |
| Bundle files | `/Workspace/Users/<deployer>/.bundle/stryker-uc09-concur-spend/fevm` | | bundle root |

Not created (attempted, refused by the environment's permission policy): persona service principals for native
multi-identity RLS tests. Replaced by the identity-rebinding parity test (`scripts/parity_native.py`).

No Genie space, volume, secret scope, dashboard, Buildpad entry, Confluence page, Google Doc or GitHub repo was created.
