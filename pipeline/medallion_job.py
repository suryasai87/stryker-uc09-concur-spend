"""Serverless job task: rebuild the UC09 medallion (silver + gold + governance) from bronze, or fully reseed.

Runs the same ordered plan as scripts/seed_uc.py (app/backend/medallion.py) through spark.sql. The job identity
elevates itself with a 20-minute PIPELINE entitlement for the duration of the build and releases it at the end.
"""
import argparse
import os
import sys
import time

ap = argparse.ArgumentParser()
ap.add_argument("--root", required=True)
ap.add_argument("--catalog", required=True)
ap.add_argument("--schema", required=True)
ap.add_argument("--app-name", required=True)
ap.add_argument("--reseed", default="false")
ap.add_argument("--deployer-email", default="")
a = ap.parse_args()

sys.path.insert(0, os.path.join(a.root, "app"))
from backend import medallion, synth  # noqa: E402
from pyspark.sql import SparkSession  # noqa: E402

spark = SparkSession.builder.getOrCreate()


def sql(stmt: str):
    return [list(r) for r in spark.sql(stmt).collect()]


reseed = a.reseed.strip().lower() == "true"
bundle = None
if reseed:
    if "@" not in a.deployer_email:
        raise SystemExit("--reseed true needs --deployer-email (set at deploy time from the CLI's current user)")
    bundle = synth.generate(a.deployer_email)

app_sp = None
try:
    from databricks.sdk import WorkspaceClient

    app_sp = WorkspaceClient().apps.get(a.app_name).service_principal_client_id
except Exception as e:  # app may not exist in a fresh workspace: grants are skipped
    print(f"app SP lookup failed: {type(e).__name__}: {e}")

fq = f"{a.catalog}.{a.schema}"
t0 = time.time()
counts = medallion.build(sql, fq, bundle, app_sp, run_label=f"job run {time.strftime('%Y-%m-%d %H:%M')}", reseed_bronze=reseed,
                         grants_to=[app_sp] if app_sp else [])
print(f"build finished in {time.time() - t0:.0f}s")
bad = {k: v for k, v in counts.items() if not (1 <= v <= 100)}
for k, v in sorted(counts.items()):
    print(f"{k:40s} {v}")
if bad:
    raise RuntimeError(f"row count outside 1..100: {bad}")
