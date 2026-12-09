# UC09 Concur Spend: API contract (frontend ⇄ FastAPI)

All endpoints are under `/api`. JSON only. Every **read** returns HTTP 200 (never 500): on failure the
backend degrades to a labeled synthetic payload and sets `meta.source = "synthetic"`. **Writes** fail loudly
with 400 / 403 / 409 / 503 and a body `{"detail": "<human message>"}`.

## Common envelope: `meta`

Every read response has a top-level `meta` object:

```ts
type Meta = {
  source: "uc" | "lakebase" | "uc+lakebase" | "synthetic";   // where the data came from
  mode: "obo" | "app_rule" | "view_as" | "synthetic";        // how row-level security was applied
  //   obo      = query ran with the viewer's own token; UC row filter + masks applied natively
  //   app_rule = query ran as the app SP; the shared hierarchy rule (same as the UC filter) applied server-side
  //   view_as  = admin "View as employee"; app SP query + shared rule for the persona; PII always masked
  viewer_email: string;            // the real signed-in user (X-Forwarded-Email)
  scope_worker_id: string | null;  // Workday worker whose org scope is applied (null = all rows)
  scope_label: string;             // e.g. "Your org (14 people)", "All rows (FINANCE_AUDIT)"
  pii: "masked" | "unmasked";      // whether UC returned masked PII for this request
  as_of: string;                   // ISO timestamp
  note?: string;                   // degradation / explanation text (show in the source pill tooltip)
};
```

The frontend shows a **source pill** on every page from `meta` (green "Unity Catalog · as you (OBO)",
blue "Unity Catalog · app rule", violet "View as <persona>", **amber "Synthetic"** when `source=="synthetic"`).

## View-as (admins only)

The frontend sends header `X-UC09-View-As: <worker_id>` on every request while a persona is selected
(persist the choice in `localStorage` key `uc09.viewAs`). Non-admins: the header is ignored and
`meta.note` says so. While viewing as a persona, all **writes return 403** ("exit View as to act").

## Endpoints

### `GET /api/health` → `{ ok: true, version: string }`

### `GET /api/me`
```ts
{
  meta: Meta,
  email: string,
  app_roles: ("admin" | "appzen_reviewer" | "viewer")[],
  is_admin: boolean,
  data_entitlements: ("PII_UNMASK" | "FINANCE_AUDIT")[],   // UC entitlements of the real viewer
  obo_available: boolean,
  worker: Worker | null,            // the viewer's Workday worker (null if not in Workday)
  view_as: Worker | null,           // the persona being viewed (admins), else null
  can_view_as: boolean
}
type Worker = {
  worker_id: string; name: string;           // name is MASKED unless pii == "unmasked"
  job_title: string; management_level: number; level_label: string;  // 1..5, "L2 · Vice President"
  country: string; org_name: string; cost_center_id: string;
  manager_worker_id: string | null; worker_status: string;
  reportee_count?: number;                   // all reportees, any depth
  is_deployer?: boolean;
};
```

### `GET /api/personas` (admin) → `{ meta, personas: Worker[] }`
All Workday workers ordered by management level then name, `reportee_count` filled.

### `GET /api/overview`
```ts
{
  meta: Meta,
  kpis: {
    total_spend_usd: number; reports: number; entries: number; employees_with_spend: number;
    avg_per_report_usd: number; hcp_spend_usd: number; hcp_interactions: number; hcp_over_cap: number;
    high_risk_spend_usd: number; high_risk_pct: number; open_findings: number;
    potential_recovery_usd: number; unexpensed_card_usd: number; unexpensed_card_count: number;
    oldest_unexpensed_days: number; overdue_approvals: number;
  },
  trend: { month: string; spend_usd: number; entries: number; high_risk_usd: number }[],   // "2026-07"
  by_expense_type: { expense_type: string; spend_usd: number; entries: number }[],
  by_country: { country: string; spend_usd: number; entries: number }[],     // employee home country
  by_cost_center: { cost_center_id: string; cost_center_name: string; spend_usd: number }[],  // allocation grain
  top_spenders: { worker_id: string; name: string; job_title: string; country: string;
                  spend_usd: number; entries: number; high_risk_entries: number }[],   // top 8
  risk_heatmap: { rows: string[]; cols: string[];        // rows = expense types, cols = AppZen flags
                  cells: { row: string; col: string; count: number; spend_usd: number }[] },
  insights: { id: string; severity: "high" | "medium" | "low"; title: string; detail: string;
              metric?: string; link?: string }[]          // rule-computed, e.g. HCP cap, unexpensed card aging
}
```

