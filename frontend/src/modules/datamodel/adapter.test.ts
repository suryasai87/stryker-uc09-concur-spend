import { describe, expect, it } from "vitest";
import fixture from "./__fixtures__/data-model.json";
import { DEFAULT_LAKEBASE_SCHEMA, archKind, humanize, inferPrimaryKey, parseEnd, toErModel } from "./adapter";

const LB = DEFAULT_LAKEBASE_SCHEMA;

/** The UC09 GET /api/data-model payload without the additive ER fields (what an older backend returns). */
function v1Payload(): unknown {
  const d = JSON.parse(JSON.stringify(fixture)) as Record<string, unknown>;
  delete d.domains;
  delete d.relationships;
  delete d.architecture;
  const strip = (t: Record<string, unknown>) => { delete t.domain; delete t.primary_key_source; if (!("store" in t)) delete t.primary_key; };
  for (const s of d.schemas as { tables: Record<string, unknown>[] }[]) s.tables.forEach(strip);
  (d.lakebase as { tables: Record<string, unknown>[] }).tables.forEach(strip);
  return d;
}

const MINIMAL = {
  catalog: "demo",
  schemas: [
    { name: "silver", comment: "Conformed to USD with the current manager chain.", tables: [
      { name: "silver_worker", row_count: 12, columns: [{ name: "worker_id", type: "STRING", comment: "Workday worker" }, { name: "name", type: "STRING", masked: true, mask_function: "c.s.mask_name" }] },
      { name: "silver_expense_entry", row_count: 48, row_filter: "c.s.org_scope_filter(worker_id)", columns: [{ name: "entry_id", type: "STRING" }, { name: "worker_id", type: "STRING" }, { name: "amount_usd", type: "DECIMAL(18,2)" }] },
    ] },
    { name: "bronze", comment: "Extracts as landed.", tables: [
      { name: "bronze_concur_sae_entries", row_count: 4680, columns: [{ name: "transaction_date", type: "DATE" }, { name: "entry_id", type: "STRING" }] },
    ] },
  ],
  lakebase: { schema: LB, tables: [{ name: "disposition_history", row_count: 30, primary_key: ["id"],
    columns: [{ name: "id", type: "BIGINT", nullable: false }, { name: "entry_id", type: "TEXT", nullable: false }, { name: "worker_id", type: "TEXT", nullable: true }] }] },
};

