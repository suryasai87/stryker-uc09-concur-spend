"""Offline fakes: a Unity Catalog stand-in that serves the bundled masked snapshot + synthetic security tables and
emulates the UC row filter for user tokens, and an in-memory Lakebase. Used only by tests."""
from __future__ import annotations

import copy
import re
from datetime import datetime, timezone

from backend import rules
from backend.lakebase import Conflict, LakebaseUnavailable
from backend.service import Service
from backend.synth import COMPLIANCE_DIRECTOR_ID, TERMINATED, generate, persona_principal
from backend.uc import UCClient, UCError

DEPLOYER = "deployer.lead@test.example"
APP_SP = "00000000-1111-2222-3333-444444444444"


def security_tables(deployer: str = DEPLOYER) -> dict:
    b = generate(deployer)
    pmap = [{"principal": w["work_email"].lower(), "worker_id": w["worker_id"]} for w in b.tables["bronze_workday_worker"]
            if w["worker_id"] not in TERMINATED]
    comp = persona_principal(COMPLIANCE_DIRECTOR_ID, deployer)
    ents = [
        {"principal": comp, "entitlement": "PII_UNMASK", "reason": "compliance", "granted_by": "seed", "granted_at": "2026-12-01T00:00:00", "expires_at": None},
        {"principal": comp, "entitlement": "FINANCE_AUDIT", "reason": "compliance", "granted_by": "seed", "granted_at": "2026-12-01T00:00:00", "expires_at": None},
        {"principal": APP_SP, "entitlement": "FINANCE_AUDIT", "reason": "App service principal: reads all rows MASKED", "granted_by": "seed",
         "granted_at": "2026-12-01T00:00:00", "expires_at": None},
    ]
    return {"sec_principal_map": pmap, "sec_entitlement": ents}


class FakeUC(UCClient):
    """Answers the statements the app issues. User credentials get rows filtered by the org rule (as UC would)."""

    def __init__(self, settings, snapshot: dict, deployer: str = DEPLOYER):
        super().__init__(settings, workspace_client_factory=lambda: None)
        self.tables = copy.deepcopy(snapshot["tables"])
        self.tables.update(security_tables(deployer))
        self.down = False
        self.statements: list[tuple[str, str]] = []
        self.user_emails: dict[str, str] = {}

    def host(self) -> str:
        return "https://example.cloud.databricks.com"

    def app_credential(self):
        from backend.uc import Credential

        return Credential("app", "app", lambda: {"Authorization": "Bearer app"})

    def _principal(self, cred) -> str:
        return APP_SP if cred.kind == "app" else self.user_emails.get(cred.key, "unknown@test.example")

    def query(self, cred, statement, params=None, ttl=0.0, timeout_s=90.0):
        self.statements.append((cred.kind, statement))
        if self.down:
            raise UCError("warehouse unreachable (fake)")
        s = " ".join(statement.split())
        me = self._principal(cred)
        pm = {r["principal"]: r["worker_id"] for r in self.tables["sec_principal_map"]}
        closure = self.tables["gold_org_closure"]
        ents = self.tables["sec_entitlement"]
        scope = rules.scope_for_principal(me, pm, closure, ents)
        if s.startswith("MERGE INTO") and "sec_entitlement" in s:
            if cred.kind != "user":
                raise UCError("PERMISSION_DENIED: app SP has no MODIFY")
            ents[:] = [e for e in ents if not (e["principal"] == params["p"] and e["entitlement"] == params["ent"])]
            ents.append({"principal": params["p"], "entitlement": params["ent"], "reason": params["reason"], "granted_by": me,
                         "granted_at": datetime.now(timezone.utc).isoformat(), "expires_at": None})
            return []
        if s.startswith("DELETE FROM") and "sec_entitlement" in s:
            ents[:] = [e for e in ents if not (e["principal"] == params["p"] and e["entitlement"] == params["ent"])]
            return []
        if "information_schema.column_masks" in s or "information_schema.row_filters" in s or "information_schema.routines" in s:
            return []
        if s.startswith("DESCRIBE HISTORY"):
            return [{"version": 3, "timestamp": "2026-12-09T08:00:00", "userName": "deployer", "operation": "MERGE"}]
        if "mask_person_name('Jane Q Doe')" in s:
            return [{"mask_person_name": "J*** Q*** D***", "mask_email": "j***@stryker.com"}]
        if "mask_email(:e)" in s:
            e = params["e"]
            return [{"m": f"{e[0]}***@{e.split('@')[1]}", "v": False}]
        if "can_principal_see(:p0" in s:
            out = []
            fact = self.tables["gold_spend_fact"]
            for k in sorted(params):
                p = params[k]
                sc = rules.scope_for_principal(p, pm, closure, ents)
                rows = sc.filter(fact)
                out.append({"principal": p, "n": len(rows), "usd": round(sum(r["allocated_amount_usd"] for r in rows), 2)})
            return out
        if "count(*) AS n FROM" in s and "UNION ALL" in s:
            return [{"t": m, "n": len(self.tables.get(m, [])) or 1} for m in re.findall(r"SELECT '([a-z_]+)' AS t", s)]
        m = re.match(r"SELECT (.+?) FROM [\w.]+\.(\w+)$", s)
        if m:
            cols, table = m.group(1), m.group(2)
            rows = copy.deepcopy(self.tables.get(table, []))
            if cred.kind == "user" and table in FILTERED:
                rows = scope.filter(rows)
            if cols.strip() != "*":
                names = [c.strip().split(" ")[-1] for c in cols.split(",")]
                rows = [{n: r.get(n) for n in names} for r in rows]
            return rows
        raise UCError(f"fake UC does not understand: {s[:120]}")


