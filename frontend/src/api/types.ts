// TypeScript types for the UC09 API contract (docs/API_CONTRACT.md is the source of truth).
// Every read carries `meta`; writes return their own bodies and fail with {"detail": "..."}.

// ── common envelope ────────────────────────────────────────────────────────────────────────────────────────
export type Meta = {
  source: "uc" | "lakebase" | "uc+lakebase" | "synthetic"; // where the data came from
  mode: "obo" | "app_rule" | "view_as" | "synthetic"; // how row-level security was applied
  //   obo      = query ran with the viewer's own token; UC row filter + masks applied natively
  //   app_rule = query ran as the app SP; the shared hierarchy rule (same as the UC filter) applied server-side
  //   view_as  = admin "View as employee"; app SP query + shared rule for the persona; PII always masked
  viewer_email: string; // the real signed-in user (X-Forwarded-Email)
  scope_worker_id: string | null; // Workday worker whose org scope is applied (null = all rows)
  scope_label: string; // e.g. "Your org (14 people)", "All rows (FINANCE_AUDIT)"
  pii: "masked" | "unmasked"; // whether UC returned masked PII for this request
  as_of: string; // ISO timestamp
  note?: string; // degradation / explanation text (shown in the source pill tooltip)
};

export type AppRole = "admin" | "appzen_reviewer" | "viewer";
export type DataEntitlement = "PII_UNMASK" | "FINANCE_AUDIT";

// ── GET /api/health ────────────────────────────────────────────────────────────────────────────────────────
export type Health = { ok: true; version: string };

// ── GET /api/me ────────────────────────────────────────────────────────────────────────────────────────────
export type Worker = {
  worker_id: string;
  name: string; // name is MASKED unless pii == "unmasked"
  job_title: string;
  management_level: number;
  level_label: string; // 1..5, "L2 · Vice President"
  country: string;
  org_name: string;
  cost_center_id: string;
  manager_worker_id: string | null;
  worker_status: string;
  reportee_count?: number; // all reportees, any depth
  is_deployer?: boolean;
};

export type Me = {
  meta: Meta;
  email: string;
  app_roles: AppRole[];
  is_admin: boolean;
  data_entitlements: DataEntitlement[]; // UC entitlements of the real viewer
  obo_available: boolean;
  worker: Worker | null; // the viewer's Workday worker (null if not in Workday)
  view_as: Worker | null; // the persona being viewed (admins), else null
  can_view_as: boolean;
};

// ── GET /api/personas (admin) ──────────────────────────────────────────────────────────────────────────────
export type PersonasResponse = { meta: Meta; personas: Worker[] };

// ── GET /api/overview ──────────────────────────────────────────────────────────────────────────────────────
export type OverviewKpis = {
  total_spend_usd: number;
  reports: number;
  entries: number;
  employees_with_spend: number;
  avg_per_report_usd: number;
  hcp_spend_usd: number;
  hcp_interactions: number;
  hcp_over_cap: number;
  high_risk_spend_usd: number;
  high_risk_pct: number;
  open_findings: number;
  potential_recovery_usd: number;
  unexpensed_card_usd: number;
  unexpensed_card_count: number;
  oldest_unexpensed_days: number;
  overdue_approvals: number;
};

export type Insight = {
  id: string;
  severity: "high" | "medium" | "low";
  title: string;
  detail: string;
  metric?: string;
  link?: string;
};

export type Overview = {
  meta: Meta;
  kpis: OverviewKpis;
  trend: { month: string; spend_usd: number; entries: number; high_risk_usd: number }[]; // "2026-07"
  by_expense_type: { expense_type: string; spend_usd: number; entries: number }[];
  by_country: { country: string; spend_usd: number; entries: number }[]; // employee home country
  by_cost_center: { cost_center_id: string; cost_center_name: string; spend_usd: number }[]; // allocation grain
  top_spenders: {
    worker_id: string;
    name: string;
    job_title: string;
    country: string;
    spend_usd: number;
    entries: number;
    high_risk_entries: number;
  }[]; // top 8
  risk_heatmap: {
    rows: string[]; // expense types
    cols: string[]; // AppZen flags
    cells: { row: string; col: string; count: number; spend_usd: number }[];
  };
  insights: Insight[]; // rule-computed, e.g. HCP cap, unexpensed card aging
};

// ── GET /api/org/tree ──────────────────────────────────────────────────────────────────────────────────────
export type OrgNode = Worker & {
  own_spend_usd: number;
  rollup_spend_usd: number; // rollup = own + all reportees in scope
  own_entries: number;
  rollup_entries: number;
  high_risk_entries: number;
  depth: number;
  children: OrgNode[];
};
export type OrgTree = { meta: Meta; root: OrgNode; total_people: number };

