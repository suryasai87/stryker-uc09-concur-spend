"""The ONE shared rule module.

`scope_for_principal` is the Python twin of the UC function `can_principal_see(p, emp)`:
    FINANCE_AUDIT or PIPELINE (unexpired)  -> all rows
    else                                   -> the worker mapped to p (sec_principal_map) + every reportee at any
                                              depth (gold_org_closure)
It is used for the admin "View as employee" mode and when the request has no user token (app_rule), and
the parity check proves it returns exactly what the UC row filter returns.

The module also holds the SLA rules for AppZen findings and the rule-computed insights.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Iterable

ALL_ROW_ENTITLEMENTS = ("FINANCE_AUDIT", "PIPELINE")
PII_ENTITLEMENTS = ("PII_UNMASK", "PIPELINE")


@dataclass(frozen=True)
class Scope:
    all_rows: bool
    worker_ids: frozenset
    root_worker_id: str | None
    basis: str

    def allows(self, employee_id: str | None) -> bool:
        return self.all_rows or (employee_id is not None and employee_id in self.worker_ids)

    def filter(self, rows: Iterable[dict], key: str = "employee_id") -> list[dict]:
        return [r for r in rows if self.allows(r.get(key))]


def _parse_ts(v) -> datetime | None:
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    s = str(v).replace("Z", "+00:00")
    try:
        d = datetime.fromisoformat(s)
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def active_entitlements(principal: str, entitlements: list[dict], now: datetime | None = None) -> set[str]:
    p = (principal or "").lower()
    now = now or datetime.now(timezone.utc)
    out = set()
    for e in entitlements:
        if (e.get("principal") or "").lower() != p:
            continue
        exp = _parse_ts(e.get("expires_at"))
        if exp is None or exp > now:
            out.add(e.get("entitlement"))
    return out


def descendants(worker_id: str, closure: list[dict]) -> set[str]:
    return {c["descendant_worker_id"] for c in closure if c["ancestor_worker_id"] == worker_id}


def scope_for_principal(principal: str, principal_map: dict[str, str], closure: list[dict],
                        entitlements: list[dict], now: datetime | None = None) -> Scope:
    p = (principal or "").lower()
    ents = active_entitlements(p, entitlements, now)
    wid = principal_map.get(p)
    if ents & set(ALL_ROW_ENTITLEMENTS):
        which = sorted(ents & set(ALL_ROW_ENTITLEMENTS))[0]
        return Scope(True, frozenset(), wid, f"All rows ({which})")
    if wid is None:
        return Scope(False, frozenset(), None, "Not mapped to a Workday worker: no rows")
    ids = {wid} | descendants(wid, closure)
    return Scope(False, frozenset(ids), wid, f"Own + all reportees ({len(ids)} people)")


def scope_for_worker(worker_id: str, principal_map: dict[str, str], closure: list[dict],
                     entitlements: list[dict], now: datetime | None = None) -> Scope:
    """View-as: resolve the persona's principal and apply the identical rule."""
    principal = next((p for p, w in principal_map.items() if w == worker_id), None)
    if principal is None:
        return Scope(False, frozenset(), worker_id, "Persona has no active principal (e.g. terminated): no rows")
    return scope_for_principal(principal, principal_map, closure, entitlements, now)


# ------------------------------------------------------------------------------------------ SLA rules
SLA_RULES = [
    {"risk_level": "HIGH", "sla_days": 3, "action": "ESCALATION to the employee's current manager + Teams compliance channel"},
    {"risk_level": "MEDIUM", "sla_days": 7, "action": "REMINDER to the AppZen reviewer queue"},
    {"risk_level": "LOW", "sla_days": 60, "action": "REMINDER to the AppZen reviewer queue"},
]
SLA_DAYS = {r["risk_level"]: r["sla_days"] for r in SLA_RULES}
OPEN_STATUSES = ("OPEN", "FLAGGED")


def age_days(audited_at, today: date | None = None) -> int:
    d = _parse_ts(audited_at)
    if d is None:
        return 0
    today = today or datetime.now(timezone.utc).date()
    return max(0, (today - d.date()).days)


