"""Run SQL against the UC09 Lakebase schema as the local deployer (databricks_superuser). Never prints the token.
  uv run --with databricks-sdk --with "psycopg[binary]" python scripts/pg.py "SELECT ..."
"""
import os
import subprocess
import sys

import psycopg
from databricks.sdk import WorkspaceClient

P = os.getenv("UC09_PROFILE", "fevm-serverless-stable-bico5u")
EP = "projects/stryker-demo/branches/production/endpoints/primary"
w = WorkspaceClient(profile=P)
host = w.postgres.get_endpoint(name=EP).status.hosts.host
tok = w.postgres.generate_database_credential(endpoint=EP).token
ip = [x for x in subprocess.run(["dig", "+short", host], capture_output=True, text=True).stdout.split() if x[:1].isdigit()]
info = dict(host=host, dbname="databricks_postgres", user=w.current_user.me().user_name, password=tok, sslmode="require")
if ip:
    info["hostaddr"] = ip[-1]
with psycopg.connect(**info) as c, c.cursor() as cur:
    for stmt in [s for s in sys.argv[1].split(";\n") if s.strip()]:
        cur.execute(stmt)
        if cur.description:
            cols = [d.name for d in cur.description]
            print(" | ".join(cols))
            for r in cur.fetchall():
                print(" | ".join(str(v)[:70] for v in r))
        else:
            print(f"({cur.rowcount} rows)")
    c.commit()
