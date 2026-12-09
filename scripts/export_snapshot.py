"""Export the MASKED, all-rows snapshot the app falls back to when Unity Catalog is unreachable (labeled "Synthetic").

The exporter elevates the deployer with a 10-minute FINANCE_AUDIT entitlement (rows only; PII stays masked because the
deployer has no PII_UNMASK), reads the consumption tables through the UC masks, masks the security-table principals
with the UC mask function, writes app/backend/snapshot.json and removes the elevation.

  uv run --with databricks-sdk python scripts/export_snapshot.py
"""
from __future__ import annotations

import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from uc_sql import client, run  # noqa: E402

FQ = f"{os.getenv('UC_CATALOG', 'serverless_stable_bico5u_catalog')}.{os.getenv('UC_SCHEMA', 'stryker_uc09_concur_spend')}"
TABLES = ["silver_worker", "silver_cost_center", "silver_expense_report", "silver_expense_entry", "silver_expense_allocation",
          "silver_expense_attendee", "silver_expense_itemization", "silver_card_transaction", "silver_appzen_finding",
          "gold_spend_fact", "gold_attendee_spend", "gold_audit_finding", "gold_org_closure"]
NUM = {"DECIMAL", "DOUBLE", "FLOAT"}
INT = {"INT", "BIGINT", "LONG", "SHORT"}


def typed(w, stmt):
    resp = w.statement_execution.execute_statement(warehouse_id=os.getenv("UC09_WAREHOUSE", "caa78c73ee203340"), statement=stmt, wait_timeout="50s")
    while resp.status.state.value in ("PENDING", "RUNNING"):
        time.sleep(1)
        resp = w.statement_execution.get_statement(resp.statement_id)
    if resp.status.state.value != "SUCCEEDED":
        raise RuntimeError(resp.status.error.message if resp.status.error else resp.status.state)
    cols = [(c.name, c.type_name.value if c.type_name else "STRING") for c in resp.manifest.schema.columns]
    out = []
    for row in (resp.result.data_array or []) if resp.result else []:
        d = {}
        for (n, t), v in zip(cols, row):
            if v is None:
                d[n] = None
            elif t in NUM:
                d[n] = float(v)
            elif t in INT:
                d[n] = int(v)
            elif t == "BOOLEAN":
                d[n] = v in ("true", True)
            else:
                d[n] = v
        out.append(d)
    return out


def main() -> int:
    w = client()
    run(w, f"DELETE FROM {FQ}.sec_entitlement WHERE principal = lower(current_user()) AND entitlement = 'FINANCE_AUDIT'")
    run(w, f"""INSERT INTO {FQ}.sec_entitlement VALUES (lower(current_user()), 'FINANCE_AUDIT',
'Time-boxed snapshot export (masked, all rows) for the app fallback', current_user(), current_timestamp(),
current_timestamp() + INTERVAL 10 MINUTES)""")
    try:
        pii = run(w, f"SELECT {FQ}.pii_visible()")[1][0][0]
        if str(pii).lower() == "true":
            raise RuntimeError("refusing to export: PII is visible to this principal")
        tables = {t: typed(w, f"SELECT * FROM {FQ}.{t}") for t in TABLES}
        tables["sec_principal_map"] = typed(w, f"SELECT {FQ}.mask_email(principal) AS principal, worker_id, source FROM {FQ}.sec_principal_map")
        tables["sec_entitlement"] = typed(w, f"""SELECT CASE WHEN principal LIKE '%@%' THEN {FQ}.mask_email(principal) ELSE concat(left(principal, 8), '-****') END AS principal,
            entitlement, reason, {FQ}.mask_email(granted_by) AS granted_by, CAST(granted_at AS STRING) AS granted_at, CAST(expires_at AS STRING) AS expires_at
            FROM {FQ}.sec_entitlement WHERE entitlement <> 'PIPELINE' AND NOT (principal = lower(current_user()) AND entitlement = 'FINANCE_AUDIT')""")
    finally:
        run(w, f"DELETE FROM {FQ}.sec_entitlement WHERE principal = lower(current_user()) AND entitlement = 'FINANCE_AUDIT'")
    # never ship a clear email: assert nothing looks like a full address
    blob = json.dumps(tables)
    import re

    leaks = [m for m in re.findall(r"[A-Za-z0-9._%+-]{2,}@[A-Za-z0-9.-]+", blob) if "***@" not in m]
    if leaks:
        raise RuntimeError(f"snapshot contains clear emails: {leaks[:3]}")
    out = {"exported_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "masked": True, "tables": tables}
    path = os.path.join(ROOT, "app", "backend", "snapshot.json")
    with open(path, "w") as f:
        json.dump(out, f, indent=0, default=str)
    print(f"wrote {path}: " + ", ".join(f"{k}={len(v)}" for k, v in tables.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