def sla_eval(finding: dict, today: date | None = None) -> dict:
    a = age_days(finding.get("audited_at"), today)
    sla = SLA_DAYS.get(finding.get("risk_level") or "LOW", 60)
    status = finding.get("status") or "OPEN"
    breached = status in OPEN_STATUSES and a > sla
    return {"age_days": a, "sla_days": sla, "sla_breached": breached}


def sla_messages(findings: list[dict], today: date | None = None) -> list[dict]:
    """Outbox messages for breached, still-open findings (dedupe key per finding + rule)."""
    out = []
    for f in findings:
        ev = sla_eval(f, today)
        if not ev["sla_breached"]:
            continue
        lvl = f.get("risk_level")
        if lvl == "HIGH":
            kind, channel = "ESCALATION", "TEAMS"
            recipient = f"manager worker {f.get('manager_worker_id') or 'n/a'} (of employee {f.get('employee_id')}) + #t-and-e-compliance"
            subject = f"Escalation: HIGH-risk expense open {ev['age_days']} days (SLA {ev['sla_days']}d)"
        else:
            kind, channel = "REMINDER", "EMAIL"
            recipient = "AppZen reviewer queue (appzen_reviewer role)"
            subject = f"Reminder: {lvl}-risk expense open {ev['age_days']} days (SLA {ev['sla_days']}d)"
        body = (f"Entry {f.get('entry_id')} on report {f.get('report_id')}: {f.get('expense_type_name')} at "
                f"{f.get('vendor_name')} for USD {float(f.get('amount_usd') or 0):,.2f}. AppZen risk {f.get('risk_score')} "
                f"({lvl}); flags: {', '.join(f.get('flags_list') or []) or 'none'}. Recommended: {f.get('recommended_action')}.")
        out.append({"kind": kind, "channel": channel, "recipient": recipient, "subject": subject, "body": body,
                    "related_entry_id": f.get("entry_id"), "dedupe_key": f"sla:{kind}:{f.get('entry_id')}"})
    return out


# ------------------------------------------------------------------------------------------ dispositions
ACTIONS = {"APPROVE": "APPROVED", "FLAG": "FLAGGED", "RECOVER": "RECOVERY"}
TERMINAL = ("APPROVED", "RECOVERY")


def validate_disposition(action: str, reason: str, recovery: float | None, amount_usd: float, current_status: str) -> str | None:
    """Return an error message (400/409 decided by caller) or None when valid."""
    if action not in ACTIONS:
        return "action must be APPROVE, FLAG or RECOVER"
    if not reason or len(reason.strip()) < 5:
        return "a reason of at least 5 characters is required"
    if action == "RECOVER":
        if recovery is None or recovery <= 0:
            return "RECOVER needs a recovery amount greater than 0"
        if recovery > round(amount_usd, 2) + 0.005:
            return f"recovery amount cannot exceed the entry amount (USD {amount_usd:,.2f})"
    return None


def transition_conflict(current_status: str, action: str) -> str | None:
    if current_status in TERMINAL:
        return f"finding is already closed ({current_status})"
    if ACTIONS.get(action) == current_status:
        return f"finding is already {current_status}"
    return None


# ------------------------------------------------------------------------------------------ analytics
def flags_list(v) -> list[str]:
    if not v:
        return []
    return [x for x in str(v).replace("|", ",").split(",") if x]