describe("toErModel — full UC09 payload", () => {
  const m = toErModel(fixture);

  it("reads every Unity Catalog and Lakebase table with lanes, keys, masks, row filters and plain names", () => {
    expect(m.tables).toHaveLength(36);
    expect(m.tables.filter((t) => t.store === "lakebase")).toHaveLength(7);
    expect(m.lanes.map((l) => l.id)).toEqual(["bronze", "silver", "gold", "security", "lakebase"]);
    const spend = m.tables.find((t) => t.id === "gold.gold_spend_fact")!;
    expect(spend).toMatchObject({ name: "gold_spend_fact", label: "Spend fact (allocation grain)", lane: "gold", store: "uc", domain: "expenses", primaryKey: ["allocation_id"], pkSource: "declared" });
    expect(spend.rowFilter).toContain("org_scope_filter(employee_id)");
    expect(spend.columns[0]).toMatchObject({ name: "allocation_id", pk: true, masked: false });
    expect(m.tables.find((t) => t.id === "gold.gold_org_closure")!.primaryKey).toEqual(["ancestor_worker_id", "worker_id"]);
    const worker = m.tables.find((t) => t.id === "silver.silver_worker")!;
    expect(worker.columns.find((c) => c.name === "name")).toMatchObject({ masked: true });
    expect(worker.columns.find((c) => c.name === "name")!.maskFunction).toMatch(/mask_name$/);
    expect(worker.columns.filter((c) => c.masked).map((c) => c.name)).toEqual(["name", "work_email", "national_id", "bank_account", "home_address"]);
    expect(m.tables.flatMap((t) => t.columns).filter((c) => c.masked)).toHaveLength(20);
    expect(m.tables.filter((t) => t.rowFilter)).toHaveLength(20);
    expect(m.tables.find((t) => t.id === "silver.ref_fx_rates")!.lane).toBe("silver");
    expect(m.tables.find((t) => t.id === "security.data_entitlements")!).toMatchObject({ lane: "security", domain: "access", rowFilter: null });
    const fd = m.tables.find((t) => t.id === `${LB}.finding_disposition`)!;
    expect(fd).toMatchObject({ lane: "lakebase", store: "lakebase", pkSource: "api", domain: "audit" });
    expect(fd.columns.find((c) => c.name === "reviewer")!.nullable).toBe(true);
    expect(fd.columns.find((c) => c.name === "status")!.nullable).toBe(false);
    expect(m.lanes.find((l) => l.id === "bronze")!.meaning).toMatch(/^Extracts as landed from Workday/);
    expect(m.lanes.find((l) => l.id === "lakebase")!.storage).toBe(`Lakebase · ${LB} (lakebase)`);
  });

  it("takes the declared domains, relationships and architecture as-is (nothing derived)", () => {
    expect(m.derived).toEqual({ domains: false, relationships: false, architecture: false, primaryKeys: false });
    expect(m.domains.map((d) => d.id)).toEqual(["workforce", "expenses", "card", "attendees", "audit", "reference", "access", "notify"]);
    const all = m.domains.flatMap((d) => d.tables);
    expect(all).toHaveLength(36);
    expect(new Set(all).size).toBe(36);
    expect(m.relationships).toHaveLength(39);
    const audit = m.relationships.find((r) => r.from.table === `${LB}.entitlement_audit`)!;
    expect(audit).toMatchObject({ to: { table: "security.data_entitlements", columns: ["principal", "entitlement"] }, label: "change of entitlement", kind: "security" });
    expect(m.architecture.nodes.map((n) => n.id)).toEqual(expect.arrayContaining(["workday", "concur_sae", "concur_dds", "concur_ade", "appzen", "bronze", "gold", "governance", "lakebase", "app", "users"]));
    expect(m.architecture.edges.length).toBe(11);
    const wd = m.architecture.nodes.find((n) => n.id === "workday")!;
    expect(wd).toMatchObject({ zone: "outside", col: 0, mono: "WD", kind: "external", sub: "Workday HCM" });
    expect(wd.targets).toContain("bronze.bronze_workday_workers");
    const byId = (id: string) => m.architecture.nodes.find((n) => n.id === id)!;
    expect(byId("gold")).toMatchObject({ lane: "gold", kind: "layer" });
    expect(byId("governance")).toMatchObject({ lane: "security", kind: "service" });
    expect(byId("lakebase")).toMatchObject({ lane: "lakebase", kind: "store" });
    expect(byId("users")).toMatchObject({ lane: null, kind: "consumer" });
    expect(m.footnote).toContain("Stryker UC09");
  });
});

