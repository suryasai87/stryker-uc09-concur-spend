"""Synthetic scenarios + the shared hierarchy rule + SLA / disposition rules + overview arithmetic."""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone

import pytest

from backend import rules, synth
from fakes import DEPLOYER, security_tables


@pytest.fixture(scope="module")
def bundle():
    return synth.generate(DEPLOYER)


def python_closure(chain):
    latest = {}
    for r in sorted(chain, key=lambda r: r["effective_from"]):
        latest[r["worker_id"]] = r["manager_worker_id"]
    out = []
    for w in latest:
        m, d = latest.get(w), 1
        while m:
            out.append({"ancestor_worker_id": m, "descendant_worker_id": w, "depth": d})
            m, d = latest.get(m), d + 1
    return out


def test_deterministic(bundle):
    again = synth.generate(DEPLOYER)
    assert again.tables == bundle.tables


def test_row_limits(bundle):
    for name, rows in bundle.tables.items():
        assert 1 <= len(rows) <= 100, name
    assert len(python_closure(bundle.tables["bronze_workday_manager_chain"])) <= 100


def test_deployer_is_a_vp_and_never_literal(bundle):
    w = {x["worker_id"]: x for x in bundle.tables["bronze_workday_worker"]}
    assert w["100102"]["work_email"] == DEPLOYER
    assert w["100102"]["management_level"].startswith("2")
    src = open(synth.__file__).read()
    assert "@databricks.com" not in src


def test_five_levels_and_countries(bundle):
    levels = Counter(x["management_level"][0] for x in bundle.tables["bronze_workday_worker"])
    assert set(levels) == {"1", "2", "3", "4", "5"}
    assert len({x["country_code"] for x in bundle.tables["bronze_workday_worker"]}) >= 6
    assert len({x["transaction_currency"] for x in bundle.tables["bronze_concur_sae_entry"]}) >= 5


def test_reorg_and_termination_use_latest_manager(bundle):
    chain = bundle.tables["bronze_workday_manager_chain"]
    grace = sorted([c for c in chain if c["worker_id"] == "100110"], key=lambda c: c["effective_from"])
    assert [g["manager_worker_id"] for g in grace] == ["100103", "100102"]
    clo = python_closure(chain)
    assert {"ancestor_worker_id": "100102", "descendant_worker_id": "100110", "depth": 1} in clo
    assert not any(c["ancestor_worker_id"] == "100103" and c["descendant_worker_id"] == "100110" for c in clo)
    # terminated worker keeps his last manager, so his pre-termination spend still rolls up
    assert any(c["ancestor_worker_id"] == "100115" and c["descendant_worker_id"] == "100130" for c in clo)


def test_allocations_sum_to_100_and_splits_exist(bundle):
    pct = defaultdict(float)
    for a in bundle.tables["bronze_concur_sae_allocation"]:
        pct[a["entry_id"]] += a["allocation_pct"]
    assert all(abs(v - 100) < 1e-9 for v in pct.values())
    assert sum(1 for v in Counter(a["entry_id"] for a in bundle.tables["bronze_concur_sae_allocation"]).values() if v == 2) >= 6


def test_attendee_shares_sum_to_entry(bundle):
    by = defaultdict(float)
    for a in bundle.tables["bronze_concur_ade_attendee"]:
        by[a["entry_id"]] += a["attendee_amount"]
    entries = {e["entry_id"]: e for e in bundle.tables["bronze_concur_sae_entry"]}
    for eid, total in by.items():
        assert abs(total - entries[eid]["transaction_amount"]) < 0.011


def test_itemizations_reconcile_except_the_trap(bundle):
    it = defaultdict(float)
    for i in bundle.tables["bronze_concur_dds_itemization"]:
        it[i["entry_id"]] += i["amount"]
    bad = [e["vendor_name"] for e in bundle.tables["bronze_concur_sae_entry"]
           if e["has_itemizations"] and abs(it[e["entry_id"]] - e["transaction_amount"]) > 0.01]
    assert bad == ["Arizona Biltmore"]


def test_scenarios_present(bundle):
    e = bundle.tables["bronze_concur_sae_entry"]
    dup = Counter((x["employee_id"], x["vendor_name"], x["transaction_date"], x["transaction_amount"]) for x in e)
    assert any(v == 2 for v in dup.values()), "duplicate dinner"
    flags = Counter(f for a in bundle.tables["bronze_appzen_audit_result"] for f in a["flags"].split("|") if f)
    for f in ("DUPLICATE_EXPENSE", "HCP_CAP_EXCEEDED", "SUSPICIOUS_MERCHANT", "MISSING_RECEIPT", "PERSONAL_ITEM", "AMOUNT_MISMATCH",
              "LATE_SUBMISSION", "WEEKEND_TRANSACTION", "GOVERNMENT_OFFICIAL", "OUT_OF_POLICY"):
        assert flags[f] >= 1, f
    unmatched = [c for c in bundle.tables["bronze_concur_dds_card_transaction"] if c["matched_entry_id"] is None]
    assert len(unmatched) == 12
    assert any(x["approval_status_code"] == "A_PEND" for x in bundle.tables["bronze_concur_sae_report"])


def test_exactly_one_hcp_meal_over_cap(bundle):
    entries = {e["entry_id"]: e for e in bundle.tables["bronze_concur_sae_entry"]}
    heads = Counter(a["entry_id"] for a in bundle.tables["bronze_concur_ade_attendee"])
    over = [eid for eid, n in heads.items() if entries[eid]["expense_type_code"] == "HCPML"
            and entries[eid]["transaction_amount"] * synth.FX[entries[eid]["transaction_currency"]] / n > 125]
    assert len(over) == 1


