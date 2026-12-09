# Resources created by the UC09 builder (stryker-uc09-concur-spend)

Workspace: https://fevm-serverless-stable-bico5u.cloud.databricks.com (id 7474646946702553)

| Type | Name / id | Link | Notes |
|---|---|---|---|
| Databricks App | `stryker-uc09-concur-spend` | https://stryker-uc09-concur-spend-7474646946702553.aws.databricksapps.com | Bundle `concur_spend`; SP client id `203835d1-e95e-4f8a-ab1a-00d121b98c57`; user authorization scope `sql` |
| App service principal | `app-…` (auto-created with the app), client id `203835d1-e95e-4f8a-ab1a-00d121b98c57` | | UC grants: USE CATALOG, USE SCHEMA, SELECT on silver/gold/security tables; UC entitlement FINANCE_AUDIT (rows only, masked) |
| UC schema | `serverless_stable_bico5u_catalog.stryker_uc09_concur_spend` | /explore/data/serverless_stable_bico5u_catalog/stryker_uc09_concur_spend | 29 tables (bronze 11, ref 2, security 2, silver 10, gold 4) |
| UC functions | 14 in the schema: `principal_has_entitlement`, `pii_visible`, `in_org_scope`, `can_principal_see`, `rls_org_scope` (row filter), 9 `mask_*` column masks | | attached as masks on PII columns + row filter on 17 spend tables |
| Bundle files | `/Workspace/Users/<deployer>/.bundle/stryker-uc09-concur-spend/fevm` | | bundle root |
