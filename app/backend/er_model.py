"""GET /api/data-model payload in the er-data-model skill's native shape (schemas / lakebase / domains /
relationships / architecture), built from the declarative catalog model + live counts + Lakebase introspection."""
from __future__ import annotations

from . import catalog_model as cm

LAYER_SCHEMA = {"bronze": "bronze", "silver": "silver", "gold": "gold", "security": "security"}
SCHEMA_COMMENTS = {
    "bronze": "Sources as landed (Workday RaaS, Concur SAE / DDS / ADE, AppZen). PII masked + rows filtered in UC.",
    "silver": "Conformed: Workday current manager chain, USD amounts, normalised statuses, reference FX + policy.",
    "gold": "Business layer: allocation-grain spend fact, attendee spend, AppZen finding queue, org closure.",
    "security": "UC governance data read by the mask and row-filter functions (entitlements, principal map).",
}
LAKEBASE_DOMAIN = {
    "finding_disposition": "AppZen review workflow (Lakebase)", "finding_history": "AppZen review workflow (Lakebase)",
    "outbox": "AppZen review workflow (Lakebase)", "app_role": "App administration (Lakebase)",
    "app_role_audit": "App administration (Lakebase)", "entitlement_audit": "App administration (Lakebase)",
    "view_as_audit": "App administration (Lakebase)", "parity_run": "App administration (Lakebase)",
}
LAKEBASE_PK = {"finding_disposition": ["entry_id"], "finding_history": ["id"], "outbox": ["id"], "app_role": ["email", "role"],
               "app_role_audit": ["id"], "entitlement_audit": ["id"], "view_as_audit": ["admin_email", "persona_worker_id"],
               "parity_run": ["id"]}
DOMAIN_SUMMARY = {
    "Workday organisation": "Workers, supervisory orgs, the effective-dated manager chain, cost centres and the flattened org closure that drives row-level security.",
    "Concur expense (SAE)": "Standard Accounting Extract: report headers, entry lines and cost-centre allocations (the journal grain).",
    "Concur detail (DDS)": "Detail Data Set (our reading of DDS): hotel-folio itemizations and the corporate card transaction feed.",
    "Concur attendees (ADE)": "Attendee Detail Extract: who attended each meal / event, incl. healthcare professionals for transparency reporting.",
    "AppZen audit": "AI audit results per entry: risk score, flags and recommended action; dispositions are made in the app.",
    "Reference & policy": "FX to USD and the expense policy (receipt thresholds, per-attendee caps, HCP reportability).",
    "UC governance": "Entitlements (PII_UNMASK, FINANCE_AUDIT, time-boxed PIPELINE) and the principal-to-worker map read by the UC functions.",
    "Spend analytics (gold)": "The business report: spend fact at allocation grain and attendee spend; both row-filtered by org.",
    "AppZen review workflow (Lakebase)": "Reviewer dispositions with optimistic versioning, their full history and the notification outbox.",
    "App administration (Lakebase)": "App roles + audit, UC entitlement changes made from the app, view-as audit and parity runs.",
}


def table_id(t: cm.Table) -> str:
    return f"{LAYER_SCHEMA[t.layer]}.{t.name}"


