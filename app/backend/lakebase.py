"""Lakebase (Postgres) operational state for UC09: roles, dispositions + history, outbox, audits, parity runs.

Holds NO HR/employee PII: workers are referenced by Workday worker id; only app-user emails (actors) are stored.
The app service principal runs the idempotent migrations at startup, so it owns the schema.
"""
from __future__ import annotations

import json
import logging
import platform
import subprocess
import threading
import time
from contextlib import contextmanager
from typing import Any, Callable

log = logging.getLogger("uc09.lakebase")

ROLES = ("admin", "appzen_reviewer")


class LakebaseUnavailable(RuntimeError):
    pass


class Conflict(RuntimeError):
    pass


def ddl(schema: str) -> list[str]:
    s = schema
    return [
        f"CREATE SCHEMA IF NOT EXISTS {s}",
        f"""CREATE TABLE IF NOT EXISTS {s}.app_role (
  email text NOT NULL, role text NOT NULL CHECK (role IN ('admin','appzen_reviewer')),
  granted_by text NOT NULL, granted_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (email, role))""",
        f"COMMENT ON TABLE {s}.app_role IS 'App role assignments (admin, appzen_reviewer); every signed-in user is a viewer. Data entitlements live in UC sec_entitlement.'",
        f"""CREATE TABLE IF NOT EXISTS {s}.app_role_audit (
  id bigserial PRIMARY KEY, action text NOT NULL CHECK (action IN ('GRANT','REVOKE','SEED')),
  email text NOT NULL, role text NOT NULL, actor text NOT NULL, reason text, at timestamptz NOT NULL DEFAULT now())""",
        f"COMMENT ON TABLE {s}.app_role_audit IS 'Audit of every app role grant / revoke (append-only)'",
        f"""CREATE TABLE IF NOT EXISTS {s}.finding_disposition (
  entry_id text PRIMARY KEY, status text NOT NULL CHECK (status IN ('OPEN','APPROVED','FLAGGED','RECOVERY')),
  reason text, recovery_amount_usd numeric(12,2), reviewer text, updated_at timestamptz NOT NULL DEFAULT now(),
  version integer NOT NULL DEFAULT 1)""",
        f"COMMENT ON TABLE {s}.finding_disposition IS 'Current reviewer disposition per AppZen finding (entry grain); optimistic version for 409 on concurrent edits'",
        f"""CREATE TABLE IF NOT EXISTS {s}.finding_history (
  id bigserial PRIMARY KEY, entry_id text NOT NULL, action text NOT NULL, from_status text NOT NULL, to_status text NOT NULL,
  reason text NOT NULL, recovery_amount_usd numeric(12,2), actor text NOT NULL, acted_at timestamptz NOT NULL DEFAULT now())""",
        f"COMMENT ON TABLE {s}.finding_history IS 'Change history of every disposition (approve / flag / recover) with reason and actor'",
        f"CREATE INDEX IF NOT EXISTS finding_history_entry_idx ON {s}.finding_history (entry_id, acted_at DESC)",
        f"""CREATE TABLE IF NOT EXISTS {s}.outbox (
  id bigserial PRIMARY KEY, kind text NOT NULL CHECK (kind IN ('ESCALATION','REMINDER','RECOVERY_NOTICE')),
  channel text NOT NULL CHECK (channel IN ('TEAMS','EMAIL')), recipient text NOT NULL, subject text NOT NULL, body text NOT NULL,
  status text NOT NULL CHECK (status IN ('SIMULATED','SENT','FAILED')), related_entry_id text, dedupe_key text UNIQUE,
  created_at timestamptz NOT NULL DEFAULT now(), sent_at timestamptz, error text)""",
        f"COMMENT ON TABLE {s}.outbox IS 'Notification outbox (Teams Adaptive Card / email); SIMULATED when no webhook / SMTP is configured'",
        f"""CREATE TABLE IF NOT EXISTS {s}.entitlement_audit (
  id bigserial PRIMARY KEY, action text NOT NULL CHECK (action IN ('GRANT','REVOKE')), principal text NOT NULL,
  entitlement text NOT NULL, actor text NOT NULL, reason text NOT NULL, outcome text NOT NULL, at timestamptz NOT NULL DEFAULT now())""",
        f"COMMENT ON TABLE {s}.entitlement_audit IS 'Audit of UC data-entitlement changes made from the app (executed on behalf of the admin)'",
        f"""CREATE TABLE IF NOT EXISTS {s}.view_as_audit (
  admin_email text NOT NULL, persona_worker_id text NOT NULL, first_at timestamptz NOT NULL DEFAULT now(),
  last_at timestamptz NOT NULL DEFAULT now(), times integer NOT NULL DEFAULT 1, PRIMARY KEY (admin_email, persona_worker_id))""",
        f"COMMENT ON TABLE {s}.view_as_audit IS 'Which admin viewed the app as which Workday persona (count + first/last time)'",
        f"""CREATE TABLE IF NOT EXISTS {s}.parity_run (
  id bigserial PRIMARY KEY, run_at timestamptz NOT NULL DEFAULT now(), actor text NOT NULL, mode text NOT NULL,
  personas integer NOT NULL, all_match boolean NOT NULL, details jsonb NOT NULL)""",
        f"COMMENT ON TABLE {s}.parity_run IS 'Results of the live parity check: UC row filter (can_principal_see) vs the app-side rule per persona (last 40 kept)'",
    ]


