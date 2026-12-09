"""Tiny SQL runner for local operations against the workspace SQL warehouse.

Usage:
  uv run --with databricks-sdk python scripts/uc_sql.py "SELECT 1"
  uv run --with databricks-sdk python scripts/uc_sql.py -f pipeline/sql/10_bronze_ddl.sql

Statements in a file are split on lines that end with ';'. Results of the last
statement (or each SELECT) are printed as a small table. Never prints tokens.
"""
from __future__ import annotations

import argparse
import os
import sys
import time

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState

PROFILE = os.getenv("UC09_PROFILE", "fevm-serverless-stable-bico5u")
WAREHOUSE = os.getenv("UC09_WAREHOUSE", "caa78c73ee203340")


def client(token: str | None = None, host: str | None = None) -> WorkspaceClient:
    if token:
        return WorkspaceClient(host=host, token=token, auth_type="pat")
    return WorkspaceClient(profile=PROFILE)


def split_sql(text: str) -> list[str]:
    out, cur = [], []
    for line in text.splitlines():
        if line.strip().startswith("--") and not cur:
            continue
        cur.append(line)
        if line.rstrip().endswith(";"):
            stmt = "\n".join(cur).strip().rstrip(";").strip()
            if stmt:
                out.append(stmt)
            cur = []
    tail = "\n".join(cur).strip()
    if tail:
        out.append(tail)
    return out


def run(w: WorkspaceClient, stmt: str, params: dict | None = None):
    from databricks.sdk.service.sql import StatementParameterListItem

    plist = [StatementParameterListItem(name=k, value=None if v is None else str(v)) for k, v in (params or {}).items()]
    resp = w.statement_execution.execute_statement(
        warehouse_id=WAREHOUSE, statement=stmt, wait_timeout="50s", parameters=plist or None
    )
    while resp.status and resp.status.state in (StatementState.PENDING, StatementState.RUNNING):
        time.sleep(1.5)
        resp = w.statement_execution.get_statement(resp.statement_id)
    if resp.status.state != StatementState.SUCCEEDED:
        err = resp.status.error.message if resp.status.error else resp.status.state
        raise RuntimeError(f"SQL failed: {err}\n--- statement ---\n{stmt[:800]}")
    cols = [c.name for c in (resp.manifest.schema.columns or [])] if resp.manifest and resp.manifest.schema else []
    rows = resp.result.data_array if resp.result and resp.result.data_array else []
    return cols, rows


def show(cols, rows, limit=60):
    if not cols:
        print("(ok)")
        return
    widths = [max(len(str(c)), *(len(str(r[i])) for r in rows[:limit])) if rows else len(str(c)) for i, c in enumerate(cols)]
    widths = [min(w, 48) for w in widths]
    print(" | ".join(str(c)[:48].ljust(w) for c, w in zip(cols, widths)))
    print("-+-".join("-" * w for w in widths))
    for r in rows[:limit]:
        print(" | ".join(str(v)[:48].ljust(w) for v, w in zip(r, widths)))
    print(f"({len(rows)} rows)")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("sql", nargs="?")
    ap.add_argument("-f", "--file")
    ap.add_argument("-q", "--quiet", action="store_true")
    a = ap.parse_args()
    w = client()
    text = open(a.file).read() if a.file else (a.sql or sys.stdin.read())
    stmts = split_sql(text)
    for s in stmts:
        cols, rows = run(w, s)
        if not a.quiet or s.lstrip().upper().startswith(("SELECT", "SHOW", "DESCRIBE", "WITH")):
            show(cols, rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