def overview(fact: list[dict], attendees: list[dict], findings: list[dict], cards: list[dict], reports: list[dict],
             today: date | None = None) -> dict:
    """All overview numbers from scoped rows. fact is at allocation grain: sum(allocated_amount_usd) never double counts."""
    today = today or datetime.now(timezone.utc).date()
    total = sum(r["allocated_amount_usd"] or 0 for r in fact)
    entries = {r["entry_id"] for r in fact}
    reps = {r["report_id"] for r in fact}
    emps = {r["employee_id"] for r in fact}
    hcp_rows = [a for a in attendees if a.get("is_hcp")]
    hcp_spend = sum((a.get("attendee_amount_usd") or 0) for a in hcp_rows)
    over_cap_entries = {a["entry_id"] for a in attendees if a.get("over_cap") and a.get("is_hcp")}
    high = [r for r in fact if r.get("appzen_risk_level") == "HIGH"]
    high_usd = sum(r["allocated_amount_usd"] or 0 for r in high)
    open_f = [f for f in findings if (f.get("status") or "OPEN") in OPEN_STATUSES and f.get("risk_level") in ("HIGH", "MEDIUM")]
    recovery = sum(f.get("potential_recovery_usd") or 0 for f in open_f)
    unexp = [c for c in cards if not c.get("is_expensed")]
    ages = [max(0, (today - date.fromisoformat(str(c["transaction_date"])[:10])).days) for c in unexp]
    overdue = [r for r in reports if r.get("approval_status") == "Pending Approval" and r.get("pending_since")
               and (today - date.fromisoformat(str(r["pending_since"])[:10])).days > 10]

    by_month = defaultdict(lambda: {"spend_usd": 0.0, "entries": set(), "high_risk_usd": 0.0})
    by_type = defaultdict(lambda: {"spend_usd": 0.0, "entries": set()})
    by_country = defaultdict(lambda: {"spend_usd": 0.0, "entries": set()})
    by_cc = defaultdict(lambda: {"spend_usd": 0.0, "name": ""})
    by_emp = defaultdict(lambda: {"spend_usd": 0.0, "entries": set(), "high": set(), "row": None})
    for r in fact:
        amt = r["allocated_amount_usd"] or 0
        m = by_month[r["transaction_month"]]
        m["spend_usd"] += amt
        m["entries"].add(r["entry_id"])
        if r.get("appzen_risk_level") == "HIGH":
            m["high_risk_usd"] += amt
        t = by_type[r["expense_type_name"]]
        t["spend_usd"] += amt
        t["entries"].add(r["entry_id"])
        c = by_country[r["employee_country"]]
        c["spend_usd"] += amt
        c["entries"].add(r["entry_id"])
        cc = by_cc[r["cost_center_id"]]
        cc["spend_usd"] += amt
        cc["name"] = r.get("cost_center_name") or r["cost_center_id"]
        e = by_emp[r["employee_id"]]
        e["spend_usd"] += amt
        e["entries"].add(r["entry_id"])
        e["row"] = r
        if r.get("appzen_risk_level") == "HIGH":
            e["high"].add(r["entry_id"])

    # policy-risk heatmap: expense type x AppZen flag, counted once per ENTRY
    entry_rows = {}
    for r in fact:
        entry_rows.setdefault(r["entry_id"], r)
    cell = defaultdict(lambda: {"count": 0, "spend_usd": 0.0})
    cols_seen = set()
    for r in entry_rows.values():
        for fl in flags_list(r.get("appzen_flags")):
            k = (r["expense_type_name"], fl)
            cell[k]["count"] += 1
            cell[k]["spend_usd"] += r.get("entry_amount_usd") or 0
            cols_seen.add(fl)
    rows_seen = sorted({k[0] for k in cell}, key=lambda x: -sum(v["count"] for kk, v in cell.items() if kk[0] == x))

    top = sorted(by_emp.items(), key=lambda kv: -kv[1]["spend_usd"])[:8]
    insights = insights_for(fact, attendees, findings, cards, reports, today)
    return {
        "kpis": {
            "total_spend_usd": round(total, 2), "reports": len(reps), "entries": len(entries), "employees_with_spend": len(emps),
            "avg_per_report_usd": round(total / len(reps), 2) if reps else 0.0, "hcp_spend_usd": round(hcp_spend, 2),
            "hcp_interactions": len(hcp_rows), "hcp_over_cap": len(over_cap_entries), "high_risk_spend_usd": round(high_usd, 2),
            "high_risk_pct": round(100 * high_usd / total, 1) if total else 0.0, "open_findings": len(open_f),
            "potential_recovery_usd": round(recovery, 2), "unexpensed_card_usd": round(sum(c.get("amount_usd") or 0 for c in unexp), 2),
            "unexpensed_card_count": len(unexp), "oldest_unexpensed_days": max(ages) if ages else 0, "overdue_approvals": len(overdue),
        },
        "trend": [{"month": k, "spend_usd": round(v["spend_usd"], 2), "entries": len(v["entries"]), "high_risk_usd": round(v["high_risk_usd"], 2)}
                  for k, v in sorted(by_month.items())],
        "by_expense_type": sorted([{"expense_type": k, "spend_usd": round(v["spend_usd"], 2), "entries": len(v["entries"])}
                                   for k, v in by_type.items()], key=lambda x: -x["spend_usd"]),
        "by_country": sorted([{"country": k, "spend_usd": round(v["spend_usd"], 2), "entries": len(v["entries"])}
                              for k, v in by_country.items()], key=lambda x: -x["spend_usd"]),
        "by_cost_center": sorted([{"cost_center_id": k, "cost_center_name": v["name"], "spend_usd": round(v["spend_usd"], 2)}
                                  for k, v in by_cc.items()], key=lambda x: -x["spend_usd"]),
        "top_spenders": [{"worker_id": k, "name": v["row"].get("employee_name"), "job_title": v["row"].get("job_title"),
                          "country": v["row"].get("employee_country"), "spend_usd": round(v["spend_usd"], 2),
                          "entries": len(v["entries"]), "high_risk_entries": len(v["high"])} for k, v in top],
        "risk_heatmap": {"rows": rows_seen, "cols": sorted(cols_seen),
                         "cells": [{"row": k[0], "col": k[1], "count": v["count"], "spend_usd": round(v["spend_usd"], 2)}
                                   for k, v in sorted(cell.items())]},
        "insights": insights,
    }