// ── GET /api/reports, GET /api/reports/{report_id} ─────────────────────────────────────────────────────────
export type ReportRow = {
  report_id: string;
  report_name: string;
  employee_id: string;
  employee_name: string; // masked
  submit_date: string | null;
  approval_status: string;
  payment_status: string;
  total_usd: number;
  entries: number;
  currency: string;
  high_risk_entries: number;
  days_pending: number | null;
};
export type ReportsResponse = { meta: Meta; reports: ReportRow[] };

export type RiskLevel = "HIGH" | "MEDIUM" | "LOW";

export type AppZenResult = { risk_score: number; risk_level: RiskLevel; flags: string[]; recommended_action: string };

export type ReportEntry = {
  entry_id: string;
  expense_type: string;
  transaction_date: string;
  vendor_name: string;
  vendor_city: string;
  vendor_country: string;
  transaction_amount: number;
  transaction_currency: string;
  amount_usd: number;
  payment_type: string;
  receipt_status: string;
  business_purpose: string;
  card_last4: string | null; // masked card ("**** **** **** 4242")
  appzen: AppZenResult | null;
  allocations: { allocation_id: string; cost_center_id: string; cost_center_name: string; pct: number; amount_usd: number }[];
  attendees: {
    attendee_name: string;
    attendee_type: string;
    is_hcp: boolean;
    institution: string;
    npi: string | null;
    amount_usd: number;
  }[];
  itemizations: { itemization_type: string; amount: number; is_personal: boolean }[];
};

export type ReportDetail = {
  meta: Meta;
  report: ReportRow & { purpose: string; policy_name: string; approver_name: string; sae_batch_id: string };
  employee: Worker & { work_email: string; national_id: string; bank_account: string; home_address: string };
  entries: ReportEntry[];
  masked_fields: string[]; // e.g. ["employee.name","employee.work_email","employee.national_id","attendees.attendee_name",...]
};

// ── findings (AppZen audit queue) ──────────────────────────────────────────────────────────────────────────
export type FindingStatus = "OPEN" | "APPROVED" | "FLAGGED" | "RECOVERY";
export type Finding = {
  entry_id: string;
  report_id: string;
  employee_id: string;
  employee_name: string;
  manager_worker_id: string | null;
  expense_type: string;
  vendor_name: string;
  transaction_date: string;
  amount_usd: number;
  risk_score: number;
  risk_level: RiskLevel;
  flags: string[];
  flag_details: string;
  recommended_action: "APPROVE" | "REVIEW" | "RECOVER";
  potential_recovery_usd: number;
  audited_at: string;
  status: FindingStatus;
  reviewer: string | null;
  reason: string | null;
  recovery_amount_usd: number | null;
  version: number;
  age_days: number;
  sla_days: number;
  sla_breached: boolean;
};
export type SlaRule = { risk_level: string; sla_days: number; action: string };
export type FindingsResponse = { meta: Meta; findings: Finding[]; sla_rules: SlaRule[] };

export type DispositionAction = "APPROVE" | "FLAG" | "RECOVER";
export type DispositionRequest = {
  action: DispositionAction;
  reason: string; // min 5 chars
  recovery_amount_usd?: number;
  expected_version: number;
};
export type DispositionResponse = { finding: Finding; history_id: number; outbox_id: number | null };

export type FindingHistoryItem = {
  id: number;
  action: string;
  from_status: string;
  to_status: string;
  reason: string;
  recovery_amount_usd: number | null;
  actor: string;
  acted_at: string;
};
export type FindingHistoryResponse = { meta: Meta; history: FindingHistoryItem[] };

// ── outbox ─────────────────────────────────────────────────────────────────────────────────────────────────
export type OutboxMsg = {
  id: number;
  kind: "ESCALATION" | "REMINDER" | "RECOVERY_NOTICE";
  channel: "TEAMS" | "EMAIL";
  recipient: string;
  subject: string;
  body: string;
  status: "SIMULATED" | "SENT" | "FAILED";
  related_entry_id: string | null;
  created_at: string;
};
export type RunSlaResponse = { evaluated: number; breached: number; created: number; messages: OutboxMsg[] };
export type OutboxResponse = {
  meta: Meta;
  messages: OutboxMsg[];
  channels: { teams: "configured" | "simulated"; email: "configured" | "simulated" };
};

// ── governance ─────────────────────────────────────────────────────────────────────────────────────────────
export type EntitlementRow = {
  principal: string;
  entitlement: string;
  reason: string;
  granted_by: string;
  granted_at: string;
  expires_at: string | null;
};

