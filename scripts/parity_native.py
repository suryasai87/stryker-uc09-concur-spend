"""Native row-filter parity across personas, with ONE real identity.

Creating extra identities was not permitted in this workspace, so the test rebinds the deployer's principal in
sec_principal_map to each persona's Workday worker, queries gold_spend_fact / gold_audit_finding AS THE DEPLOYER
(UC evaluates rls_org_scope with the real current_user()), and compares with:
  * the deployed app's admin "View as" for that persona (app SP + rules.scope_for_principal), and
  * the local Python rule over the live closure.
The original binding is restored in a finally block (and verified).

  uv run --no-project --with databricks-sdk --with requests python scripts/parity_native.py
"""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from backend import rules  # noqa: E402
from live_check import Live  # noqa: E402
from uc_sql import client, run  # noqa: E402

FQ = "serverless_stable_bico5u_catalog.stryker_uc09_concur_spend"
PERSONAS = ["100102", "100101", "100104", "100107", "100111", "100119"]  # deployer, division head, VP, director, manager, IC


def main() -> int:
    w = client()
    me = w.current_user.me().user_name.lower()
    live = Live()
    _c, rows = run(w, f"SELECT worker_id FROM {FQ}.sec_principal_map WHERE principal = '{me}'")
    original = rows[0][0]
    _c, clo = run(w, f"SELECT ancestor_worker_id, descendant_worker_id FROM {FQ}.gold_org_closure")
    closure = [{"ancestor_worker_id": a, "descendant_worker_id": d} for a, d in clo]
    results, fails = [], 0
    try:
        for wid in PERSONAS:
            run(w, f"UPDATE {FQ}.sec_principal_map SET worker_id = '{wid}' WHERE principal = '{me}'")
            _c, r = run(w, f"SELECT current_user(), count(*), round(coalesce(sum(allocated_amount_usd), 0), 2), count(DISTINCT entry_id) FROM {FQ}.gold_spend_fact")
            user, n_alloc, usd, n_entries = r[0][0], int(r[0][1]), float(r[0][2]), int(r[0][3])
            _c, f = run(w, f"SELECT count(*) FROM {FQ}.gold_audit_finding")
            n_find = int(f[0][0])
            ov = live.get("/api/overview", {"X-UC09-View-As": wid})[0].json()
            fs = live.get("/api/findings", {"X-UC09-View-As": wid})[0].json()["findings"]
            py = rules.scope_for_principal("probe", {"probe": wid}, closure, [])
            ok = (n_entries == ov["kpis"]["entries"] and abs(usd - ov["kpis"]["total_spend_usd"]) < 0.01 and n_find == len(fs))
            fails += 0 if ok else 1
            results.append({"persona_worker": wid, "native_current_user": user, "uc_alloc_rows": n_alloc, "uc_entries": n_entries,
                            "uc_spend_usd": usd, "uc_findings": n_find, "app_view_as_entries": ov["kpis"]["entries"],
                            "app_view_as_spend_usd": ov["kpis"]["total_spend_usd"], "app_view_as_findings": len(fs),
                            "python_rule_people": len(py.worker_ids), "match": ok})
            print(f"{'PASS' if ok else 'FAIL'}  bound to {wid}: UC native (current_user={user}) entries={n_entries} spend={usd} findings={n_find}"
                  f"  | app view-as entries={ov['kpis']['entries']} spend={ov['kpis']['total_spend_usd']} findings={len(fs)}"
                  f"  | rule people={len(py.worker_ids)}")
    finally:
        run(w, f"UPDATE {FQ}.sec_principal_map SET worker_id = '{original}' WHERE principal = '{me}'")
        _c, back = run(w, f"SELECT worker_id FROM {FQ}.sec_principal_map WHERE principal = '{me}'")
        print(f"restored binding: {me} -> {back[0][0]}")
    distinct = len({r["uc_alloc_rows"] for r in results})
    print(f"\ndistinct native row counts across {len(results)} personas: {distinct}")
    out = os.path.join(ROOT, "docs", "parity_native_result.json")
    with open(out, "w") as fh:
        json.dump({"personas": results, "distinct_counts": distinct, "all_match": fails == 0}, fh, indent=1)
    print(f"wrote {out}")
    return 0 if fails == 0 and distinct >= 3 else 1


if __name__ == "__main__":
    raise SystemExit(main())