### `GET /api/org/tree`
```ts
{ meta, root: OrgNode, total_people: number }
type OrgNode = Worker & {
  own_spend_usd: number; rollup_spend_usd: number;     // rollup = own + all reportees in scope
  own_entries: number; rollup_entries: number; high_risk_entries: number;
  depth: number; children: OrgNode[];
};
```
Root = the scope worker (viewer or persona). For all-rows scope the root is the division head.

### `GET /api/reports?q=&status=&employee_id=` → `{ meta, reports: ReportRow[] }`
```ts
type ReportRow = {
  report_id: string; report_name: string; employee_id: string; employee_name: string;  // masked
  submit_date: string | null; approval_status: string; payment_status: string;
  total_usd: number; entries: number; currency: string; high_risk_entries: number;
  days_pending: number | null;
};
```

### `GET /api/reports/{report_id}`
```ts
{
  meta,
  report: ReportRow & { purpose: string; policy_name: string; approver_name: string; sae_batch_id: string },
  employee: Worker & { work_email: string; national_id: string; bank_account: string; home_address: string },
  entries: {
    entry_id: string; expense_type: string; transaction_date: string; vendor_name: string;
    vendor_city: string; vendor_country: string; transaction_amount: number; transaction_currency: string;
    amount_usd: number; payment_type: string; receipt_status: string; business_purpose: string;
    card_last4: string | null;           // masked card ("**** **** **** 4242")
    appzen: { risk_score: number; risk_level: "HIGH"|"MEDIUM"|"LOW"; flags: string[]; recommended_action: string } | null;
    allocations: { allocation_id: string; cost_center_id: string; cost_center_name: string; pct: number; amount_usd: number }[];
    attendees: { attendee_name: string; attendee_type: string; is_hcp: boolean; institution: string;
                 npi: string | null; amount_usd: number }[];
    itemizations: { itemization_type: string; amount: number; is_personal: boolean }[];
  }[],
  masked_fields: string[],    // e.g. ["employee.name","employee.work_email","employee.national_id","attendees.attendee_name",...]
}
```
404 if the report is outside the viewer's scope (row filter returns nothing).

### `GET /api/findings?status=&risk=` → `{ meta, findings: Finding[], sla_rules: SlaRule[] }`
```ts
type Finding = {
  entry_id: string; report_id: string; employee_id: string; employee_name: string;
  manager_worker_id: string | null; expense_type: string; vendor_name: string; transaction_date: string;
  amount_usd: number; risk_score: number; risk_level: "HIGH"|"MEDIUM"|"LOW"; flags: string[];
  flag_details: string; recommended_action: "APPROVE"|"REVIEW"|"RECOVER";
  potential_recovery_usd: number; audited_at: string;
  status: "OPEN" | "APPROVED" | "FLAGGED" | "RECOVERY";
  reviewer: string | null; reason: string | null; recovery_amount_usd: number | null;
  version: number; age_days: number; sla_days: number; sla_breached: boolean;
};
type SlaRule = { risk_level: string; sla_days: number; action: string };
```

### `POST /api/findings/{entry_id}/disposition`
Body `{ action: "APPROVE" | "FLAG" | "RECOVER", reason: string (min 5 chars), recovery_amount_usd?: number, expected_version: number }`
→ 200 `{ finding: Finding, history_id: number, outbox_id: number | null }`.
400 invalid (missing reason, recovery amount > entry amount), 403 (not reviewer/admin, out of scope, or
view-as), 409 (version conflict), 503 (Lakebase unavailable). RECOVER queues a SIMULATED recovery notice.

### `GET /api/findings/{entry_id}/history` → `{ meta, history: { id: number; action: string; from_status: string; to_status: string; reason: string; recovery_amount_usd: number|null; actor: string; acted_at: string }[] }`

### `POST /api/findings/run-sla` (reviewer/admin) → `{ evaluated: number, breached: number, created: number, messages: OutboxMsg[] }`

### `GET /api/outbox` → `{ meta, messages: OutboxMsg[], channels: { teams: "configured"|"simulated"; email: "configured"|"simulated" } }`
```ts
type OutboxMsg = { id: number; kind: "ESCALATION"|"REMINDER"|"RECOVERY_NOTICE"; channel: "TEAMS"|"EMAIL";
  recipient: string; subject: string; body: string; status: "SIMULATED"|"SENT"|"FAILED";
  related_entry_id: string | null; created_at: string };
```

### `GET /api/governance`
```ts
{
  meta,
  masks: { table: string; column: string; mask_function: string; masked_example: string; layer: "bronze"|"silver"|"gold" }[],
  row_filters: { table: string; filter_function: string; columns: string[]; layer: string }[],
  functions: { name: string; kind: "mask"|"row_filter"|"helper"; definition: string; comment: string }[],
  entitlements: { principal: string; entitlement: string; reason: string; granted_by: string; granted_at: string; expires_at: string|null }[],
  access_matrix: { persona: string; worker_id: string; level_label: string; rows_visible: number;
                   spend_usd: number; pii: "masked"|"unmasked"; basis: string }[],
  entitlement_history: { version: number; timestamp: string; user: string; operation: string }[],
  explanation: string[]
}
```