def insights_for(fact, attendees, findings, cards, reports, today: date) -> list[dict]:
    out = []
    over = {}
    for a in attendees:
        if a.get("is_hcp") and a.get("over_cap"):
            over.setdefault(a["entry_id"], []).append(a)
    if over:
        n_hcp = sum(len(v) for v in over.values())
        out.append({"id": "hcp-cap", "severity": "high", "title": f"{len(over)} HCP meal(s) above the per-attendee cap",
                    "detail": f"{n_hcp} HCP attendees on meals above USD {over[next(iter(over))][0].get('per_attendee_cap_usd') or 125:.0f} per head: "
                              "reportable transfer of value, recover the excess and retrain.",
                    "metric": f"{n_hcp} HCPs", "link": "/audit"})
    dup = [f for f in findings if "DUPLICATE_EXPENSE" in (f.get("flags_list") or [])]
    if dup:
        out.append({"id": "duplicates", "severity": "high", "title": f"{len(dup)} duplicate expense(s) detected by AppZen",
                    "detail": "Same vendor, date and amount claimed on two reports.",
                    "metric": f"USD {sum(f.get('amount_usd') or 0 for f in dup):,.2f}", "link": "/audit"})
    merch = [f for f in findings if "SUSPICIOUS_MERCHANT" in (f.get("flags_list") or [])]
    if merch:
        out.append({"id": "merchant", "severity": "high", "title": "Prohibited merchant category on a corporate card",
                    "detail": "; ".join(f"{f.get('vendor_name')} (USD {f.get('amount_usd') or 0:,.2f})" for f in merch),
                    "metric": f"{len(merch)} entries", "link": "/audit"})
    unexp = [c for c in cards if not c.get("is_expensed")]
    aged = [c for c in unexp if (today - date.fromisoformat(str(c["transaction_date"])[:10])).days > 60]
    if unexp:
        out.append({"id": "unexpensed", "severity": "medium" if not aged else "high",
                    "title": f"{len(unexp)} corporate card transactions not yet expensed",
                    "detail": f"USD {sum(c.get('amount_usd') or 0 for c in unexp):,.2f} outstanding; {len(aged)} older than 60 days (policy: expense within 60 days).",
                    "metric": f"{len(aged)} > 60 days"})
    pend = [r for r in reports if r.get("approval_status") == "Pending Approval" and r.get("pending_since")
            and (today - date.fromisoformat(str(r["pending_since"])[:10])).days > 10]
    if pend:
        out.append({"id": "approvals", "severity": "medium", "title": f"{len(pend)} report(s) pending manager approval > 10 days",
                    "detail": ", ".join(r.get("report_name") or r["report_id"] for r in pend[:4]), "metric": f"{len(pend)} reports",
                    "link": "/reports"})
    late = [f for f in findings if "LATE_SUBMISSION" in (f.get("flags_list") or [])]
    if late:
        out.append({"id": "late", "severity": "low", "title": f"{len(late)} entries submitted after the 60-day window",
                    "detail": "Late submissions distort accruals and card reconciliation.", "metric": f"{len(late)} entries"})
    personal = [r for r in fact if "PERSONAL_ITEM" in flags_list(r.get("appzen_flags"))]
    if personal:
        out.append({"id": "personal", "severity": "medium", "title": "Personal items claimed inside hotel folios",
                    "detail": "DDS itemizations marked personal were still claimed on the parent hotel entry.",
                    "metric": f"{len({r['entry_id'] for r in personal})} entries", "link": "/audit"})
    return out