class Lakebase:
    def __init__(self, settings, workspace_client_factory: Callable[[], Any]):
        self.s = settings
        self._wcf = workspace_client_factory
        self._pool = None
        self._lock = threading.Lock()
        self._token: tuple[float, str] | None = None
        self.last_error: str | None = None

    # ------------------------------------------------------------------ connection
    def _password(self) -> str:
        now = time.time()
        if self._token and self._token[0] > now:
            return self._token[1]
        w = self._wcf()
        cred = w.postgres.generate_database_credential(endpoint=self.s.lakebase_endpoint)
        self._token = (now + 45 * 60, cred.token)
        return cred.token

    def _conninfo(self) -> dict:
        import os

        w = self._wcf()
        ep = w.postgres.get_endpoint(name=self.s.lakebase_endpoint)
        host = ep.status.hosts.host
        user = os.getenv("PGUSER") or os.getenv("DATABRICKS_CLIENT_ID") or w.current_user.me().user_name
        info = {"host": host, "dbname": self.s.lakebase_database, "user": user, "sslmode": "require", "connect_timeout": 10}
        if platform.system() == "Darwin":  # local dev: long hostnames fail getaddrinfo on macOS
            try:
                ip = subprocess.run(["dig", "+short", host], capture_output=True, text=True, timeout=5).stdout.split()
                ips = [x for x in ip if x[:1].isdigit()]
                if ips:
                    info["hostaddr"] = ips[-1]
            except Exception:  # noqa: BLE001
                pass
        return info

    def pool(self):
        if self._pool is None:
            with self._lock:
                if self._pool is None:
                    import psycopg
                    from psycopg_pool import ConnectionPool

                    info = self._conninfo()
                    owner = self

                    class _TokenConnection(psycopg.Connection):
                        @classmethod
                        def connect(cls, conninfo: str = "", **kwargs):
                            kwargs["password"] = owner._password()
                            return super().connect(conninfo, **kwargs)

                    p = ConnectionPool(kwargs=info, connection_class=_TokenConnection, min_size=1, max_size=6,
                                       max_lifetime=3000, check=ConnectionPool.check_connection, open=False, timeout=15)
                    p.open(wait=True, timeout=30)
                    self._pool = p
        return self._pool

    @contextmanager
    def conn(self):
        try:
            p = self.pool()
            with p.connection() as c:
                yield c
        except (Conflict, ValueError, PermissionError):
            raise
        except Exception as e:  # noqa: BLE001
            self.last_error = f"{type(e).__name__}: {e}"[:300]
            raise LakebaseUnavailable(self.last_error) from e

    def fetch(self, sql: str, params: tuple | dict = ()) -> list[dict]:
        from psycopg.rows import dict_row

        with self.conn() as c, c.cursor(row_factory=dict_row) as cur:
            cur.execute(sql, params)
            return [dict(r) for r in cur.fetchall()]

    def healthy(self) -> bool:
        try:
            self.fetch("SELECT 1 AS ok")
            return True
        except LakebaseUnavailable:
            return False

    # ------------------------------------------------------------------ migrations + seed
    def migrate_and_seed(self, seed_findings: list[dict], bootstrap_admins: list[str], seed_reviewers: list[str]) -> None:
        s = self.s.pg_schema
        with self.conn() as c:
            with c.cursor() as cur:
                for st in ddl(s):
                    cur.execute(st)
                # bootstrap admins: added unless an admin revoked them on purpose
                for email in bootstrap_admins:
                    cur.execute(f"SELECT 1 FROM {s}.app_role_audit WHERE email=%s AND role='admin' AND action='REVOKE' LIMIT 1", (email,))
                    if cur.fetchone():
                        continue
                    cur.execute(f"INSERT INTO {s}.app_role (email, role, granted_by) VALUES (%s,'admin','BOOTSTRAP_ADMINS') ON CONFLICT DO NOTHING", (email,))
                    if cur.rowcount:
                        cur.execute(f"INSERT INTO {s}.app_role_audit (action, email, role, actor, reason) VALUES ('SEED',%s,'admin','system','Bootstrap admin from deploy-time BOOTSTRAP_ADMINS')", (email,))
                cur.execute(f"SELECT count(*) FROM {s}.app_role_audit WHERE role='appzen_reviewer'")
                if cur.fetchone()[0] == 0:
                    for email in seed_reviewers:
                        cur.execute(f"INSERT INTO {s}.app_role (email, role, granted_by) VALUES (%s,'appzen_reviewer','seed') ON CONFLICT DO NOTHING", (email,))
                        cur.execute(f"INSERT INTO {s}.app_role_audit (action, email, role, actor, reason) VALUES ('SEED',%s,'appzen_reviewer','system','Synthetic Finance Compliance reviewer persona')", (email,))
                cur.execute(f"SELECT count(*) FROM {s}.finding_history")
                if cur.fetchone()[0] == 0:
                    for f in seed_findings:
                        for step in f["steps"]:
                            cur.execute(f"""INSERT INTO {s}.finding_history (entry_id, action, from_status, to_status, reason, recovery_amount_usd, actor, acted_at)
                                            VALUES (%s,%s,%s,%s,%s,%s,%s, now() - make_interval(days => %s))""",
                                        (f["entry_id"], step["action"], step["from"], step["to"], step["reason"], step.get("recovery"), step["actor"], step["days_ago"]))
                        last = f["steps"][-1]
                        cur.execute(f"""INSERT INTO {s}.finding_disposition (entry_id, status, reason, recovery_amount_usd, reviewer, updated_at, version)
                                        VALUES (%s,%s,%s,%s,%s, now() - make_interval(days => %s), %s) ON CONFLICT (entry_id) DO NOTHING""",
                                    (f["entry_id"], last["to"], last["reason"], last.get("recovery"), last["actor"], last["days_ago"], len(f["steps"])))
            c.commit()

    # ------------------------------------------------------------------ roles
    def roles_for(self, email: str) -> list[str]:
        s = self.s.pg_schema
        return [r["role"] for r in self.fetch(f"SELECT role FROM {s}.app_role WHERE email=%s ORDER BY role", (email.lower(),))]

    def role_assignments(self) -> list[dict]:
        s = self.s.pg_schema
        return self.fetch(f"SELECT email, role, granted_by, granted_at FROM {s}.app_role ORDER BY role, email")

    def role_audit(self, limit: int = 60) -> list[dict]:
        s = self.s.pg_schema
        return self.fetch(f"SELECT id, action, email, role, actor, reason, at FROM {s}.app_role_audit ORDER BY id DESC LIMIT %s", (limit,))

    def grant_role(self, email: str, role: str, actor: str, reason: str) -> bool:
        s = self.s.pg_schema
        with self.conn() as c, c.cursor() as cur:
            cur.execute(f"INSERT INTO {s}.app_role (email, role, granted_by) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", (email, role, actor))
            created = cur.rowcount == 1
            if created:
                cur.execute(f"INSERT INTO {s}.app_role_audit (action, email, role, actor, reason) VALUES ('GRANT',%s,%s,%s,%s)", (email, role, actor, reason))
            c.commit()
            return created

    def revoke_role(self, email: str, role: str, actor: str, reason: str) -> bool:
        s = self.s.pg_schema
        with self.conn() as c, c.cursor() as cur:
            if role == "admin":
                cur.execute(f"SELECT email FROM {s}.app_role WHERE role='admin' FOR UPDATE")
                admins = [r[0] for r in cur.fetchall()]
                if email in admins and len(admins) <= 1:
                    c.rollback()
                    raise Conflict("cannot revoke the last admin")
            cur.execute(f"DELETE FROM {s}.app_role WHERE email=%s AND role=%s", (email, role))
            removed = cur.rowcount == 1
            if removed:
                cur.execute(f"INSERT INTO {s}.app_role_audit (action, email, role, actor, reason) VALUES ('REVOKE',%s,%s,%s,%s)", (email, role, actor, reason))
            c.commit()
            return removed

    # ------------------------------------------------------------------ dispositions
    def dispositions(self) -> dict[str, dict]:
        s = self.s.pg_schema
        rows = self.fetch(f"SELECT entry_id, status, reason, recovery_amount_usd, reviewer, updated_at, version FROM {s}.finding_disposition")
        return {r["entry_id"]: r for r in rows}

    def history(self, entry_id: str) -> list[dict]:
        s = self.s.pg_schema
        return self.fetch(f"""SELECT id, action, from_status, to_status, reason, recovery_amount_usd, actor, acted_at
                              FROM {s}.finding_history WHERE entry_id=%s ORDER BY acted_at DESC, id DESC""", (entry_id,))

    def apply_disposition(self, entry_id: str, action: str, to_status: str, reason: str, recovery: float | None,
                          actor: str, expected_version: int, conflict_check: Callable[[str], str | None],
                          outbox_msg: dict | None) -> dict:
        """One transaction: lock row, check version + transition, update, history, optional outbox."""
        s = self.s.pg_schema
        with self.conn() as c, c.cursor() as cur:
            cur.execute(f"SELECT status, version FROM {s}.finding_disposition WHERE entry_id=%s FOR UPDATE", (entry_id,))
            row = cur.fetchone()
            cur_status, cur_version = (row[0], row[1]) if row else ("OPEN", 0)
            if cur_version != expected_version:
                c.rollback()
                raise Conflict(f"version conflict: finding is at version {cur_version}, you sent {expected_version}")
            msg = conflict_check(cur_status)
            if msg:
                c.rollback()
                raise Conflict(msg)
            if row:
                cur.execute(f"""UPDATE {s}.finding_disposition SET status=%s, reason=%s, recovery_amount_usd=%s, reviewer=%s,
                                updated_at=now(), version=version+1 WHERE entry_id=%s""", (to_status, reason, recovery, actor, entry_id))
            else:
                cur.execute(f"""INSERT INTO {s}.finding_disposition (entry_id, status, reason, recovery_amount_usd, reviewer, version)
                                VALUES (%s,%s,%s,%s,%s,1)""", (entry_id, to_status, reason, recovery, actor))
            cur.execute(f"""INSERT INTO {s}.finding_history (entry_id, action, from_status, to_status, reason, recovery_amount_usd, actor)
                            VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id""", (entry_id, action, cur_status, to_status, reason, recovery, actor))
            hid = cur.fetchone()[0]
            oid = None
            if outbox_msg:
                cur.execute(f"""INSERT INTO {s}.outbox (kind, channel, recipient, subject, body, status, related_entry_id, dedupe_key)
                                VALUES (%(kind)s,%(channel)s,%(recipient)s,%(subject)s,%(body)s,%(status)s,%(related_entry_id)s,%(dedupe_key)s)
                                ON CONFLICT (dedupe_key) DO NOTHING RETURNING id""", outbox_msg)
                r = cur.fetchone()
                oid = r[0] if r else None
            c.commit()
            return {"history_id": hid, "outbox_id": oid, "version": cur_version + 1, "from_status": cur_status}

    # ------------------------------------------------------------------ outbox
    def outbox(self, limit: int = 100) -> list[dict]:
        s = self.s.pg_schema
        return self.fetch(f"""SELECT id, kind, channel, recipient, subject, body, status, related_entry_id, created_at, sent_at, error
                              FROM {s}.outbox ORDER BY id DESC LIMIT %s""", (limit,))

    def enqueue(self, msgs: list[dict]) -> list[dict]:
        s = self.s.pg_schema
        created = []
        with self.conn() as c, c.cursor() as cur:
            for m in msgs:
                cur.execute(f"""INSERT INTO {s}.outbox (kind, channel, recipient, subject, body, status, related_entry_id, dedupe_key, error)
                                VALUES (%(kind)s,%(channel)s,%(recipient)s,%(subject)s,%(body)s,%(status)s,%(related_entry_id)s,%(dedupe_key)s,%(error)s)
                                ON CONFLICT (dedupe_key) DO NOTHING RETURNING id, created_at""", {"error": None, **m})
                r = cur.fetchone()
                if r:
                    created.append({**m, "id": r[0], "created_at": r[1]})
            c.commit()
        return created

    # ------------------------------------------------------------------ audits
    def record_view_as(self, admin: str, worker_id: str) -> None:
        s = self.s.pg_schema
        with self.conn() as c, c.cursor() as cur:
            cur.execute(f"""INSERT INTO {s}.view_as_audit (admin_email, persona_worker_id) VALUES (%s,%s)
                            ON CONFLICT (admin_email, persona_worker_id) DO UPDATE SET last_at=now(), times={s}.view_as_audit.times+1""",
                        (admin, worker_id))
            c.commit()

    def record_entitlement(self, action: str, principal: str, entitlement: str, actor: str, reason: str, outcome: str) -> None:
        s = self.s.pg_schema
        with self.conn() as c, c.cursor() as cur:
            cur.execute(f"""INSERT INTO {s}.entitlement_audit (action, principal, entitlement, actor, reason, outcome)
                            VALUES (%s,%s,%s,%s,%s,%s)""", (action, principal, entitlement, actor, reason, outcome))
            c.commit()

    def entitlement_audit(self, limit: int = 50) -> list[dict]:
        s = self.s.pg_schema
        return self.fetch(f"SELECT id, action, principal, entitlement, actor, reason, outcome, at FROM {s}.entitlement_audit ORDER BY id DESC LIMIT %s", (limit,))

    def record_parity(self, actor: str, mode: str, rows: list[dict], all_match: bool) -> int:
        s = self.s.pg_schema
        with self.conn() as c, c.cursor() as cur:
            cur.execute(f"INSERT INTO {s}.parity_run (actor, mode, personas, all_match, details) VALUES (%s,%s,%s,%s,%s) RETURNING id",
                        (actor, mode, len(rows), all_match, json.dumps(rows, default=str)))
            rid = cur.fetchone()[0]
            cur.execute(f"DELETE FROM {s}.parity_run WHERE id NOT IN (SELECT id FROM {s}.parity_run ORDER BY id DESC LIMIT 40)")
            c.commit()
            return rid

    def table_stats(self) -> list[dict]:
        """Columns, comments, PKs and row counts of this app's Postgres tables (for the ER explorer)."""
        s = self.s.pg_schema
        cols = self.fetch("""SELECT c.table_name, c.column_name, c.data_type, c.is_nullable, c.ordinal_position
                             FROM information_schema.columns c WHERE c.table_schema=%s ORDER BY c.table_name, c.ordinal_position""", (s,))
        comments = {r["relname"]: r["comment"] for r in self.fetch(
            """SELECT cl.relname, obj_description(cl.oid) AS comment FROM pg_class cl JOIN pg_namespace n ON n.oid=cl.relnamespace
               WHERE n.nspname=%s AND cl.relkind='r'""", (s,))}
        pks = {}
        for r in self.fetch("""SELECT tc.table_name, kcu.column_name FROM information_schema.table_constraints tc
                               JOIN information_schema.key_column_usage kcu ON kcu.constraint_name=tc.constraint_name AND kcu.table_schema=tc.table_schema
                               WHERE tc.table_schema=%s AND tc.constraint_type='PRIMARY KEY' ORDER BY kcu.ordinal_position""", (s,)):
            pks.setdefault(r["table_name"], []).append(r["column_name"])
        out = {}
        for c in cols:
            t = out.setdefault(c["table_name"], {"name": c["table_name"], "columns": [], "comment": comments.get(c["table_name"]) or "",
                                                 "primary_key": pks.get(c["table_name"], [])})
            t["columns"].append({"name": c["column_name"], "type": c["data_type"], "nullable": c["is_nullable"] == "YES", "comment": ""})
        for name, t in out.items():
            t["row_count"] = int(self.fetch(f"SELECT count(*) AS n FROM {s}.{name}")[0]["n"])
        return list(out.values())
