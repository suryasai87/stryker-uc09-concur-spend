"""API contract with fakes: reads never 500 (degrade to labeled synthetic), writes fail loudly (400/403/404/409/503)."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api import build_router
from backend.synth import COMPLIANCE_DIRECTOR_ID, persona_principal
from backend.uc import Credential
from fakes import APP_SP, DEPLOYER, make_service

READS = ["/api/health", "/api/me", "/api/overview", "/api/org/tree", "/api/reports", "/api/findings", "/api/outbox",
         "/api/governance", "/api/governance/proof", "/api/data-model", "/api/platform/resources"]
REVIEWER = persona_principal("100129", DEPLOYER)       # compliance analyst (reports to the compliance director)
COMP = persona_principal(COMPLIANCE_DIRECTOR_ID, DEPLOYER)


@pytest.fixture()
def env(settings, snapshot):
    svc, uc, lb = make_service(settings, snapshot, reviewers=(REVIEWER, COMP))
    app = FastAPI()
    app.include_router(build_router(svc))
    return TestClient(app), svc, uc, lb


def H(email=DEPLOYER, token="user-token", uc=None, view_as=None):
    h = {"x-forwarded-email": email}
    if token:
        h["x-forwarded-access-token"] = token
        if uc is not None:
            uc.user_emails[Credential.user(token, email).key] = email
    if view_as:
        h["x-uc09-view-as"] = view_as
    return h


def test_reads_200_obo(env):
    c, svc, uc, lb = env
    for p in READS:
        r = c.get(p, headers=H(uc=uc))
        assert r.status_code == 200, (p, r.text[:200])
        if p not in ("/api/health", "/api/platform/resources"):
            assert r.json()["meta"]["source"] != "synthetic", p


def test_obo_uses_user_token_and_scope(env):
    c, svc, uc, lb = env
    body = c.get("/api/overview", headers=H(uc=uc)).json()
    assert body["meta"]["mode"] == "obo" and body["meta"]["scope_worker_id"] == "100102"
    assert body["kpis"]["employees_with_spend"] == 12
    assert any(kind == "user" and "gold_spend_fact" in s for kind, s in uc.statements)


def test_app_rule_without_token_matches_obo(env):
    c, svc, uc, lb = env
    a = c.get("/api/overview", headers=H(uc=uc)).json()["kpis"]
    b = c.get("/api/overview", headers=H(token=None)).json()
    assert b["meta"]["mode"] == "app_rule"
    assert b["kpis"] == a


def test_reads_never_500_when_uc_down(env):
    c, svc, uc, lb = env
    uc.down = True
    for p in READS:
        r = c.get(p, headers=H(uc=uc))
        assert r.status_code == 200, (p, r.text[:200])
        if "meta" in r.json():
            assert r.json()["meta"]["source"] == "synthetic", p
    assert c.get("/api/overview", headers=H(uc=uc)).json()["kpis"]["total_spend_usd"] > 0


def test_reads_never_500_when_lakebase_down(env):
    c, svc, uc, lb = env
    lb.down = True
    for p in READS:
        assert c.get(p, headers=H(uc=uc)).status_code == 200, p
    assert "Lakebase unavailable" in c.get("/api/findings", headers=H(uc=uc)).json()["meta"]["note"]


def test_view_as_admin_only(env):
    c, svc, uc, lb = env
    me = c.get("/api/me", headers=H(uc=uc, view_as="100107")).json()
    assert me["view_as"]["worker_id"] == "100107" and me["meta"]["mode"] == "view_as"
    ov = c.get("/api/org/tree", headers=H(uc=uc, view_as="100107")).json()
    assert ov["total_people"] == 6
    assert lb.view_as == [(DEPLOYER, "100107")]
    r = c.get("/api/me", headers=H(REVIEWER, uc=uc, view_as="100107")).json()
    assert r["view_as"] is None and "admins only" in r["meta"]["note"]
    assert c.get("/api/personas", headers=H(REVIEWER, uc=uc)).status_code == 403
    assert len(c.get("/api/personas", headers=H(uc=uc)).json()["personas"]) == 30


def open_finding(c, uc, email=REVIEWER, employee_not="100129"):
    fs = c.get("/api/findings", headers=H(email, uc=uc)).json()["findings"]
    return next(f for f in fs if f["status"] == "OPEN" and f["employee_id"] != employee_not)


def test_disposition_flow_and_history(env):
    c, svc, uc, lb = env
    f = open_finding(c, uc, COMP)
    r = c.post(f"/api/findings/{f['entry_id']}/disposition", headers=H(COMP, uc=uc),
               json={"action": "RECOVER", "reason": "Duplicate of an earlier claim", "recovery_amount_usd": f["amount_usd"], "expected_version": 0})
    assert r.status_code == 200, r.text
    assert r.json()["finding"]["status"] == "RECOVERY" and r.json()["outbox_id"]
    h = c.get(f"/api/findings/{f['entry_id']}/history", headers=H(COMP, uc=uc)).json()["history"]
    assert h[0]["to_status"] == "RECOVERY" and h[0]["actor"] == COMP
    # stale version -> 409, terminal -> 409
    r2 = c.post(f"/api/findings/{f['entry_id']}/disposition", headers=H(COMP, uc=uc),
                json={"action": "APPROVE", "reason": "second try", "expected_version": 0})
    assert r2.status_code == 409
    r3 = c.post(f"/api/findings/{f['entry_id']}/disposition", headers=H(COMP, uc=uc),
                json={"action": "APPROVE", "reason": "second try", "expected_version": 1})
    assert r3.status_code == 409 and "closed" in r3.json()["detail"]


def test_disposition_write_errors(env):
    c, svc, uc, lb = env
    f = open_finding(c, uc, COMP)
    url = f"/api/findings/{f['entry_id']}/disposition"
    ok = {"action": "APPROVE", "reason": "looks fine", "expected_version": 0}
    assert c.post(url, headers=H("nobody@test.example", uc=uc), json=ok).status_code == 403          # not a reviewer
    assert c.post(url, headers=H(uc=uc, view_as="100107"), json=ok).status_code == 403              # view-as is read-only
    assert c.post(url, headers=H(COMP, uc=uc), json={**ok, "reason": "no"}).status_code == 400      # reason too short
    assert c.post(url, headers=H(COMP, uc=uc), json={**ok, "action": "RECOVER", "recovery_amount_usd": 10 ** 6}).status_code == 400
    assert c.post("/api/findings/ENT-NOPE/disposition", headers=H(COMP, uc=uc), json=ok).status_code == 404
    lb.down = True
    assert c.post(url, headers=H(COMP, uc=uc), json=ok).status_code == 503
    lb.down = False
    uc.down = True
    assert c.post(url, headers=H(COMP, uc=uc), json=ok).status_code == 503


def test_out_of_scope_and_self_review(env):
    c, svc, uc, lb = env
    # the IC persona (reviewer role granted) cannot act on spend outside his own scope
    ic = persona_principal("100119", DEPLOYER)
    lb.roles.add((ic, "appzen_reviewer"))
    others = c.get("/api/findings", headers=H(COMP, uc=uc)).json()["findings"]
    foreign = next(f for f in others if f["employee_id"] != "100119")
    assert c.post(f"/api/findings/{foreign['entry_id']}/disposition", headers=H(ic, uc=uc),
                  json={"action": "APPROVE", "reason": "trying it", "expected_version": 0}).status_code == 404
    own = next(f for f in others if f["employee_id"] == "100119")
    r = c.post(f"/api/findings/{own['entry_id']}/disposition", headers=H(ic, uc=uc),
               json={"action": "APPROVE", "reason": "my own claim", "expected_version": own["version"]})
    assert r.status_code == 403 and "Segregation" in r.json()["detail"]


def test_report_detail_masked_and_404(env):
    c, svc, uc, lb = env
    reps = c.get("/api/reports", headers=H(uc=uc)).json()["reports"]
    d = c.get(f"/api/reports/{reps[0]['report_id']}", headers=H(uc=uc)).json()
    assert "employee.national_id" in d["masked_fields"] and "***" in d["employee"]["national_id"]
    assert d["entries"] and all("allocations" in e for e in d["entries"])
    all_reports = c.get("/api/reports", headers=H(COMP, uc=uc)).json()["reports"]
    foreign = next(r for r in all_reports if r["report_id"] not in {x["report_id"] for x in reps})
    assert c.get(f"/api/reports/{foreign['report_id']}", headers=H(uc=uc)).status_code == 404


def test_proof_parity_all_match(env):
    c, svc, uc, lb = env
    p = c.get("/api/governance/proof", headers=H(uc=uc)).json()
    assert p["all_match"] is True and len(p["parity"]) == 7
    counts = {x["worker_id"]: x["uc_rows"] for x in p["parity"]}
    assert len(set(counts.values())) >= 4
    assert lb.parity and lb.parity[-1]["all_match"]


def test_roles_last_admin_guard(env):
    c, svc, uc, lb = env
    assert c.post("/api/admin/roles/revoke", headers=H(uc=uc), json={"email": DEPLOYER, "role": "admin", "reason": "x"}).status_code == 409
    assert c.post("/api/admin/roles", headers=H(uc=uc), json={"email": "bad", "role": "admin", "reason": "abc"}).status_code == 400
    assert c.post("/api/admin/roles", headers=H(uc=uc), json={"email": "a@b.co", "role": "god", "reason": "abc"}).status_code == 400
    assert c.post("/api/admin/roles", headers=H(uc=uc), json={"email": "a@b.co", "role": "admin", "reason": "cover"}).status_code == 200
    assert c.post("/api/admin/roles/revoke", headers=H(uc=uc), json={"email": DEPLOYER, "role": "admin", "reason": "x"}).status_code == 200
    assert c.get("/api/admin/roles", headers=H(REVIEWER, uc=uc)).status_code == 403


def test_entitlements_obo_only_and_guarded(env):
    c, svc, uc, lb = env
    body = {"principal": DEPLOYER, "entitlement": "PII_UNMASK", "reason": "demo the unmask path"}
    assert c.post("/api/admin/entitlements", headers=H(token=None), json=body).status_code == 503
    assert c.post("/api/admin/entitlements", headers=H(uc=uc), json={**body, "principal": APP_SP}).status_code == 400
    assert c.post("/api/admin/entitlements", headers=H(uc=uc), json={**body, "entitlement": "PIPELINE"}).status_code == 400
    r = c.post("/api/admin/entitlements", headers=H(uc=uc), json=body)
    assert r.status_code == 200, r.text
    assert c.get("/api/me", headers=H(uc=uc)).json()["meta"]["pii"] == "unmasked"
    assert lb.ent_log[-1]["outcome"] == "OK"
    assert c.post("/api/admin/entitlements/revoke", headers=H(uc=uc), json=body).status_code == 200
    assert c.get("/api/me", headers=H(uc=uc)).json()["meta"]["pii"] == "masked"


def test_sla_run_dedupes(env):
    c, svc, uc, lb = env
    first = c.post("/api/findings/run-sla", headers=H(COMP, uc=uc)).json()
    assert first["created"] >= 1 and first["breached"] >= first["created"]
    assert c.post("/api/findings/run-sla", headers=H(COMP, uc=uc)).json()["created"] == 0
    assert c.post("/api/findings/run-sla", headers=H("nobody@test.example", uc=uc)).status_code == 403


def test_platform_resources_links(env):
    c, svc, uc, lb = env
    g = c.get("/api/platform/resources", headers=H(uc=uc)).json()["groups"]
    items = [i for x in g for i in x["items"]]
    assert any(i["url"] and i["url"].startswith("https://example.cloud.databricks.com/explore/data/") for i in items)
    assert any(i["url"] and "/jobs/123" in i["url"] for i in items)


def test_unknown_api_is_json_404(settings, snapshot):
    import importlib
    import sys

    sys.modules.pop("app", None)
    mod = importlib.import_module("app")
    r = TestClient(mod.app).get("/api/does-not-exist")
    assert r.status_code == 404 and r.json()["detail"].startswith("unknown endpoint")