def build(catalog: str, schema: str, pg_schema: str, counts: dict[str, int], lakebase_tables: list[dict] | None) -> dict:
    fq = f"{catalog}.{schema}"
    schemas = []
    for layer in ("bronze", "silver", "gold", "security"):
        tables = []
        for t in cm.ALL_TABLES:
            if t.layer != layer:
                continue
            tables.append({
                "name": t.name, "table": table_id(t), "full_name": f"{fq}.{t.name}", "schema": layer, "layer": layer,
                "comment": t.comment, "row_count": counts.get(t.name), "primary_key": list(t.primary_key),
                "primary_key_source": "declared", "domain": t.domain,
                "row_filter": f"{fq}.{cm.RLS_FUNCTION}(employee_id)" if t.row_filter else None,
                "producer": "synthetic source extract" if layer == "bronze" else "medallion job",
                "columns": [{"name": c.name, "type": c.type, "comment": c.comment, "masked": bool(c.mask),
                             "mask_function": f"{fq}.{c.mask}" if c.mask else None,
                             "primary_key": c.name in t.primary_key} for c in t.columns],
            })
        schemas.append({"name": layer, "layer": layer, "full_name": fq, "comment": SCHEMA_COMMENTS[layer], "tables": tables})

    lb_tables = []
    for lt in lakebase_tables or []:
        lb_tables.append({
            "name": lt["name"], "full_name": f"{pg_schema}.{lt['name']}", "schema": pg_schema, "store": "lakebase",
            "comment": lt.get("comment") or "", "row_count": lt.get("row_count"),
            "primary_key": lt.get("primary_key") or LAKEBASE_PK.get(lt["name"], []),
            "domain": LAKEBASE_DOMAIN.get(lt["name"], "App administration (Lakebase)"), "columns": lt["columns"],
        })

    domains: dict[str, list[str]] = {}
    for t in cm.ALL_TABLES:
        domains.setdefault(t.domain, []).append(table_id(t))
    for lt in lb_tables:
        domains.setdefault(lt["domain"], []).append(f"{pg_schema}.{lt['name']}")
    dom = [{"id": _slug(n), "name": n, "summary": DOMAIN_SUMMARY.get(n, ""), "tables": ids} for n, ids in domains.items()]

    rels = []
    for i, (frm, to, label, kind) in enumerate(cm.RELATIONSHIPS, start=1):
        ft, fc = frm.split(".")
        tt, tc = to.split(".")
        f_id, t_id = table_id(cm.BY_NAME[ft]), table_id(cm.BY_NAME[tt])
        rels.append({"id": f"rel-{i:02d}", "from": f"{f_id}.{fc}", "to": f"{t_id}.{tc}", "label": label, "from_table": f_id,
                     "from_columns": [fc], "to_table": t_id, "to_columns": [tc], "kind": kind, "enforced": False})
    if lb_tables:
        lbn = {t["name"] for t in lb_tables}
        extra = [("finding_disposition", "entry_id", "gold.gold_audit_finding", "entry_id", "disposition of finding"),
                 ("finding_history", "entry_id", f"{pg_schema}.finding_disposition", "entry_id", "history of disposition"),
                 ("outbox", "related_entry_id", "gold.gold_audit_finding", "entry_id", "notification about finding")]
        for j, (ft, fc, t_id, tc, label) in enumerate(extra, start=len(rels) + 1):
            if ft in lbn:
                rels.append({"id": f"rel-{j:02d}", "from": f"{pg_schema}.{ft}.{fc}", "to": f"{t_id}.{tc}", "label": label,
                             "from_table": f"{pg_schema}.{ft}", "from_columns": [fc], "to_table": t_id, "to_columns": [tc],
                             "kind": "logical", "enforced": False})

    return {"catalog": catalog, "schemas": schemas,
            "lakebase": {"schema": pg_schema, "tier": "lakebase" if lakebase_tables is not None else "unavailable", "tables": lb_tables},
            "domains": dom, "relationships": rels, "architecture": architecture(pg_schema)}