### `GET /api/governance/proof` → live proof (runs real queries each call)
```ts
{
  meta,
  as_you: { sql: string; mode: "obo"|"app_rule"; rows_visible: number; spend_usd: number;
            sample: { employee_id: string; employee_name: string; amount_usd: number }[];
            app_rule_rows: number; match: boolean },
  mask_function: { sql: string; input_hint: string; output: string },
  parity: { persona: string; worker_id: string; uc_rows: number; app_rows: number;
            uc_spend_usd: number; app_spend_usd: number; match: boolean }[],
  all_match: boolean, run_id: number | null
}
```

### `GET /api/data-model` → ER payload in the **er-data-model skill's native (MAPA) shape**
```ts
{ meta: Meta,
  catalog: string,                                  // "serverless_stable_bico5u_catalog"
  schemas: { name: "bronze"|"silver"|"gold"|"security"; layer: string; full_name: string; comment: string;
             tables: { name: string; table: string /* "<logical schema>.<name>" */; full_name: string; schema: string;
                       layer: string; comment: string; row_count: number|null; primary_key: string[];
                       primary_key_source: "declared"; domain: string; row_filter: string|null;
                       columns: { name: string; type: string; comment: string; masked: boolean; mask_function: string|null }[] }[] }[],
  lakebase: { schema: "stryker_uc09_concur_spend"; tier: "lakebase"|"unavailable";
              tables: { name: string; full_name: string; schema: string; store: "lakebase"; comment: string; row_count: number|null;
                        primary_key: string[]; domain: string; columns: { name: string; type: string; nullable: boolean; comment: string }[] }[] },
  domains: { id: string; name: string; summary: string; tables: string[] /* table ids */ }[],
  relationships: { id: string; from: string; to: string; label: string; from_table: string; from_columns: string[];
                   to_table: string; to_columns: string[]; kind: "medallion"|"logical"|"security"; enforced: false }[],
  architecture: { nodes: { id: string; label: string; vendor?: string; kind: "external"|"uc"|"lakebase"|"app"|"users"|"governance";
                           zone: "outside"|"inside"; col: number; row: number; lane?: string; products?: string[]; logo?: string|null;
                           mono?: string; summary: string; facts?: {label: string; value: string}[]; targets?: string[] }[],
                  edges: { from: string; to: string; label: string; kind?: string }[] } }
```
Table ids are `<logical schema>.<table>` (e.g. `gold.gold_spend_fact`, `stryker_uc09_concur_spend.finding_disposition` for
Lakebase). Logical schemas map to swimlanes: bronze, silver (incl. `ref_*` reference tables), gold, security
(entitlements, principal map), Lakebase. External systems (Workday, Concur SAE, Concur DDS, Concur ADE, AppZen) are
`zone: "outside"` nodes, "referenced, never copied" back. Columns with `masked: true` carry a UC column mask
(show a lock icon); tables with `row_filter` carry the org-hierarchy row filter.

### `GET /api/platform/resources` → `{ groups: { title: string; items: { label: string; value: string; url: string | null }[] }[] }`

### Admin (admin only; 403 otherwise)
- `GET /api/admin/roles` → `{ meta, assignments: { email: string; role: string; granted_by: string; granted_at: string }[], audit: { id: number; action: "GRANT"|"REVOKE"; email: string; role: string; actor: string; reason: string; at: string }[], roles: string[] }`
- `POST /api/admin/roles` `{ email, role, reason }` → 200 `{ ok: true }` (400 bad role/email)
- `POST /api/admin/roles/revoke` `{ email, role, reason }` → 200; **409 last-admin guard**
- `GET /api/admin/entitlements` → `{ meta, entitlements: [...same as governance...], audit: { id: number; action: string; principal: string; entitlement: string; actor: string; reason: string; at: string }[], obo_available: boolean }`
- `POST /api/admin/entitlements` `{ principal, entitlement: "PII_UNMASK"|"FINANCE_AUDIT", reason }` → runs as the admin (OBO) against UC; 503 if OBO unavailable; 400 for the app/pipeline principals
- `POST /api/admin/entitlements/revoke` `{ principal, entitlement, reason }`
- `GET /api/admin/jobs` → `{ meta, job: { job_id: number|null; name: string; url: string|null }, runs: { run_id: number; state: string; result: string|null; started_at: string; duration_s: number|null; url: string }[] }`
- `POST /api/admin/rebuild` → `{ run_id: number, url: string }` (triggers the medallion job)
