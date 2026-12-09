"""HTTP API for UC09 (see docs/API_CONTRACT.md). Reads never 500; writes fail loudly."""
from __future__ import annotations

import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from functools import wraps
from typing import Callable

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from . import catalog_model as cm
from . import er_model, notify, resources, rules
from .config import VERSION
from .lakebase import ROLES, Conflict, LakebaseUnavailable
from .service import Ctx, Service
from .synth import COMPLIANCE_DIRECTOR_ID, DEPLOYER_WORKER_ID, DIVISION_HEAD_ID
from .uc import Credential, UCError

log = logging.getLogger("uc09.api")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
PARITY_PERSONAS = [DIVISION_HEAD_ID, DEPLOYER_WORKER_ID, "100104", COMPLIANCE_DIRECTOR_ID, "100107", "100111", "100119"]
DATA_ENTITLEMENTS = ("PII_UNMASK", "FINANCE_AUDIT")


class DispositionIn(BaseModel):
    action: str
    reason: str = ""
    recovery_amount_usd: float | None = None
    expected_version: int = Field(ge=0)


class RoleIn(BaseModel):
    email: str
    role: str
    reason: str = ""


class EntIn(BaseModel):
    principal: str
    entitlement: str
    reason: str = ""


def build_router(svc: Service) -> APIRouter:
    r = APIRouter(prefix="/api")
    fq = svc.s.fq

    def safe_read(fallback: Callable[[Exception], dict]):
        """Decorator for read endpoints: any unexpected error becomes a 200 synthetic payload (never a 500)."""
        def deco(fn):
            @wraps(fn)
            def inner(*a, **kw):
                try:
                    return fn(*a, **kw)
                except HTTPException:
                    raise
                except Exception as e:  # noqa: BLE001
                    log.exception("read endpoint %s degraded", fn.__name__)
                    body = fallback(e)
                    body.setdefault("meta", degraded_meta(e))
                    return body
            return inner
        return deco

    def degraded_meta(e: Exception) -> dict:
        return {"source": "synthetic", "mode": "synthetic", "viewer_email": "", "scope_worker_id": None,
                "scope_label": "Degraded", "pii": "masked", "as_of": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "note": f"Degraded: {type(e).__name__}"}

    def ctx_of(request: Request) -> Ctx:
        return svc.context(request.headers)

    def dispositions_safe() -> tuple[dict, bool]:
        try:
            return svc.lb.dispositions(), True
        except Exception as e:  # noqa: BLE001
            log.warning("dispositions unavailable: %s", e)
            return {}, False

    def finding_view(f: dict, disp: dict | None) -> dict:
        d = disp or {}
        out = {
            "entry_id": f["entry_id"], "report_id": f["report_id"], "employee_id": f["employee_id"],
            "employee_name": f.get("employee_name"), "manager_worker_id": f.get("manager_worker_id"),
            "expense_type": f.get("expense_type_name"), "expense_type_name": f.get("expense_type_name"),
            "vendor_name": f.get("vendor_name"), "transaction_date": f.get("transaction_date"),
            "amount_usd": f.get("amount_usd") or 0.0, "risk_score": f.get("risk_score") or 0, "risk_level": f.get("risk_level") or "LOW",
            "flags": rules.flags_list(f.get("flags")), "flags_list": rules.flags_list(f.get("flags")),
            "flag_details": f.get("flag_details") or "", "recommended_action": f.get("recommended_action") or "APPROVE",
            "potential_recovery_usd": f.get("potential_recovery_usd") or 0.0, "audited_at": f.get("audited_at"),
            "status": d.get("status") or "OPEN", "reviewer": d.get("reviewer"), "reason": d.get("reason"),
            "recovery_amount_usd": float(d["recovery_amount_usd"]) if d.get("recovery_amount_usd") is not None else None,
            "version": int(d.get("version") or 0),
        }
        out.update(rules.sla_eval(out))
        return out

    # ------------------------------------------------------------------ health / me / personas
    @r.get("/health")
    def health():
        return {"ok": True, "version": VERSION}

    @r.get("/me")
    @safe_read(lambda e: {"email": "", "app_roles": ["viewer"], "is_admin": False, "data_entitlements": [], "obo_available": False,
                          "worker": None, "view_as": None, "can_view_as": False})
    def me(request: Request):
        ctx = ctx_of(request)
        sec = svc.security()
        scope = svc.scope(ctx, sec)
        wid = sec.principal_map.get(ctx.email)
        reportees = _reportee_counts(sec.closure)
        worker = rules.worker_view(sec.workers[wid], reportees.get(wid, 0)) if wid in sec.workers else None
        va = rules.worker_view(sec.workers[ctx.view_as], reportees.get(ctx.view_as, 0)) if ctx.view_as else None
        ents = sorted(rules.active_entitlements(ctx.email, sec.entitlements) & set(DATA_ENTITLEMENTS))
        return {"meta": svc.meta(ctx, sec, scope, sec.source), "email": ctx.email, "app_roles": ctx.roles, "is_admin": ctx.is_admin,
                "data_entitlements": ents, "obo_available": bool(ctx.user_token), "worker": worker, "view_as": va,
                "can_view_as": ctx.is_admin}

    @r.get("/personas")
    @safe_read(lambda e: {"personas": []})
    def personas(request: Request):
        ctx = ctx_of(request)
        if not ctx.is_admin:
            raise HTTPException(403, "View as employee is for admins only")
        sec = svc.security()
        reportees = _reportee_counts(sec.closure)
        me_wid = sec.principal_map.get(ctx.email)
        active = set(sec.principal_map.values())
        out = []
        for w in sorted(sec.workers.values(), key=lambda w: (w.get("management_level") or 9, w["worker_id"])):
            if w["worker_id"] not in active:
                continue
            v = rules.worker_view(w, reportees.get(w["worker_id"], 0))
            v["is_deployer"] = w["worker_id"] == me_wid
            out.append(v)
        return {"meta": svc.meta(ctx, sec, svc.scope(ctx, sec), sec.source), "personas": out}

    # ------------------------------------------------------------------ overview
    @r.get("/overview")
    @safe_read(lambda e: {**rules.overview([], [], [], [], []), "meta": degraded_meta(e)})
    def overview(request: Request):
        ctx = ctx_of(request)
        t, meta = svc.read_tables(ctx, ["gold_spend_fact", "gold_attendee_spend", "gold_audit_finding", "silver_card_transaction", "silver_expense_report"])
        disp, ok = dispositions_safe()
        findings = [finding_view(f, disp.get(f["entry_id"])) for f in t["gold_audit_finding"]]
        body = rules.overview(t["gold_spend_fact"], t["gold_attendee_spend"], findings, t["silver_card_transaction"], t["silver_expense_report"])
        return {"meta": svc.with_lakebase(meta, ok, "dispositions"), **body}

    # ------------------------------------------------------------------ org tree
    @r.get("/org/tree")
    @safe_read(lambda e: {"root": None, "total_people": 0})
    def org_tree(request: Request):
        ctx = ctx_of(request)
        sec = svc.security()
        scope = svc.scope(ctx, sec)
        t, meta = svc.read_tables(ctx, ["gold_spend_fact"])
        root = DIVISION_HEAD_ID if scope.all_rows else scope.root_worker_id
        if root is None:
            return {"meta": meta, "root": None, "total_people": 0}
        tree = rules.org_tree(root, sec.workers, scope, t["gold_spend_fact"], sec.closure)
        people = 1 + sum(1 for c in sec.closure if c["ancestor_worker_id"] == root) if root else 0
        return {"meta": meta, "root": tree, "total_people": people}

    # ------------------------------------------------------------------ reports
    @r.get("/reports")
    @safe_read(lambda e: {"reports": []})
    def reports(request: Request, q: str = "", status: str = "", employee_id: str = ""):
        ctx = ctx_of(request)
        t, meta = svc.read_tables(ctx, ["silver_expense_report", "silver_appzen_finding"])
        high = {}
        for f in t["silver_appzen_finding"]:
            if f.get("risk_level") == "HIGH":
                high[f["report_id"]] = high.get(f["report_id"], 0) + 1
        out = []
        today = datetime.now(timezone.utc).date()
        for rep in t["silver_expense_report"]:
            row = _report_row(rep, high.get(rep["report_id"], 0), today)
            if status and row["approval_status"] != status:
                continue
            if employee_id and row["employee_id"] != employee_id:
                continue
            if q and q.lower() not in " ".join(str(v) for v in (row["report_name"], row["report_id"], row["employee_id"])).lower():
                continue
            out.append(row)
        out.sort(key=lambda x: x["submit_date"] or "", reverse=True)
        return {"meta": meta, "reports": out}

    @r.get("/reports/{report_id}")
    def report_detail(report_id: str, request: Request):
        try:
            ctx = ctx_of(request)
            names = ["silver_expense_report", "silver_expense_entry", "silver_expense_allocation", "silver_expense_attendee",
                     "silver_expense_itemization", "silver_appzen_finding", "silver_card_transaction", "silver_cost_center", "silver_worker"]
            t, meta = svc.read_tables(ctx, names)
        except Exception as e:  # noqa: BLE001
            log.exception("report detail degraded")
            raise HTTPException(404, f"report unavailable ({type(e).__name__})") from e
        rep = next((x for x in t["silver_expense_report"] if x["report_id"] == report_id), None)
        if rep is None:
            raise HTTPException(404, "Report not found in your org scope (the UC row filter returned no row)")
        workers = {w["worker_id"]: w for w in t["silver_worker"]}
        cc = {c["cost_center_id"]: c for c in t["silver_cost_center"]}
        cards = {c["card_transaction_id"]: c for c in t["silver_card_transaction"]}
        az = {f["entry_id"]: f for f in t["silver_appzen_finding"]}
        high = sum(1 for f in az.values() if f["report_id"] == report_id and f.get("risk_level") == "HIGH")
        today = datetime.now(timezone.utc).date()
        emp = workers.get(rep["employee_id"], {})
        approver = workers.get(rep.get("approver_employee_id") or "", {})
        entries = []
        for e in sorted((x for x in t["silver_expense_entry"] if x["report_id"] == report_id), key=lambda x: (x["transaction_date"], x["entry_id"])):
            card = cards.get(e.get("card_transaction_id") or "")
            f = az.get(e["entry_id"])
            entries.append({
                "entry_id": e["entry_id"], "expense_type": e["expense_type_name"], "transaction_date": e["transaction_date"],
                "vendor_name": e["vendor_name"], "vendor_city": e.get("vendor_city"), "vendor_country": e.get("vendor_country"),
                "transaction_amount": e["transaction_amount"], "transaction_currency": e["transaction_currency"],
                "amount_usd": e["amount_usd"], "payment_type": e["payment_type"], "receipt_status": e["receipt_status"],
                "business_purpose": e.get("business_purpose"), "card_last4": card.get("card_number") if card else None,
                "appzen": {"risk_score": f["risk_score"], "risk_level": f["risk_level"], "flags": rules.flags_list(f.get("flags")),
                           "recommended_action": f["recommended_action"]} if f else None,
                "allocations": [{"allocation_id": a["allocation_id"], "cost_center_id": a["cost_center_id"],
                                 "cost_center_name": cc.get(a["cost_center_id"], {}).get("cost_center_name"),
                                 "pct": a["allocation_pct"], "amount_usd": a["allocated_amount_usd"]}
                                for a in t["silver_expense_allocation"] if a["entry_id"] == e["entry_id"]],
                "attendees": [{"attendee_name": a["attendee_name"], "attendee_type": a["attendee_type"], "is_hcp": a["is_hcp"],
                               "institution": a.get("institution"), "npi": a.get("hcp_npi"), "amount_usd": a["attendee_amount_usd"]}
                              for a in t["silver_expense_attendee"] if a["entry_id"] == e["entry_id"]],
                "itemizations": [{"itemization_type": i["itemization_type"], "amount": i["amount"], "is_personal": i["is_personal"]}
                                 for i in t["silver_expense_itemization"] if i["entry_id"] == e["entry_id"]],
            })
        reportees = {}
        employee = {**(rules.worker_view(emp, reportees.get(emp.get("worker_id"), 0)) if emp else {}),
                    "work_email": emp.get("work_email"), "national_id": emp.get("national_id"),
                    "bank_account": emp.get("bank_account"), "home_address": emp.get("home_address")}
        masked = []
        if meta["pii"] == "masked":
            masked = ["report.employee_name", "employee.name", "employee.work_email", "employee.national_id", "employee.bank_account",
                      "employee.home_address", "entries.card_last4", "attendees.attendee_name", "attendees.npi", "report.approver_name"]
        return {"meta": meta,
                "report": {**_report_row(rep, high, today), "purpose": rep.get("report_purpose"), "policy_name": rep.get("policy_name"),
                           "approver_name": approver.get("full_name"), "sae_batch_id": rep.get("sae_batch_id")},
                "employee": employee, "entries": entries, "masked_fields": masked}

    # ------------------------------------------------------------------ findings
    @r.get("/findings")
    @safe_read(lambda e: {"findings": [], "sla_rules": rules.SLA_RULES})
    def findings(request: Request, status: str = "", risk: str = ""):
        ctx = ctx_of(request)
        t, meta = svc.read_tables(ctx, ["gold_audit_finding"])
        disp, ok = dispositions_safe()
        out = [finding_view(f, disp.get(f["entry_id"])) for f in t["gold_audit_finding"]]
        if status:
            out = [f for f in out if f["status"] == status]
        if risk:
            out = [f for f in out if f["risk_level"] == risk]
        out.sort(key=lambda f: (f["status"] not in rules.OPEN_STATUSES, -f["risk_score"], f["entry_id"]))
        for f in out:
            f.pop("flags_list", None)
            f.pop("expense_type_name", None)
        return {"meta": svc.with_lakebase(meta, ok, "dispositions"), "findings": out, "sla_rules": rules.SLA_RULES}

    @r.post("/findings/{entry_id}/disposition")
    def disposition(entry_id: str, body: DispositionIn, request: Request):
        ctx = ctx_of(request)
        if ctx.view_as:
            raise HTTPException(403, "You are viewing as another employee: exit View as to act")
        if not ctx.is_reviewer:
            if ctx.roles_source != "lakebase":
                raise HTTPException(503, "Lakebase unavailable: your reviewer role cannot be verified, try again")
            raise HTTPException(403, "Only AppZen reviewers or admins can disposition findings")
        t, meta = svc.read_tables(ctx, ["gold_audit_finding"])
        if meta["source"] == "synthetic":
            raise HTTPException(503, "Unity Catalog is unavailable: the finding's scope cannot be verified, try again")
        f = next((x for x in t["gold_audit_finding"] if x["entry_id"] == entry_id), None)
        if f is None:
            raise HTTPException(404, "Finding not found in your org scope")
        sec = svc.security()
        if sec.principal_map.get(ctx.email) == f["employee_id"]:
            raise HTTPException(403, "Segregation of duties: you cannot review your own expense")
        action = (body.action or "").upper()
        err = rules.validate_disposition(action, body.reason, body.recovery_amount_usd, f.get("amount_usd") or 0.0, "")
        if err:
            raise HTTPException(400, err)
        to_status = rules.ACTIONS[action]
        recovery = round(body.recovery_amount_usd, 2) if action == "RECOVER" else None
        msg = None
        if action == "RECOVER":
            msg = notify.deliver({"kind": "RECOVERY_NOTICE", "channel": "EMAIL",
                                  "recipient": f"employee worker {f['employee_id']} (cc manager worker {f.get('manager_worker_id') or 'n/a'})",
                                  "subject": f"Expense recovery: USD {recovery:,.2f} on report {f['report_id']}",
                                  "body": f"Entry {entry_id} ({f.get('expense_type_name')} at {f.get('vendor_name')}) will be recovered via payroll / "
                                          f"card offset. Reason: {body.reason.strip()}",
                                  "related_entry_id": entry_id, "dedupe_key": f"recovery:{entry_id}"})
            msg.setdefault("error", None)
        try:
            res = svc.lb.apply_disposition(entry_id, action, to_status, body.reason.strip(), recovery, ctx.email, body.expected_version,
                                           lambda cur: rules.transition_conflict(cur, action), msg)
        except Conflict as e:
            raise HTTPException(409, str(e)) from e
        except LakebaseUnavailable as e:
            raise HTTPException(503, f"Lakebase unavailable: {e}") from e
        disp, _ = dispositions_safe()
        view = finding_view(f, disp.get(entry_id) or {"status": to_status, "version": res["version"], "reviewer": ctx.email,
                                                     "reason": body.reason, "recovery_amount_usd": recovery})
        view.pop("flags_list", None)
        view.pop("expense_type_name", None)
        return {"finding": view, "history_id": res["history_id"], "outbox_id": res["outbox_id"]}

    @r.get("/findings/{entry_id}/history")
    @safe_read(lambda e: {"history": []})
    def history(entry_id: str, request: Request):
        ctx = ctx_of(request)
        t, meta = svc.read_tables(ctx, ["gold_audit_finding"])
        if not any(x["entry_id"] == entry_id for x in t["gold_audit_finding"]):
            raise HTTPException(404, "Finding not found in your org scope")
        try:
            h = svc.lb.history(entry_id)
            ok = True
        except Exception:  # noqa: BLE001
            h, ok = [], False
        for x in h:
            x["recovery_amount_usd"] = float(x["recovery_amount_usd"]) if x.get("recovery_amount_usd") is not None else None
            x["acted_at"] = _iso(x.get("acted_at"))
        return {"meta": svc.with_lakebase(meta, ok, "history"), "history": h}

    @r.post("/findings/run-sla")
    def run_sla(request: Request):
        ctx = ctx_of(request)
        if ctx.view_as:
            raise HTTPException(403, "You are viewing as another employee: exit View as to act")
        if not ctx.is_reviewer:
            if ctx.roles_source != "lakebase":
                raise HTTPException(503, "Lakebase unavailable: your reviewer role cannot be verified, try again")
            raise HTTPException(403, "Only AppZen reviewers or admins can run the SLA check")
        try:
            all_f = svc.uc.query(svc.uc.app_credential(), f"SELECT * FROM {fq}.gold_audit_finding", None, 0)
        except UCError as e:
            raise HTTPException(503, f"Unity Catalog unavailable: {e}") from e
        try:
            disp = svc.lb.dispositions()
            views = [finding_view(f, disp.get(f["entry_id"])) for f in all_f]
            msgs = [notify.deliver(m) for m in rules.sla_messages(views)]
            created = svc.lb.enqueue(msgs)
        except LakebaseUnavailable as e:
            raise HTTPException(503, f"Lakebase unavailable: {e}") from e
        breached = sum(1 for v in views if v["sla_breached"])
        return {"evaluated": len(views), "breached": breached, "created": len(created),
                "messages": [_outbox_view(m) for m in created]}

    # ------------------------------------------------------------------ outbox
    @r.get("/outbox")
    @safe_read(lambda e: {"messages": [], "channels": notify.channels()})
    def outbox(request: Request):
        ctx = ctx_of(request)
        t, meta = svc.read_tables(ctx, ["gold_audit_finding"])
        visible = {f["entry_id"] for f in t["gold_audit_finding"]}
        try:
            msgs = svc.lb.outbox()
            ok = True
        except Exception:  # noqa: BLE001
            msgs, ok = [], False
        if not (ctx.is_admin and not ctx.view_as):
            msgs = [m for m in msgs if not m.get("related_entry_id") or m["related_entry_id"] in visible]
        return {"meta": svc.with_lakebase(meta, ok, "outbox"), "messages": [_outbox_view(m) for m in msgs], "channels": notify.channels()}

    # ------------------------------------------------------------------ governance
    @r.get("/governance")
    @safe_read(lambda e: {"masks": [], "row_filters": [], "functions": [], "entitlements": [], "access_matrix": [],
                          "entitlement_history": [], "explanation": GOV_EXPLANATION})
    def governance(request: Request):
        ctx = ctx_of(request)
        sec = svc.security()
        scope = svc.scope(ctx, sec)
        cred = Credential.user(ctx.user_token, ctx.email) if (ctx.user_token and not ctx.view_as) else svc.uc.app_credential()
        source = sec.source

        def q(stmt, ttl=120.0):
            return svc.uc.query(cred, stmt, None, ttl)

        with ThreadPoolExecutor(max_workers=4) as ex:
            f_masks = ex.submit(q, f"SELECT table_name, column_name, mask_name FROM {svc.s.catalog}.information_schema.column_masks WHERE table_schema = '{svc.s.schema}'")
            f_rf = ex.submit(q, f"SELECT table_name, filter_name, target_columns FROM {svc.s.catalog}.information_schema.row_filters WHERE table_schema = '{svc.s.schema}'")
            f_fn = ex.submit(q, f"SELECT routine_name, routine_definition, comment FROM {svc.s.catalog}.information_schema.routines WHERE routine_schema = '{svc.s.schema}'")
            f_hist = ex.submit(q, f"DESCRIBE HISTORY {fq}.sec_entitlement LIMIT 15", 30.0)
            f_fact = ex.submit(svc.uc.query, svc.uc.app_credential(), f"SELECT employee_id, allocated_amount_usd FROM {fq}.gold_spend_fact", None, 60.0)
            f_ex = ex.submit(q, f"""SELECT {fq}.mask_person_name('Jane Q Doe') AS mask_person_name, {fq}.mask_email('jane.doe@stryker.com') AS mask_email,
                {fq}.mask_national_id('987-65-4321') AS mask_national_id, {fq}.mask_bank_account('DE89 3704 0044 0532 0130 00') AS mask_bank_account,
                {fq}.mask_card_number('378282246310005') AS mask_card_number, {fq}.mask_address('742 Evergreen Terrace') AS mask_address,
                {fq}.mask_phone('+1 555 010 4477') AS mask_phone, CAST({fq}.mask_dob(DATE'1980-06-15') AS STRING) AS mask_dob,
                {fq}.mask_hcp_id('1234567890') AS mask_hcp_id""")
            masks_live, rf_live, fns, hist, fact, examples = (_try(f_masks), _try(f_rf), _try(f_fn), _try(f_hist), _try(f_fact), _try(f_ex))
        if masks_live is None or fns is None:
            source = "synthetic"
        ex_row = (examples or [{}])[0] if examples else {}
        live_masks = {(m["table_name"], m["column_name"]): m["mask_name"] for m in (masks_live or [])}
        masks = []
        for t, c in cm.masked_columns():
            masks.append({"table": t.name, "column": c.name, "mask_function": live_masks.get((t.name, c.name), f"{fq}.{c.mask}"),
                          "masked_example": ex_row.get(c.mask, cm.MASK_FUNCTIONS[c.mask][1]), "layer": t.layer,
                          "verified_in_uc": (t.name, c.name) in live_masks})
        live_rf = {x["table_name"]: x for x in (rf_live or [])}
        row_filters = [{"table": t.name, "filter_function": live_rf.get(t.name, {}).get("filter_name") or f"{fq}.{cm.RLS_FUNCTION}",
                        "columns": ["employee_id"], "layer": t.layer, "verified_in_uc": t.name in live_rf} for t in cm.row_filtered_tables()]
        functions = [{"name": f"{fq}.{x['routine_name']}", "kind": "mask" if x["routine_name"].startswith("mask_") else
                      ("row_filter" if x["routine_name"] == cm.RLS_FUNCTION else "helper"),
                      "definition": x.get("routine_definition") or "", "comment": re.sub(r"\s*\[ddl:\w+\]$", "", x.get("comment") or "")} for x in (fns or [])]
        functions.sort(key=lambda f: ({"row_filter": 0, "helper": 1, "mask": 2}[f["kind"]], f["name"]))
        ents = [{**e, "granted_at": _iso(e.get("granted_at")), "expires_at": _iso(e.get("expires_at"))} for e in sec.entitlements]
        matrix = _access_matrix(sec, fact or [], svc.s.app_name)
        hist_rows = [{"version": h.get("version"), "timestamp": _iso(h.get("timestamp")), "user": h.get("userName"),
                      "operation": h.get("operation")} for h in (hist or [])]
        meta = svc.meta(ctx, sec, scope, source)
        return {"meta": meta, "masks": masks, "row_filters": row_filters, "functions": functions, "entitlements": ents,
                "access_matrix": matrix, "entitlement_history": hist_rows, "explanation": GOV_EXPLANATION}

    @r.get("/governance/proof")
    @safe_read(lambda e: {"as_you": None, "mask_function": None, "parity": [], "all_match": False, "run_id": None})
    def proof(request: Request):
        ctx = ctx_of(request)
        sec = svc.security()
        scope = svc.scope(ctx, sec)
        app = svc.uc.app_credential()
        fact_all = svc.uc.query(app, f"SELECT allocation_id, employee_id, employee_name, allocated_amount_usd FROM {fq}.gold_spend_fact", None, 0)
        # 1) as you
        if ctx.user_token and not ctx.view_as:
            ucred = Credential.user(ctx.user_token, ctx.email)
            mine = svc.uc.query(ucred, f"SELECT allocation_id, employee_id, employee_name, allocated_amount_usd FROM {fq}.gold_spend_fact", None, 0)
            mode = "obo"
            sql_as_you = f"SELECT * FROM {fq}.gold_spend_fact  -- executed with YOUR token: UC applies rls_org_scope + masks"
        else:
            mine = scope.filter(fact_all)
            ucred = app
            mode = "app_rule"
            sql_as_you = f"SELECT * FROM {fq}.gold_spend_fact  -- app SP + rules.scope_for_principal (no user token / view-as)"
        app_rule = rules.scope_for_principal(ctx.email, sec.principal_map, sec.closure, sec.entitlements) if not ctx.view_as else scope
        app_rows = app_rule.filter(fact_all)
        as_you = {"sql": sql_as_you, "mode": mode, "rows_visible": len(mine),
                  "spend_usd": round(sum(x["allocated_amount_usd"] or 0 for x in mine), 2),
                  "sample": [{"employee_id": x["employee_id"], "employee_name": x["employee_name"], "amount_usd": x["allocated_amount_usd"]}
                             for x in sorted(mine, key=lambda x: -(x["allocated_amount_usd"] or 0))[:5]],
                  "app_rule_rows": len(app_rows), "match": {x["allocation_id"] for x in mine} == {x["allocation_id"] for x in app_rows}}
        # 2) the mask function as you
        probe_email = ctx.email or "someone@example.com"
        mout = svc.uc.query(ucred, f"SELECT {fq}.mask_email(:e) AS m, {fq}.pii_visible() AS v", {"e": probe_email}, 0)
        mask_fn = {"sql": f"SELECT {fq}.mask_email('<your email>'), {fq}.pii_visible()", "input_hint": "your own email",
                   "output": f"{mout[0]['m']}  (pii_visible = {mout[0]['v']})"}
        # 3) parity: UC function can_principal_see(p, emp) per persona vs the Python rule
        inv = {}
        for p, w in sec.principal_map.items():
            inv.setdefault(w, p)
        personas = [w for w in PARITY_PERSONAS if w in inv]
        parts = [f"SELECT :p{i} AS principal, count(*) AS n, coalesce(sum(allocated_amount_usd), 0) AS usd FROM {fq}.gold_spend_fact "
                 f"WHERE {fq}.can_principal_see(:p{i}, employee_id)" for i, _ in enumerate(personas)]
        uc_rows = svc.uc.query(app, " UNION ALL ".join(parts), {f"p{i}": inv[w] for i, w in enumerate(personas)}, 0) if parts else []
        uc_by = {x["principal"]: x for x in uc_rows}
        parity = []
        for w in personas:
            p = inv[w]
            sc = rules.scope_for_principal(p, sec.principal_map, sec.closure, sec.entitlements)
            rows = sc.filter(fact_all)
            u = uc_by.get(p, {"n": -1, "usd": 0})
            wk = sec.workers.get(w, {})
            app_usd = round(sum(x["allocated_amount_usd"] or 0 for x in rows), 2)
            parity.append({"persona": f"{wk.get('full_name')} · {wk.get('job_title')}", "worker_id": w, "level_label": wk.get("level_label"),
                           "uc_rows": int(u["n"]), "app_rows": len(rows), "uc_spend_usd": round(float(u["usd"]), 2),
                           "app_spend_usd": app_usd, "match": int(u["n"]) == len(rows) and abs(float(u["usd"]) - app_usd) < 0.01,
                           "basis": sc.basis})
        all_match = all(x["match"] for x in parity) and as_you["match"]
        run_id = None
        try:
            run_id = svc.lb.record_parity(ctx.email, mode, parity + [{"persona": "as_you", **{k: as_you[k] for k in ("rows_visible", "app_rule_rows", "match")}}], all_match)
        except Exception as e:  # noqa: BLE001
            log.warning("parity record failed: %s", e)
        return {"meta": svc.meta(ctx, sec, scope, sec.source), "as_you": as_you, "mask_function": mask_fn, "parity": parity,
                "all_match": all_match, "run_id": run_id}

    # ------------------------------------------------------------------ data model / platform
    _dm_cache: dict = {}

    @r.get("/data-model")
    @safe_read(lambda e: {**er_model.build(svc.s.catalog, svc.s.schema, svc.s.pg_schema, {}, None)})
    def data_model(request: Request):
        ctx = ctx_of(request)
        sec = svc.security()
        hit = _dm_cache.get("v")
        if hit and hit[0] > time.time():
            payload = hit[1]
        else:
            counts, lb_tables = {}, None
            try:
                parts = [f"SELECT '{t.name}' AS t, count(*) AS n FROM {fq}.{t.name}" for t in cm.ALL_TABLES]
                counts = {x["t"]: int(x["n"]) for x in svc.uc.query(svc.uc.app_credential(), " UNION ALL ".join(parts), None, 120)}
            except Exception as e:  # noqa: BLE001
                log.warning("row counts unavailable: %s", e)
            try:
                lb_tables = svc.lb.table_stats()
            except Exception as e:  # noqa: BLE001
                log.warning("lakebase stats unavailable: %s", e)
            payload = er_model.build(svc.s.catalog, svc.s.schema, svc.s.pg_schema, counts, lb_tables)
            payload["_source"] = "uc" if counts else "synthetic"
            payload["_lakebase"] = lb_tables is not None
            if counts and lb_tables is not None:  # never cache a degraded payload
                _dm_cache["v"] = (time.time() + 120, payload)
        body = {k: v for k, v in payload.items() if not k.startswith("_")}
        meta = svc.meta(ctx, sec, svc.scope(ctx, sec), payload["_source"])
        return {"meta": svc.with_lakebase(meta, payload["_lakebase"], "Lakebase tables"), **body}

    @r.get("/platform/resources")
    def platform_resources(request: Request):
        try:
            app_url = str(request.base_url).rstrip("/") if request.headers.get("x-forwarded-host") else None
            if request.headers.get("x-forwarded-host"):
                app_url = f"https://{request.headers['x-forwarded-host']}"
            return {"groups": resources.groups(svc.s, svc.uc.host(), svc.uc.workspace_client, app_url)}
        except Exception as e:  # noqa: BLE001
            log.warning("platform resources degraded: %s", e)
            return {"groups": []}

    # ------------------------------------------------------------------ admin
    def require_admin(ctx: Ctx, write: bool = False):
        if not ctx.is_admin:
            raise HTTPException(403, "Admins only")
        if write and ctx.view_as:
            raise HTTPException(403, "You are viewing as another employee: exit View as to act")

    @r.get("/admin/roles")
    def admin_roles(request: Request):
        ctx = ctx_of(request)
        require_admin(ctx)
        sec = svc.security()
        meta = svc.meta(ctx, sec, svc.scope(ctx, sec), sec.source)
        try:
            a = [{**x, "granted_at": _iso(x["granted_at"])} for x in svc.lb.role_assignments()]
            au = [{**x, "at": _iso(x["at"])} for x in svc.lb.role_audit()]
            return {"meta": svc.with_lakebase(meta, True, ""), "assignments": a, "audit": au, "roles": list(ROLES)}
        except LakebaseUnavailable:
            return {"meta": svc.with_lakebase(meta, False, "role assignments"), "assignments": [], "audit": [], "roles": list(ROLES)}

    @r.post("/admin/roles")
    def grant_role(body: RoleIn, request: Request):
        ctx = ctx_of(request)
        require_admin(ctx, write=True)
        email = body.email.strip().lower()
        if not EMAIL_RE.match(email):
            raise HTTPException(400, "a valid email is required")
        if body.role not in ROLES:
            raise HTTPException(400, f"role must be one of {', '.join(ROLES)}")
        if len(body.reason.strip()) < 3:
            raise HTTPException(400, "a reason is required")
        try:
            created = svc.lb.grant_role(email, body.role, ctx.email, body.reason.strip())
        except LakebaseUnavailable as e:
            raise HTTPException(503, f"Lakebase unavailable: {e}") from e
        return {"ok": True, "created": created}

    @r.post("/admin/roles/revoke")
    def revoke_role(body: RoleIn, request: Request):
        ctx = ctx_of(request)
        require_admin(ctx, write=True)
        if body.role not in ROLES:
            raise HTTPException(400, f"role must be one of {', '.join(ROLES)}")
        try:
            removed = svc.lb.revoke_role(body.email.strip().lower(), body.role, ctx.email, body.reason.strip() or "revoked by admin")
        except Conflict as e:
            raise HTTPException(409, str(e)) from e
        except LakebaseUnavailable as e:
            raise HTTPException(503, f"Lakebase unavailable: {e}") from e
        if not removed:
            raise HTTPException(404, "no such role assignment")
        return {"ok": True}

    @r.get("/admin/entitlements")
    def admin_entitlements(request: Request):
        ctx = ctx_of(request)
        require_admin(ctx)
        sec = svc.security()
        meta = svc.meta(ctx, sec, svc.scope(ctx, sec), sec.source)
        try:
            audit = [{**x, "at": _iso(x["at"])} for x in svc.lb.entitlement_audit()]
            ok = True
        except LakebaseUnavailable:
            audit, ok = [], False
        ents = [{**e, "granted_at": _iso(e.get("granted_at")), "expires_at": _iso(e.get("expires_at"))} for e in sec.entitlements]
        return {"meta": svc.with_lakebase(meta, ok, "entitlement audit"), "entitlements": ents, "audit": audit,
                "obo_available": bool(ctx.user_token)}

    def _ent_guard(ctx: Ctx, body: EntIn) -> tuple[str, str]:
        require_admin(ctx, write=True)
        p = body.principal.strip().lower()
        if not (EMAIL_RE.match(p) or UUID_RE.match(p)):
            raise HTTPException(400, "principal must be a user email or a service principal application id")
        if body.entitlement not in DATA_ENTITLEMENTS:
            raise HTTPException(400, "entitlement must be PII_UNMASK or FINANCE_AUDIT (PIPELINE is build-only)")
        import os

        if p == (os.getenv("DATABRICKS_CLIENT_ID") or "").lower():
            raise HTTPException(400, "the app's own service principal entitlements are managed by the deployment, not from the app")
        if len(body.reason.strip()) < 5:
            raise HTTPException(400, "a business justification of at least 5 characters is required")
        if not ctx.user_token:
            raise HTTPException(503, "on-behalf-of-user authorization is not available on this request; UC entitlements are changed as you")
        return p, body.entitlement

    def _run_ent(ctx: Ctx, action: str, p: str, ent: str, reason: str, stmt: str, params: dict):
        try:
            svc.uc.query(Credential.user(ctx.user_token, ctx.email), stmt, params, 0)
            outcome = "OK"
        except UCError as e:
            outcome = f"DENIED: {e}"[:300]
            try:
                svc.lb.record_entitlement(action, p, ent, ctx.email, reason, outcome)
            except LakebaseUnavailable:
                pass
            code = 403 if "PERMISSION" in str(e).upper() or "DENIED" in str(e).upper() else 503
            raise HTTPException(code, f"Unity Catalog rejected the change: {e}") from e
        try:
            svc.lb.record_entitlement(action, p, ent, ctx.email, reason, outcome)
        except LakebaseUnavailable:
            log.warning("entitlement audit not recorded (Lakebase down)")
        svc.uc.invalidate()
        _dm_cache.clear()
        return {"ok": True}

    @r.post("/admin/entitlements")
    def grant_entitlement(body: EntIn, request: Request):
        ctx = ctx_of(request)
        p, ent = _ent_guard(ctx, body)
        stmt = f"""MERGE INTO {fq}.sec_entitlement t
USING (SELECT lower(:p) AS principal, :ent AS entitlement, :reason AS reason) s
ON t.principal = s.principal AND t.entitlement = s.entitlement
WHEN MATCHED THEN UPDATE SET reason = s.reason, granted_by = current_user(), granted_at = current_timestamp(), expires_at = NULL
WHEN NOT MATCHED THEN INSERT (principal, entitlement, reason, granted_by, granted_at, expires_at)
VALUES (s.principal, s.entitlement, s.reason, current_user(), current_timestamp(), NULL)"""
        return _run_ent(ctx, "GRANT", p, ent, body.reason.strip(), stmt, {"p": p, "ent": ent, "reason": body.reason.strip()})

    @r.post("/admin/entitlements/revoke")
    def revoke_entitlement(body: EntIn, request: Request):
        ctx = ctx_of(request)
        p, ent = _ent_guard(ctx, body)
        stmt = f"DELETE FROM {fq}.sec_entitlement WHERE principal = lower(:p) AND entitlement = :ent"
        return _run_ent(ctx, "REVOKE", p, ent, body.reason.strip(), stmt, {"p": p, "ent": ent})

    @r.get("/admin/jobs")
    def admin_jobs(request: Request):
        ctx = ctx_of(request)
        require_admin(ctx)
        sec = svc.security()
        meta = svc.meta(ctx, sec, svc.scope(ctx, sec), sec.source)
        jid = svc.s.medallion_job_id
        host = svc.uc.host()
        job = {"job_id": int(jid) if jid.isdigit() else None, "name": f"{svc.s.app_name}-medallion",
               "url": f"{host}/jobs/{jid}" if jid else None}
        runs = []
        if jid.isdigit():
            try:
                w = svc.uc.workspace_client()
                for run in list(w.jobs.list_runs(job_id=int(jid), limit=8))[:8]:
                    st = run.state
                    runs.append({"run_id": run.run_id, "state": st.life_cycle_state.value if st and st.life_cycle_state else "UNKNOWN",
                                 "result": st.result_state.value if st and st.result_state else None,
                                 "started_at": datetime.fromtimestamp((run.start_time or 0) / 1000, timezone.utc).isoformat(timespec="seconds"),
                                 "duration_s": round((run.run_duration or 0) / 1000) or None, "url": run.run_page_url or f"{host}/jobs/{jid}/runs/{run.run_id}"})
            except Exception as e:  # noqa: BLE001
                meta = {**meta, "note": f"job runs unavailable: {type(e).__name__}"}
        return {"meta": meta, "job": job, "runs": runs}

    @r.post("/admin/rebuild")
    def rebuild(request: Request):
        ctx = ctx_of(request)
        require_admin(ctx, write=True)
        jid = svc.s.medallion_job_id
        if not jid.isdigit():
            raise HTTPException(503, "MEDALLION_JOB_ID is not configured")
        try:
            w = svc.uc.workspace_client()
            run = w.jobs.run_now(job_id=int(jid))
        except Exception as e:  # noqa: BLE001
            raise HTTPException(503, f"could not start the medallion job: {type(e).__name__}: {e}"[:300]) from e
        svc.uc.invalidate()
        _dm_cache.clear()
        return {"run_id": run.run_id, "url": f"{svc.uc.host()}/jobs/{jid}/runs/{run.run_id}"}

    return r