describe("toErModel — degraded payloads never crash", () => {
  it("v1 payload (no domains / relationships / architecture / keys): derives them and says so", () => {
    const m = toErModel(v1Payload());
    expect(m.tables).toHaveLength(36);
    expect(m.derived).toEqual({ domains: true, relationships: true, architecture: true, primaryKeys: true });
    expect(m.domains.map((d) => d.id)).toEqual(["layer:bronze", "layer:silver", "layer:gold", "layer:security", "layer:lakebase"]);
    expect(m.domains.flatMap((d) => d.tables).sort()).toEqual(m.tables.map((t) => t.id).sort());
    // FKs by key names: a *_id column that is another table's single-column key (the owner named after it wins)
    expect(m.relationships.some((r) => r.from.table === "gold.gold_spend_fact" && r.to.table === "silver.silver_cost_center")).toBe(true);
    expect(m.relationships.some((r) => r.from.table === "bronze.bronze_workday_workers" && r.to.table === "bronze.bronze_workday_sup_orgs")).toBe(true);
    expect(m.architecture.nodes.map((n) => n.id)).toEqual(["bronze", "silver", "gold", "security", "lakebase"]);
    expect(m.architecture.edges.map((e) => `${e.from}>${e.to}`)).toEqual(["bronze>silver", "silver>gold", "gold>security", "lakebase>gold"]);
  });

  it("minimal payload: lanes, derived domains, inferred keys, masks and the derived FKs", () => {
    const m = toErModel(MINIMAL);
    expect(m.tables.map((t) => t.id)).toEqual(["silver.silver_worker", "silver.silver_expense_entry", "bronze.bronze_concur_sae_entries", `${LB}.disposition_history`]);
    expect(m.lanes.map((l) => l.id)).toEqual(["bronze", "silver", "lakebase"]);
    expect(m.tables.find((t) => t.name === "silver_worker")!.primaryKey).toEqual(["worker_id"]);
    expect(m.tables.find((t) => t.name === "silver_worker")!.columns[1]).toMatchObject({ masked: true, maskFunction: "c.s.mask_name" });
    expect(m.tables.find((t) => t.name === "silver_expense_entry")!.rowFilter).toBe("c.s.org_scope_filter(worker_id)");
    expect(m.tables.find((t) => t.name === "bronze_concur_sae_entries")!.primaryKey).toEqual([]);
    // entry_id is a single-column key of silver_expense_entry only (disposition_history declares "id"), so both
    // the bronze extract and the Lakebase history point at it; worker_id points at silver_worker
    expect(m.relationships.map((r) => `${r.from.table}.${r.from.columns} → ${r.to.table}`)).toEqual([
      "silver.silver_expense_entry.worker_id → silver.silver_worker",
      "bronze.bronze_concur_sae_entries.entry_id → silver.silver_expense_entry",
      `${LB}.disposition_history.entry_id → silver.silver_expense_entry`,
      `${LB}.disposition_history.worker_id → silver.silver_worker`]);
    expect(m.domains.map((d) => d.name)).toEqual(["Silver · silver", "Bronze · bronze", `Lakebase · ${LB}`]);
  });

  it("garbage, envelopes and the flat spec shape", () => {
    for (const bad of [null, undefined, "x", 42, [], { schemas: 5 }, { lakebase: "nope" }]) {
      const m = toErModel(bad);
      expect(m.tables).toEqual([]);
      expect(m.domains).toEqual([]);
    }
    expect(toErModel({ data: MINIMAL, source: "bundled" }).tables).toHaveLength(4);
    const flat = toErModel({ schemas: { silver: "Conformed." }, tables: { "silver.silver_cost_center": { comment: "Cost centres", columns: [{ name: "cost_center_id", type: "STRING" }] } } });
    expect(flat.tables[0]).toMatchObject({ id: "silver.silver_cost_center", lane: "silver", primaryKey: ["cost_center_id"] });
    // relationships naming unknown tables or columns are dropped, not drawn
    const r = toErModel({ ...MINIMAL, relationships: [{ from: "silver.silver_worker.nope", to: "silver.silver_expense_entry.worker_id", label: "x" },
      ["silver.silver_worker.worker_id", "missing.table.id", "y"]] });
    expect(r.relationships).toEqual([]);
    expect(r.derived.relationships).toBe(false);
  });
});

describe("adapter helpers", () => {
  it("parses ends, infers keys, maps node kinds and humanizes names", () => {
    expect(parseEnd(`${LB}.role_audit.(email, role)`)).toEqual({ table: `${LB}.role_audit`, columns: ["email", "role"] });
    expect(parseEnd("gold.gold_spend_fact.allocation_id")).toEqual({ table: "gold.gold_spend_fact", columns: ["allocation_id"] });
    expect(parseEnd("silver_worker.worker_id", new Set(["silver.silver_worker"]))).toEqual({ table: "silver.silver_worker", columns: ["worker_id"] });
    expect(inferPrimaryKey([{ name: "entry_id" }, { name: "x" }])).toEqual(["entry_id"]);
    expect(inferPrimaryKey([{ name: "currency" }, { name: "rate_date" }])).toEqual([]);
    expect(humanize("silver_card_transaction")).toBe("Card transaction");
    expect(humanize("gold_org_closure")).toBe("Org closure");
    expect(humanize("ref_fx_rates")).toBe("Fx rates");
    expect(["external", "uc", "lakebase", "app", "users", "governance", "?"].map(archKind)).toEqual(["external", "layer", "store", "service", "consumer", "service", "service"]);
  });
});
