"""Seed + build the UC09 medallion locally (as the deployer) through the SQL Statement Execution API.

  uv run --with databricks-sdk python scripts/seed_uc.py            # full reseed (bronze + silver + gold + governance)
  uv run --with databricks-sdk python scripts/seed_uc.py --no-bronze  # rebuild silver/gold only

The deployer email comes from `current_user.me()` (never a literal) and the app SP client id from
`apps.get(<app>)`; both are resolved at run time.
"""
from __future__ import annotations

import argparse
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from backend import medallion, synth  # noqa: E402
from uc_sql import client, run  # noqa: E402

CATALOG = os.getenv("UC_CATALOG", "serverless_stable_bico5u_catalog")
SCHEMA = os.getenv("UC_SCHEMA", "stryker_uc09_concur_spend")
APP_NAME = os.getenv("APP_NAME", "stryker-uc09-concur-spend")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-bronze", action="store_true")
    ap.add_argument("--grants-only", action="store_true", help="only (re)apply the app SP grants")
    a = ap.parse_args()
    w = client()
    me = w.current_user.me().user_name
    try:
        sp = w.apps.get(APP_NAME).service_principal_client_id
    except Exception as e:  # app not created yet: build still works, the SP grant is skipped
        print(f"app lookup failed ({type(e).__name__}); skipping SP grants")
        sp = None
    bundle = synth.generate(me)
    fq = f"{CATALOG}.{SCHEMA}"
    if a.grants_only:
        if not sp:
            print("app not found: nothing to grant")
            return 1
        for st in medallion.grant_sql(CATALOG, fq, sp):
            run(w, st)
        print(f"granted {len(medallion.grant_sql(CATALOG, fq, sp))} privileges to the app SP")
        return 0
    t0 = time.time()

    def sql(stmt: str):
        _cols, rows = run(w, stmt)
        return rows

    counts = medallion.build(sql, fq, bundle, sp, run_label=f"local seed by deployer {time.strftime('%Y-%m-%d %H:%M')}",
                             reseed_bronze=not a.no_bronze, grants_to=[sp] if sp else [])
    print(f"\nbuild finished in {time.time() - t0:.0f}s")
    bad = {k: v for k, v in counts.items() if not (1 <= v <= 100)}
    for k, v in counts.items():
        print(f"  {k:40s} {v}")
    if bad:
        print("ROW COUNT VIOLATION:", bad)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