GOV_EXPLANATION = [
    "Every PII column (names, emails, national / tax ids, dates of birth, home addresses, phones, bank accounts, card numbers, HCP ids, attendee names) "
    "carries a Unity Catalog COLUMN MASK on every layer (bronze, silver, gold). Masks call pii_visible(); clear values need the PII_UNMASK entitlement.",
    "Every table with employee-attributable spend carries the ROW FILTER rls_org_scope(employee_id) = can_principal_see(current_user(), employee_id): "
    "your own spend plus all reportees at any depth via gold_org_closure (built from the CURRENT Workday manager chain), or all rows with FINANCE_AUDIT.",
    "The app queries Unity Catalog with YOUR token (Databricks Apps user authorization, scope sql), so the filter and masks evaluate you, not the app.",
    "Admin 'View as employee' runs as the app service principal (all rows, masked) and applies rules.scope_for_principal, the Python twin of "
    "can_principal_see; the live parity check below proves both return the same rows for every persona. View as never unmasks PII.",
    "Entitlements live in UC table sec_entitlement (stand-in for account groups) and are changed from the Admin page on behalf of the admin, "
    "so UC itself authorises the change; the medallion build elevates its own identity with a 20-minute PIPELINE entitlement and removes it when done.",
    "Lakebase holds only workflow state (dispositions, history, roles, outbox, audits) keyed by Workday ids; no HR PII is copied out of Unity Catalog.",
]