export type Governance = {
  meta: Meta;
  masks: { table: string; column: string; mask_function: string; masked_example: string; layer: "bronze" | "silver" | "gold" }[];
  row_filters: { table: string; filter_function: string; columns: string[]; layer: string }[];
  functions: { name: string; kind: "mask" | "row_filter" | "helper"; definition: string; comment: string }[];
  entitlements: EntitlementRow[];
  access_matrix: {
    persona: string;
    worker_id: string;
    level_label: string;
    rows_visible: number;
    spend_usd: number;
    pii: "masked" | "unmasked";
    basis: string;
  }[];
  entitlement_history: { version: number; timestamp: string; user: string; operation: string }[];
  explanation: string[];
};

export type GovernanceProof = {
  meta: Meta;
  as_you: {
    sql: string;
    mode: "obo" | "app_rule";
    rows_visible: number;
    spend_usd: number;
    sample: { employee_id: string; employee_name: string; amount_usd: number }[];
    app_rule_rows: number;
    match: boolean;
  } | null;
  mask_function: { sql: string; input_hint: string; output: string } | null;
  parity: {
    persona: string;
    worker_id: string;
    uc_rows: number;
    app_rows: number;
    uc_spend_usd: number;
    app_spend_usd: number;
    match: boolean;
  }[];
  all_match: boolean;
  run_id: number | null;
};

// ── GET /api/data-model (er-data-model skill's native shape) ───────────────────────────────────────────────
export type DataModelColumn = { name: string; type: string; comment: string; masked: boolean; mask_function: string | null };
export type DataModelTable = {
  name: string;
  table: string; // "<logical schema>.<name>"
  full_name: string;
  schema: string;
  layer: string;
  comment: string;
  row_count: number | null;
  primary_key: string[];
  primary_key_source: "declared";
  domain: string;
  row_filter: string | null;
  columns: DataModelColumn[];
};
export type DataModelSchema = {
  name: "bronze" | "silver" | "gold" | "security";
  layer: string;
  full_name: string;
  comment: string;
  tables: DataModelTable[];
};
export type LakebaseTable = {
  name: string;
  full_name: string;
  schema: string;
  store: "lakebase";
  comment: string;
  row_count: number | null;
  primary_key: string[];
  domain: string;
  columns: { name: string; type: string; nullable: boolean; comment: string }[];
};
export type DataModel = {
  meta: Meta;
  catalog: string; // "serverless_stable_bico5u_catalog"
  schemas: DataModelSchema[];
  lakebase: { schema: "stryker_uc09_concur_spend"; tier: "lakebase" | "unavailable"; tables: LakebaseTable[] };
  domains: { id: string; name: string; summary: string; tables: string[] /* table ids */ }[];
  relationships: {
    id: string;
    from: string;
    to: string;
    label: string;
    from_table: string;
    from_columns: string[];
    to_table: string;
    to_columns: string[];
    kind: "medallion" | "logical" | "security";
    enforced: false;
  }[];
  architecture: {
    nodes: {
      id: string;
      label: string;
      vendor?: string;
      kind: "external" | "uc" | "lakebase" | "app" | "users" | "governance";
      zone: "outside" | "inside";
      col: number;
      row: number;
      lane?: string;
      products?: string[];
      logo?: string | null;
      mono?: string;
      summary: string;
      facts?: { label: string; value: string }[];
      targets?: string[];
    }[];
    edges: { from: string; to: string; label: string; kind?: string }[];
  };
};

// ── GET /api/platform/resources ────────────────────────────────────────────────────────────────────────────
export type PlatformResources = { groups: { title: string; items: { label: string; value: string; url: string | null }[] }[] };

// ── admin ──────────────────────────────────────────────────────────────────────────────────────────────────
export type AdminRoles = {
  meta: Meta;
  assignments: { email: string; role: string; granted_by: string; granted_at: string }[];
  audit: { id: number; action: "GRANT" | "REVOKE"; email: string; role: string; actor: string; reason: string; at: string }[];
  roles: string[];
};
export type RoleChange = { email: string; role: string; reason: string };

export type AdminEntitlements = {
  meta: Meta;
  entitlements: EntitlementRow[];
  audit: { id: number; action: string; principal: string; entitlement: string; actor: string; reason: string; at: string }[];
  obo_available: boolean;
};
export type EntitlementChange = { principal: string; entitlement: DataEntitlement; reason: string };

export type AdminJobs = {
  meta: Meta;
  job: { job_id: number | null; name: string; url: string | null };
  runs: { run_id: number; state: string; result: string | null; started_at: string; duration_s: number | null; url: string }[];
};
export type RebuildResponse = { run_id: number; url: string };
