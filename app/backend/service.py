"""Request context + the ONE guarded read choke point.

Read path per request (never raises):
  1. mode "obo"      : the viewer's forwarded token -> Unity Catalog applies row filter + masks natively;
  2. mode "app_rule" : no user token -> app SP (FINANCE_AUDIT rows, masked) + the shared rule in rules.py;
  3. mode "view_as"  : admin persona -> app SP + the shared rule for the persona (PII always masked);
  4. any UC failure  : the bundled MASKED snapshot (snapshot.json), filtered by the same rule, labeled "synthetic".
Writes never use this path; they fail loudly in api.py.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone

from . import rules
from .catalog_model import BY_NAME
from .config import Settings
from .uc import Credential, UCClient

log = logging.getLogger("uc09.service")

SNAPSHOT_PATH = os.path.join(os.path.dirname(__file__), "snapshot.json")
APP_TTL = 60.0
USER_TTL = 20.0


@dataclass
class Ctx:
    email: str
    user_token: str | None
    roles: list[str]
    view_as: str | None = None
    notes: list[str] = field(default_factory=list)
    roles_source: str = "lakebase"

    @property
    def is_admin(self) -> bool:
        return "admin" in self.roles

    @property
    def is_reviewer(self) -> bool:
        return "admin" in self.roles or "appzen_reviewer" in self.roles

    @property
    def mode(self) -> str:
        if self.view_as:
            return "view_as"
        return "obo" if self.user_token else "app_rule"


@dataclass
class Security:
    principal_map: dict
    closure: list
    entitlements: list
    workers: dict
    source: str


class Service:
    def __init__(self, settings: Settings, uc: UCClient, lakebase):
        self.s = settings
        self.uc = uc
        self.lb = lakebase
        self._snap: dict | None = None
        self._pool = ThreadPoolExecutor(max_workers=8)
        self._view_as_seen: dict[tuple[str, str], float] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ snapshot
    def snapshot(self) -> dict:
        if self._snap is None:
            try:
                with open(SNAPSHOT_PATH) as f:
                    self._snap = json.load(f)
            except Exception as e:  # noqa: BLE001
                log.warning("snapshot unavailable: %s", e)
                self._snap = {"tables": {}, "exported_at": None}
        return self._snap

    def snap_table(self, name: str) -> list[dict]:
        return list(self.snapshot().get("tables", {}).get(name, []))

    # ------------------------------------------------------------------ identity
    def context(self, headers) -> Ctx:
        email = (headers.get("x-forwarded-email") or self.s.local_dev_email or "").strip().lower()
        token = headers.get("x-forwarded-access-token") or None
        notes: list[str] = []
        roles_source = "lakebase"
        try:
            roles = self.lb.roles_for(email) if email else []
        except Exception as e:  # noqa: BLE001
            roles = ["admin"] if email in self.s.bootstrap_admins else []
            roles_source = "bootstrap_env"
            notes.append(f"Lakebase unavailable for roles ({type(e).__name__}); bootstrap admins only")
        roles = sorted(set(roles) | {"viewer"})
        ctx = Ctx(email=email, user_token=token, roles=roles, notes=notes, roles_source=roles_source)
        va = (headers.get("x-uc09-view-as") or "").strip()
        if va:
            if ctx.is_admin:
                sec = self.security()
                if va in sec.workers:
                    ctx.view_as = va
                    self._audit_view_as(email, va)
                else:
                    notes.append(f"View-as worker {va} not found; ignored")
            else:
                notes.append("View as is for admins only; header ignored")
        return ctx

    def _audit_view_as(self, admin: str, worker_id: str) -> None:
        key = (admin, worker_id)
        now = time.time()
        if self._view_as_seen.get(key, 0) > now:
            return
        self._view_as_seen[key] = now + 300
        try:
            self.lb.record_view_as(admin, worker_id)
        except Exception as e:  # noqa: BLE001
            log.warning("view-as audit failed: %s", e)

    # ------------------------------------------------------------------ security reference (app SP)
    def security(self) -> Security:
        app = self.uc.app_credential()
        fq = self.s.fq
        try:
            with ThreadPoolExecutor(max_workers=4) as ex:
                f_map = ex.submit(self.uc.query, app, f"SELECT principal, worker_id FROM {fq}.sec_principal_map", None, APP_TTL)
                f_clo = ex.submit(self.uc.query, app, f"SELECT ancestor_worker_id, descendant_worker_id, depth FROM {fq}.gold_org_closure", None, APP_TTL)
                f_ent = ex.submit(self.uc.query, app, f"SELECT principal, entitlement, reason, granted_by, granted_at, expires_at FROM {fq}.sec_entitlement", None, APP_TTL)
                f_wrk = ex.submit(self.uc.query, app, f"SELECT * FROM {fq}.silver_worker", None, APP_TTL)
                pmap = {r["principal"].lower(): r["worker_id"] for r in f_map.result()}
                return Security(pmap, f_clo.result(), f_ent.result(), {w["worker_id"]: w for w in f_wrk.result()}, "uc")
        except Exception as e:  # noqa: BLE001
            log.warning("security reference from UC failed: %s", e)
            pm = {r["principal"].lower(): r["worker_id"] for r in self.snap_table("sec_principal_map")}
            return Security(pm, self.snap_table("gold_org_closure"), self.snap_table("sec_entitlement"),
                            {w["worker_id"]: w for w in self.snap_table("silver_worker")}, "synthetic")

    def scope(self, ctx: Ctx, sec: Security | None = None) -> rules.Scope:
        sec = sec or self.security()
        if ctx.view_as:
            return rules.scope_for_worker(ctx.view_as, sec.principal_map, sec.closure, sec.entitlements)
        if sec.source == "synthetic":
            from .snapshot_identity import synthetic_scope

            return synthetic_scope(ctx.email, sec)
        return rules.scope_for_principal(ctx.email, sec.principal_map, sec.closure, sec.entitlements)

    def pii_state(self, ctx: Ctx, sec: Security) -> str:
        if ctx.mode != "obo" or sec.source == "synthetic":
            return "masked"
        ents = rules.active_entitlements(ctx.email, sec.entitlements)
        return "unmasked" if ents & set(rules.PII_ENTITLEMENTS) else "masked"

    # ------------------------------------------------------------------ the choke point
    def read_tables(self, ctx: Ctx, names: list[str]) -> tuple[dict[str, list[dict]], dict]:
        sec = self.security()
        scope = self.scope(ctx, sec)
        fq = self.s.fq
        use_user = ctx.mode == "obo" and sec.source == "uc"
        cred = Credential.user(ctx.user_token, ctx.email) if use_user else self.uc.app_credential()
        ttl = USER_TTL if use_user else APP_TTL

        def one(name: str):
            try:
                rows = self.uc.query(cred, f"SELECT * FROM {fq}.{name}", None, ttl)
                if not use_user and BY_NAME[name].row_filter:
                    rows = scope.filter(rows)
                return name, rows, "uc", None
            except Exception as e:  # noqa: BLE001
                log.warning("read %s failed (%s); snapshot fallback", name, e)
                rows = self.snap_table(name)
                if BY_NAME[name].row_filter:
                    rows = scope.filter(rows)
                return name, rows, "synthetic", f"{name}: {type(e).__name__}"

        out, failures, sources = {}, [], set()
        for name, rows, src, err in self._pool.map(one, names):
            out[name] = rows
            sources.add(src)
            if err:
                failures.append(err)
        degraded = "synthetic" in sources or sec.source == "synthetic"
        meta = self.meta(ctx, sec, scope, source="synthetic" if degraded else "uc")
        if failures:
            meta["note"] = "; ".join(ctx.notes + [f"Unity Catalog unavailable, masked bundled snapshot shown ({', '.join(failures[:3])})"])
        return out, meta

    def meta(self, ctx: Ctx, sec: Security, scope: rules.Scope, source: str) -> dict:
        mode = "synthetic" if source == "synthetic" else ctx.mode
        if ctx.mode == "obo" and sec.source == "uc" and source != "synthetic":
            label = f"UC row filter as {ctx.email} · " + scope.basis
        elif ctx.view_as:
            w = sec.workers.get(ctx.view_as, {})
            label = f"Viewing as {w.get('full_name') or ctx.view_as} ({w.get('job_title') or ''}) · {scope.basis}"
        else:
            label = scope.basis
        notes = list(ctx.notes)
        if ctx.mode == "app_rule" and source != "synthetic":
            notes.append("No user token on this request: app SP query + the shared org rule (same as the UC row filter)")
        return {
            "source": source, "mode": mode, "viewer_email": ctx.email,
            "scope_worker_id": None if scope.all_rows else scope.root_worker_id,
            "scope_label": label, "pii": self.pii_state(ctx, sec) if source != "synthetic" else "masked",
            "as_of": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            **({"note": "; ".join(notes)} if notes else {}),
        }

    def with_lakebase(self, meta: dict, ok: bool, what: str) -> dict:
        m = dict(meta)
        if ok:
            if m["source"] == "uc":
                m["source"] = "uc+lakebase"
        else:
            m["note"] = "; ".join(filter(None, [m.get("note"), f"Lakebase unavailable: {what} not shown"]))
        return m