def architecture(pg_schema: str) -> dict:
    src = lambda i, label, vendor, mono, summary, targets, row: {  # noqa: E731
        "id": i, "label": label, "vendor": vendor, "kind": "external", "zone": "outside", "col": 0, "row": row, "logo": None,
        "mono": mono, "summary": summary, "targets": targets,
        "facts": [{"label": "App reads", "value": "Landed extract in bronze (referenced, never copied back)"},
                  {"label": "Write-back", "value": "No"}]}
    nodes = [
        src("workday", "Workday HCM", "Workers · sup orgs · manager chain", "WD", "System of record for people, org and cost centres",
            ["bronze.bronze_workday_worker", "bronze.bronze_workday_manager_chain", "bronze.bronze_workday_supervisory_org",
             "bronze.bronze_workday_cost_center"], 0),
        src("concur_sae", "Concur SAE", "Standard Accounting Extract", "SAE", "Report headers, entries, cost-centre allocations",
            ["bronze.bronze_concur_sae_report", "bronze.bronze_concur_sae_entry", "bronze.bronze_concur_sae_allocation"], 1),
        src("concur_dds", "Concur DDS", "Detail Data Set (interpreted)", "DDS", "Itemizations + corporate card transaction feed",
            ["bronze.bronze_concur_dds_itemization", "bronze.bronze_concur_dds_card_transaction"], 2),
        src("concur_ade", "Concur ADE", "Attendee Detail Extract", "ADE", "Attendees per entry incl. HCPs",
            ["bronze.bronze_concur_ade_attendee"], 3),
        src("appzen", "AppZen", "AI expense audit", "AZ", "Risk score, flags and recommended action per entry",
            ["bronze.bronze_appzen_audit_result"], 4),
        {"id": "bronze", "label": "Bronze", "kind": "uc", "zone": "inside", "col": 1, "row": 0, "lane": "bronze",
         "products": ["unity-catalog", "delta-lake"], "summary": "11 source tables as landed; masks + row filter already applied"},
        {"id": "silver", "label": "Silver", "kind": "uc", "zone": "inside", "col": 2, "row": 0, "lane": "silver",
         "products": ["unity-catalog", "delta-lake"], "summary": "Conformed people, expenses, attendees, card feed, findings (+ FX, policy)"},
        {"id": "gold", "label": "Gold", "kind": "uc", "zone": "inside", "col": 3, "row": 0, "lane": "gold",
         "products": ["unity-catalog", "delta-lake"], "summary": "Spend fact (allocation grain), attendee spend, finding queue, org closure"},
        {"id": "governance", "label": "UC governance", "kind": "uc", "zone": "inside", "col": 2, "row": 1, "lane": "security",
         "products": ["unity-catalog"], "summary": "9 column-mask functions + rls_org_scope row filter, driven by sec_entitlement + sec_principal_map"},
        {"id": "lakebase", "label": "Lakebase", "kind": "lakebase", "zone": "inside", "col": 3, "row": 1, "lane": "lakebase",
         "products": ["lakebase"], "summary": f"Postgres schema {pg_schema}: dispositions + history, roles, outbox, audits (no HR PII)"},
        {"id": "app", "label": "Concur Spend app", "kind": "app", "zone": "inside", "col": 4, "row": 0,
         "products": ["databricks-apps"], "summary": "FastAPI + React; queries UC on behalf of the viewer (OBO)"},
        {"id": "users", "label": "Managers · Finance audit", "kind": "users", "zone": "inside", "col": 5, "row": 0,
         "summary": "Each viewer sees own + reportees' spend; PII only with PII_UNMASK"},
    ]
    edges = [
        {"from": "workday", "to": "bronze", "label": "RaaS extract", "kind": "read"},
        {"from": "concur_sae", "to": "bronze", "label": "SAE batch", "kind": "read"},
        {"from": "concur_dds", "to": "bronze", "label": "DDS extract", "kind": "read"},
        {"from": "concur_ade", "to": "bronze", "label": "ADE extract", "kind": "read"},
        {"from": "appzen", "to": "bronze", "label": "audit results", "kind": "read"},
        {"from": "bronze", "to": "silver", "label": "conform · USD · current chain", "kind": "flow"},
        {"from": "silver", "to": "gold", "label": "allocation-grain fact · closure", "kind": "flow"},
        {"from": "governance", "to": "gold", "label": "masks + row filter on every layer", "kind": "flow"},
        {"from": "gold", "to": "app", "label": "SQL as the viewer (OBO)", "kind": "publish"},
        {"from": "app", "to": "lakebase", "label": "dispositions · roles · outbox", "kind": "write"},
        {"from": "app", "to": "users", "label": "org-scoped, masked report", "kind": "publish"},
    ]
    return {"nodes": nodes, "edges": edges}


def _slug(s: str) -> str:
    return "".join(ch.lower() if ch.isalnum() else "-" for ch in s).strip("-").replace("--", "-")