def _try(fut):
    try:
        return fut.result()
    except Exception as e:  # noqa: BLE001
        log.info("governance sub-query failed: %s", e)
        return None


def _iso(v):
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.astimezone(timezone.utc).isoformat(timespec="seconds")
    return str(v)


def _reportee_counts(closure: list[dict]) -> dict[str, int]:
    out: dict[str, int] = {}
    for c in closure:
        out[c["ancestor_worker_id"]] = out.get(c["ancestor_worker_id"], 0) + 1
    return out


def _report_row(rep: dict, high: int, today) -> dict:
    from datetime import date

    pending = None
    if rep.get("approval_status") in ("Pending Approval", "Sent Back") and rep.get("pending_since"):
        pending = (today - date.fromisoformat(str(rep["pending_since"])[:10])).days
    return {"report_id": rep["report_id"], "report_name": rep.get("report_name"), "employee_id": rep["employee_id"],
            "employee_name": rep.get("employee_name"), "submit_date": rep.get("submit_date"), "approval_status": rep.get("approval_status"),
            "payment_status": rep.get("payment_status"), "total_usd": rep.get("total_usd") or 0.0, "entries": rep.get("entry_count") or 0,
            "currency": rep.get("currency"), "high_risk_entries": high, "days_pending": pending}


def _outbox_view(m: dict) -> dict:
    return {"id": m.get("id"), "kind": m["kind"], "channel": m["channel"], "recipient": m["recipient"], "subject": m["subject"],
            "body": m["body"], "status": m["status"], "related_entry_id": m.get("related_entry_id"), "created_at": _iso(m.get("created_at"))}