def org_tree(root_id: str | None, workers: dict[str, dict], scope: Scope, fact: list[dict], closure: list[dict]) -> dict | None:
    """Tree of the scope below root with own + roll-up spend (roll-up only counts rows in scope)."""
    if not workers:
        return None
    children = defaultdict(list)
    for w in workers.values():
        if w.get("manager_worker_id"):
            children[w["manager_worker_id"]].append(w["worker_id"])
    own = defaultdict(float)
    own_e = defaultdict(set)
    high = defaultdict(set)
    for r in fact:
        if not scope.allows(r["employee_id"]):
            continue
        own[r["employee_id"]] += r["allocated_amount_usd"] or 0
        own_e[r["employee_id"]].add(r["entry_id"])
        if r.get("appzen_risk_level") == "HIGH":
            high[r["employee_id"]].add(r["entry_id"])
    if root_id is None or root_id not in workers:
        roots = [w for w in workers.values() if not w.get("manager_worker_id")]
        root_id = roots[0]["worker_id"] if roots else next(iter(workers))
    reportees = defaultdict(int)
    for c in closure:
        reportees[c["ancestor_worker_id"]] += 1

    def node(wid: str, depth: int) -> dict:
        w = workers[wid]
        kids = [node(k, depth + 1) for k in sorted(children.get(wid, []), key=lambda x: (workers[x].get("management_level") or 9, x))
                if scope.allows(k) or scope.all_rows]
        rollup = own[wid] + sum(k["rollup_spend_usd"] for k in kids)
        rollup_e = len(own_e[wid]) + sum(k["rollup_entries"] for k in kids)
        return {**worker_view(w, reportees.get(wid, 0)), "own_spend_usd": round(own[wid], 2), "rollup_spend_usd": round(rollup, 2),
                "own_entries": len(own_e[wid]), "rollup_entries": rollup_e, "high_risk_entries": len(high[wid]) + sum(k["high_risk_entries"] for k in kids),
                "depth": depth, "children": kids}

    return node(root_id, 0)


def worker_view(w: dict, reportee_count: int | None = None) -> dict:
    lvl = w.get("management_level")
    return {
        "worker_id": w.get("worker_id"), "name": w.get("full_name"), "job_title": w.get("job_title"),
        "management_level": lvl, "level_label": w.get("level_label") or (f"L{lvl}" if lvl else ""),
        "country": w.get("country_code"), "org_name": w.get("org_name"), "cost_center_id": w.get("cost_center_id"),
        "manager_worker_id": w.get("manager_worker_id"), "worker_status": w.get("worker_status"),
        **({"reportee_count": reportee_count} if reportee_count is not None else {}),
    }