# ---------------------------------------------------------------------------------------- hierarchy rule
@pytest.fixture(scope="module")
def sec(bundle):
    t = security_tables(DEPLOYER)
    pm = {r["principal"]: r["worker_id"] for r in t["sec_principal_map"]}
    return pm, python_closure(bundle.tables["bronze_workday_manager_chain"]), t["sec_entitlement"]


@pytest.mark.parametrize("worker,expected", [("100101", 31), ("100102", 14), ("100107", 6), ("100111", 3), ("100119", 1), ("100104", 3)])
def test_scope_sizes(sec, worker, expected):
    pm, clo, ents = sec
    sc = rules.scope_for_worker(worker, pm, clo, [])
    assert len(sc.worker_ids) == expected and not sc.all_rows


def test_entitlement_gives_all_rows_and_expiry(sec):
    pm, clo, ents = sec
    comp = synth.persona_principal(synth.COMPLIANCE_DIRECTOR_ID, DEPLOYER)
    assert rules.scope_for_principal(comp, pm, clo, ents).all_rows
    past = datetime.now(timezone.utc) - timedelta(minutes=1)
    expired = [{"principal": DEPLOYER, "entitlement": "FINANCE_AUDIT", "expires_at": past.isoformat()}]
    assert not rules.scope_for_principal(DEPLOYER, pm, clo, expired).all_rows
    future = [{"principal": DEPLOYER, "entitlement": "PIPELINE", "expires_at": (past + timedelta(hours=1)).isoformat()}]
    assert rules.scope_for_principal(DEPLOYER, pm, clo, future).all_rows


def test_unmapped_and_terminated_see_nothing(sec):
    pm, clo, ents = sec
    assert rules.scope_for_principal("stranger@x.com", pm, clo, ents).worker_ids == frozenset()
    assert rules.scope_for_worker("100130", pm, clo, ents).worker_ids == frozenset()


def test_case_insensitive_principal(sec):
    pm, clo, ents = sec
    assert len(rules.scope_for_principal(DEPLOYER.upper(), pm, clo, ents).worker_ids) == 14


# ---------------------------------------------------------------------------------------- SLA + dispositions
def test_sla_eval_and_messages():
    today = date(2026, 12, 9)
    f = {"entry_id": "E1", "report_id": "R1", "risk_level": "HIGH", "audited_at": "2026-12-01T03:00:00", "status": "OPEN",
         "manager_worker_id": "100105", "employee_id": "100112", "amount_usd": 720, "flags_list": ["HCP_CAP_EXCEEDED"]}
    ev = rules.sla_eval(f, today)
    assert ev == {"age_days": 8, "sla_days": 3, "sla_breached": True}
    msgs = rules.sla_messages([f, {**f, "entry_id": "E2", "status": "APPROVED"}, {**f, "entry_id": "E3", "risk_level": "LOW"}], today)
    assert [m["related_entry_id"] for m in msgs] == ["E1"]
    assert msgs[0]["kind"] == "ESCALATION" and "100105" in msgs[0]["recipient"]


def test_validate_disposition():
    assert rules.validate_disposition("APPROVE", "ok", None, 10, "OPEN") is not None
    assert rules.validate_disposition("NUKE", "valid reason", None, 10, "OPEN") is not None
    assert rules.validate_disposition("RECOVER", "valid reason", None, 10, "OPEN") is not None
    assert rules.validate_disposition("RECOVER", "valid reason", 11, 10, "OPEN") is not None
    assert rules.validate_disposition("RECOVER", "valid reason", 10, 10, "OPEN") is None
    assert rules.transition_conflict("APPROVED", "FLAG") is not None
    assert rules.transition_conflict("FLAGGED", "FLAG") is not None
    assert rules.transition_conflict("FLAGGED", "RECOVER") is None


def test_overview_never_double_counts(snapshot):
    t = snapshot["tables"]
    ov = rules.overview(t["gold_spend_fact"], t["gold_attendee_spend"], [], t["silver_card_transaction"], t["silver_expense_report"],
                        date(2026, 12, 9))
    entry_total = sum(e["amount_usd"] for e in t["silver_expense_entry"])
    assert abs(ov["kpis"]["total_spend_usd"] - entry_total) < 0.01
    assert ov["kpis"]["entries"] == len(t["silver_expense_entry"])
    assert abs(sum(x["spend_usd"] for x in ov["by_cost_center"]) - entry_total) < 0.05
    assert ov["kpis"]["hcp_over_cap"] == 1
    assert ov["risk_heatmap"]["cells"] and all(c["count"] >= 1 for c in ov["risk_heatmap"]["cells"])


def test_org_tree_rollup(snapshot, sec):
    pm, clo, ents = sec
    t = snapshot["tables"]
    workers = {w["worker_id"]: w for w in t["silver_worker"]}
    sc = rules.scope_for_worker("100102", pm, clo, [])
    tree = rules.org_tree("100102", workers, sc, t["gold_spend_fact"], clo)
    expected = sum(r["allocated_amount_usd"] for r in t["gold_spend_fact"] if r["employee_id"] in sc.worker_ids)
    assert abs(tree["rollup_spend_usd"] - expected) < 0.05

    def count(n):
        return 1 + sum(count(c) for c in n["children"])

    assert count(tree) == 14