def _access_matrix(sec, fact: list[dict], app_name: str) -> list[dict]:
    inv = {}
    for p, w in sec.principal_map.items():
        inv.setdefault(w, p)
    out = []
    for w in PARITY_PERSONAS:
        if w not in inv:
            continue
        sc = rules.scope_for_principal(inv[w], sec.principal_map, sec.closure, sec.entitlements)
        rows = sc.filter(fact)
        ents = rules.active_entitlements(inv[w], sec.entitlements)
        wk = sec.workers.get(w, {})
        out.append({"persona": f"{wk.get('full_name')} · {wk.get('job_title')}", "worker_id": w, "level_label": wk.get("level_label"),
                    "rows_visible": len(rows), "spend_usd": round(sum(x["allocated_amount_usd"] or 0 for x in rows), 2),
                    "pii": "unmasked" if ents & set(rules.PII_ENTITLEMENTS) else "masked", "basis": sc.basis})
    app_p = next((e["principal"] for e in sec.entitlements if "service principal" in (e.get("reason") or "").lower()), None)
    if app_p:
        sc = rules.scope_for_principal(app_p, sec.principal_map, sec.closure, sec.entitlements)
        out.append({"persona": f"App service principal ({app_name})", "worker_id": "", "level_label": "service",
                    "rows_visible": len(sc.filter(fact)), "spend_usd": round(sum(x["allocated_amount_usd"] or 0 for x in sc.filter(fact)), 2),
                    "pii": "masked", "basis": sc.basis + " · app applies the org rule"})
    return out
