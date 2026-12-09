"""'Where it runs' deep links, built at request time from DATABRICKS_HOST + env (never hard-coded).
A failed lookup drops that item; the endpoint never fails."""
from __future__ import annotations

import logging

log = logging.getLogger("uc09.resources")


def groups(settings, host: str, workspace_client_factory=None, app_url: str | None = None) -> list[dict]:
    s = settings
    link = (lambda path: f"{host}{path}") if host else (lambda path: None)
    out = []
    app_items = [{"label": "Databricks App", "value": s.app_name, "url": link(f"/apps/{s.app_name}")}]
    if app_url:
        app_items.append({"label": "App URL", "value": app_url, "url": app_url})
    out.append({"title": "App", "items": app_items})
    out.append({"title": "Unity Catalog", "items": [
        {"label": "Schema", "value": s.fq, "url": link(f"/explore/data/{s.catalog}/{s.schema}")},
        {"label": "Gold spend fact (row-filtered)", "value": f"{s.fq}.gold_spend_fact", "url": link(f"/explore/data/{s.catalog}/{s.schema}/gold_spend_fact")},
        {"label": "Row filter function", "value": f"{s.fq}.rls_org_scope", "url": link(f"/explore/data/functions/{s.catalog}/{s.schema}/rls_org_scope")},
        {"label": "Entitlements table", "value": f"{s.fq}.sec_entitlement", "url": link(f"/explore/data/{s.catalog}/{s.schema}/sec_entitlement")},
    ]})
    lb_items = []
    project_uid = None
    if workspace_client_factory:
        try:
            w = workspace_client_factory()
            project_uid = w.postgres.get_project(name=f"projects/{s.lakebase_project}").uid
        except Exception as e:  # noqa: BLE001
            log.info("lakebase project lookup failed: %s", e)
    lb_items.append({"label": "Lakebase project", "value": s.lakebase_project,
                     "url": link(f"/lakebase/projects/{project_uid or s.lakebase_project}")})
    lb_items.append({"label": "Branch · endpoint", "value": f"{s.lakebase_branch.split('/')[-1]} · {s.lakebase_endpoint.split('/')[-1]}",
                     "url": link(f"/lakebase/projects/{project_uid}/branches/production") if project_uid else None})
    lb_items.append({"label": "Database · schema", "value": f"{s.lakebase_database} · {s.pg_schema}", "url": None})
    out.append({"title": "Lakebase", "items": lb_items})
    comp = []
    if s.warehouse_id:
        comp.append({"label": "SQL warehouse", "value": s.warehouse_id, "url": link(f"/sql/warehouses/{s.warehouse_id}")})
    if s.medallion_job_id:
        comp.append({"label": "Medallion job", "value": f"{s.app_name}-medallion ({s.medallion_job_id})", "url": link(f"/jobs/{s.medallion_job_id}")})
    out.append({"title": "Compute & jobs", "items": comp})
    return [g for g in out if g["items"]]