FILTERED = {"gold_spend_fact", "gold_attendee_spend", "gold_audit_finding", "silver_expense_report", "silver_expense_entry",
            "silver_expense_allocation", "silver_expense_attendee", "silver_expense_itemization", "silver_card_transaction",
            "silver_appzen_finding"}


class FakeLakebase:
    def __init__(self, admins=(DEPLOYER,), reviewers=()):
        self.down = False
        self.roles = {(a, "admin") for a in admins} | {(r, "appzen_reviewer") for r in reviewers}
        self.role_log: list[dict] = []
        self.disp: dict[str, dict] = {}
        self.hist: list[dict] = []
        self.box: list[dict] = []
        self.ent_log: list[dict] = []
        self.view_as: list[tuple] = []
        self.parity: list[dict] = []

    def _chk(self):
        if self.down:
            raise LakebaseUnavailable("fake lakebase down")

    def roles_for(self, email):
        self._chk()
        return sorted(r for (e, r) in self.roles if e == email)

    def role_assignments(self):
        self._chk()
        return [{"email": e, "role": r, "granted_by": "t", "granted_at": datetime.now(timezone.utc)} for e, r in sorted(self.roles)]

    def role_audit(self, limit=60):
        self._chk()
        return list(reversed(self.role_log))[:limit]

    def grant_role(self, email, role, actor, reason):
        self._chk()
        new = (email, role) not in self.roles
        self.roles.add((email, role))
        if new:
            self.role_log.append({"id": len(self.role_log) + 1, "action": "GRANT", "email": email, "role": role, "actor": actor,
                                  "reason": reason, "at": datetime.now(timezone.utc)})
        return new

    def revoke_role(self, email, role, actor, reason):
        self._chk()
        admins = [e for (e, r) in self.roles if r == "admin"]
        if role == "admin" and email in admins and len(admins) <= 1:
            raise Conflict("cannot revoke the last admin")
        if (email, role) not in self.roles:
            return False
        self.roles.discard((email, role))
        self.role_log.append({"id": len(self.role_log) + 1, "action": "REVOKE", "email": email, "role": role, "actor": actor,
                              "reason": reason, "at": datetime.now(timezone.utc)})
        return True

    def dispositions(self):
        self._chk()
        return copy.deepcopy(self.disp)

    def history(self, entry_id):
        self._chk()
        return [dict(h) for h in reversed(self.hist) if h["entry_id"] == entry_id]

    def apply_disposition(self, entry_id, action, to_status, reason, recovery, actor, expected_version, conflict_check, outbox_msg):
        self._chk()
        cur = self.disp.get(entry_id, {"status": "OPEN", "version": 0})
        if cur["version"] != expected_version:
            raise Conflict(f"version conflict: finding is at version {cur['version']}, you sent {expected_version}")
        msg = conflict_check(cur["status"])
        if msg:
            raise Conflict(msg)
        self.disp[entry_id] = {"entry_id": entry_id, "status": to_status, "reason": reason, "recovery_amount_usd": recovery,
                               "reviewer": actor, "updated_at": datetime.now(timezone.utc), "version": cur["version"] + 1}
        self.hist.append({"id": len(self.hist) + 1, "entry_id": entry_id, "action": action, "from_status": cur["status"],
                          "to_status": to_status, "reason": reason, "recovery_amount_usd": recovery, "actor": actor,
                          "acted_at": datetime.now(timezone.utc)})
        oid = None
        if outbox_msg:
            oid = len(self.box) + 1
            self.box.append({**outbox_msg, "id": oid, "created_at": datetime.now(timezone.utc)})
        return {"history_id": len(self.hist), "outbox_id": oid, "version": cur["version"] + 1, "from_status": cur["status"]}

    def outbox(self, limit=100):
        self._chk()
        return list(reversed(self.box))[:limit]

    def enqueue(self, msgs):
        self._chk()
        keys = {m.get("dedupe_key") for m in self.box}
        created = []
        for m in msgs:
            if m["dedupe_key"] in keys:
                continue
            row = {**m, "id": len(self.box) + 1, "created_at": datetime.now(timezone.utc)}
            self.box.append(row)
            created.append(row)
        return created

    def record_view_as(self, admin, worker_id):
        self._chk()
        self.view_as.append((admin, worker_id))

    def record_entitlement(self, action, principal, entitlement, actor, reason, outcome):
        self._chk()
        self.ent_log.append({"id": len(self.ent_log) + 1, "action": action, "principal": principal, "entitlement": entitlement,
                             "actor": actor, "reason": reason, "outcome": outcome, "at": datetime.now(timezone.utc)})

    def entitlement_audit(self, limit=50):
        self._chk()
        return list(reversed(self.ent_log))[:limit]

    def record_parity(self, actor, mode, rows, all_match):
        self._chk()
        self.parity.append({"actor": actor, "mode": mode, "rows": rows, "all_match": all_match})
        return len(self.parity)

    def table_stats(self):
        self._chk()
        return [{"name": "finding_disposition", "comment": "c", "primary_key": ["entry_id"], "row_count": len(self.disp),
                 "columns": [{"name": "entry_id", "type": "text", "nullable": False, "comment": ""}]}]


def make_service(settings, snapshot, deployer=DEPLOYER, reviewers=()):
    uc = FakeUC(settings, snapshot, deployer)
    lb = FakeLakebase(admins=(deployer,), reviewers=reviewers)
    return Service(settings, uc, lb), uc, lb
