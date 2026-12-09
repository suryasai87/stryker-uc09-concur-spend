"""Live checks against the DEPLOYED app with the OAuth bearer (app proxies reject PATs).

  uv run --no-project --with requests python scripts/live_check.py            # read endpoints + view-as + proof
  uv run --no-project --with requests python scripts/live_check.py --workflow # also: disposition -> history -> outbox,
                                                                               # role grant/revoke, UC entitlement grant/revoke
Exit code 0 only when every check passes. Never prints the token.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time

import requests

APP = "stryker-uc09-concur-spend"
OAUTH = "fevm-serverless-stable-bico5u-oauth"
PAT = "fevm-serverless-stable-bico5u"


def token() -> str:
    out = subprocess.run(["databricks", "auth", "token", "--profile", OAUTH, "-o", "json"], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)["access_token"]


def app_url() -> str:
    out = subprocess.run(["databricks", "apps", "get", APP, "--profile", PAT, "-o", "json"], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)["url"].rstrip("/")


class Live:
    def __init__(self):
        self.base = app_url()
        self.s = requests.Session()
        self.s.headers["Authorization"] = f"Bearer {token()}"
        self.fail = 0

    def get(self, path, headers=None):
        t0 = time.time()
        r = self.s.get(self.base + path, headers=headers or {}, timeout=120)
        return r, time.time() - t0

    def post(self, path, body, headers=None):
        return self.s.post(self.base + path, json=body, headers=headers or {}, timeout=120)

    def check(self, ok: bool, label: str, detail: str = ""):
        print(f"{'PASS' if ok else 'FAIL'}  {label}  {detail}")
        if not ok:
            self.fail += 1


READS = ["/api/health", "/api/me", "/api/personas", "/api/overview", "/api/org/tree", "/api/reports", "/api/findings", "/api/outbox",
         "/api/governance", "/api/governance/proof", "/api/data-model", "/api/platform/resources", "/api/admin/roles",
         "/api/admin/entitlements", "/api/admin/jobs"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workflow", action="store_true")
    a = ap.parse_args()
    L = Live()
    r, dt = L.get("/")
    L.check(r.status_code == 200 and "<div id=\"root\"" in r.text, "GET / -> 200 HTML", f"{dt:.1f}s")
    for p in READS:
        r, dt = L.get(p)
        body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        src = (body.get("meta") or {}).get("source", "-")
        mode = (body.get("meta") or {}).get("mode", "-")
        L.check(r.status_code == 200 and src != "synthetic", f"GET {p}", f"{r.status_code} source={src} mode={mode} {dt:.1f}s")
    reps = L.get("/api/reports")[0].json()["reports"]
    r, dt = L.get(f"/api/reports/{reps[0]['report_id']}")
    d = r.json()
    L.check(r.status_code == 200 and "***" in (d["employee"].get("national_id") or ""), "GET /api/reports/{id} (masked national id)",
            f"{d['employee'].get('national_id')} {dt:.1f}s")
    me = L.get("/api/me")[0].json()
    L.check(me["meta"]["mode"] == "obo" and me["obo_available"], "on-behalf-of-user token forwarded", me["meta"]["scope_label"])
    # View as: 3+ personas with different row counts, read-only
    counts = {}
    for wid in ("100101", "100102", "100107", "100111", "100119"):
        o = L.get("/api/overview", {"X-UC09-View-As": wid})[0].json()
        counts[wid] = o["kpis"]["entries"]
        L.check(o["meta"]["mode"] == "view_as", f"view-as {wid}", f"entries={o['kpis']['entries']} spend={o['kpis']['total_spend_usd']}")
    L.check(len(set(counts.values())) >= 4, "view-as personas see different scopes", str(counts))
    pr = L.get("/api/governance/proof")[0].json()
    if not pr.get("as_you"):
        L.check(False, "parity proof available", pr.get("meta", {}).get("note", ""))
        print(f"\n{L.fail} FAILED")
        return 1
    L.check(pr["all_match"], "parity UC can_principal_see == app rule (all personas + as-you)",
            " | ".join(f"{x['worker_id']}:{x['uc_rows']}/{x['app_rows']}" for x in pr["parity"]) + f" | as_you={pr['as_you']['rows_visible']}/{pr['as_you']['app_rule_rows']}")
    L.check("***" in pr["mask_function"]["output"], "mask_email() as you returns masked", pr["mask_function"]["output"])

    if a.workflow:
        workflow(L)
    print(f"\n{'ALL PASS' if L.fail == 0 else str(L.fail) + ' FAILED'}")
    return 0 if L.fail == 0 else 1


def workflow(L: Live):
    # 1) disposition: pick an OPEN finding in scope that is not the deployer's own
    me = L.get("/api/me")[0].json()
    mine = (me.get("worker") or {}).get("worker_id")
    fs = L.get("/api/findings")[0].json()["findings"]
    f = next(x for x in fs if x["status"] == "OPEN" and x["employee_id"] != mine and x["risk_level"] in ("MEDIUM", "HIGH"))
    vh = L.post(f"/api/findings/{f['entry_id']}/disposition", {"action": "APPROVE", "reason": "view-as attempt", "expected_version": f["version"]},
                {"X-UC09-View-As": "100107"})
    L.check(vh.status_code == 403, "disposition while viewing as -> 403", vh.json().get("detail", ""))
    bad = L.post(f"/api/findings/{f['entry_id']}/disposition", {"action": "RECOVER", "reason": "x", "expected_version": f["version"]})
    L.check(bad.status_code == 400, "disposition with short reason -> 400", bad.json().get("detail", ""))
    stale = L.post(f"/api/findings/{f['entry_id']}/disposition", {"action": "FLAG", "reason": "stale version test", "expected_version": f["version"] + 5})
    L.check(stale.status_code == 409, "disposition with stale version -> 409", stale.json().get("detail", ""))
    amt = round(min(f["amount_usd"], max(f["potential_recovery_usd"], 1.0)), 2)
    r = L.post(f"/api/findings/{f['entry_id']}/disposition",
               {"action": "RECOVER", "reason": "Live e2e: recover per AppZen recommendation", "recovery_amount_usd": amt, "expected_version": f["version"]})
    ok = r.status_code == 200
    L.check(ok, "disposition RECOVER -> 200", f"{f['entry_id']} {r.text[:160]}")
    if ok:
        h = L.get(f"/api/findings/{f['entry_id']}/history")[0].json()["history"]
        L.check(h and h[0]["to_status"] == "RECOVERY", "history row written", json.dumps(h[0], default=str)[:160])
        ob = L.get("/api/outbox")[0].json()["messages"]
        L.check(any(m["related_entry_id"] == f["entry_id"] and m["kind"] == "RECOVERY_NOTICE" for m in ob), "outbox RECOVERY_NOTICE queued (SIMULATED)")
        print(f"      E2E_ENTRY_ID={f['entry_id']}")
    sla = L.post("/api/findings/run-sla", {})
    L.check(sla.status_code == 200, "run SLA check", sla.text[:160])
    # 2) roles: grant + revoke + last-admin guard
    g = L.post("/api/admin/roles", {"email": "e2e.reviewer@stryker-demo.example", "role": "appzen_reviewer", "reason": "live e2e grant"})
    L.check(g.status_code == 200, "grant app role", g.text[:120])
    rv = L.post("/api/admin/roles/revoke", {"email": "e2e.reviewer@stryker-demo.example", "role": "appzen_reviewer", "reason": "live e2e revoke"})
    L.check(rv.status_code == 200, "revoke app role", rv.text[:120])
    # 3) UC entitlement on behalf of the admin: PII_UNMASK for myself lifts masks, revoke restores them
    email = me["email"]
    gr = L.post("/api/admin/entitlements", {"principal": email, "entitlement": "PII_UNMASK", "reason": "Live e2e: prove UC unmask path"})
    L.check(gr.status_code == 200, "grant UC PII_UNMASK (OBO)", gr.text[:160])
    time.sleep(2)
    reps = L.get("/api/reports")[0].json()["reports"]
    d = L.get(f"/api/reports/{reps[0]['report_id']}")[0].json()
    L.check("***" not in (d["employee"].get("national_id") or "***"), "UC returns clear national id while entitled", d["meta"]["pii"])
    rr = L.post("/api/admin/entitlements/revoke", {"principal": email, "entitlement": "PII_UNMASK", "reason": "Live e2e: restore masking"})
    L.check(rr.status_code == 200, "revoke UC PII_UNMASK (OBO)", rr.text[:160])
    time.sleep(2)
    d2 = L.get(f"/api/reports/{reps[0]['report_id']}")[0].json()
    L.check("***" in (d2["employee"].get("national_id") or ""), "masked again after revoke", d2["employee"].get("national_id"))


if __name__ == "__main__":
    sys.exit(main())
