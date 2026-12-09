"""Playwright smoke of every page on the DEPLOYED app + one UI end-to-end workflow (flag a finding -> history -> DB row).

  uv run --no-project --with playwright --with requests --with databricks-sdk --with "psycopg[binary]" \
     --index-url https://pypi-proxy.dev.databricks.com/simple/ python scripts/smoke_playwright.py

Bearer from the OAuth profile is added via context.route ONLY for the app host. Screenshots -> docs/screenshots/.
Exit 0 only if every page rendered without app console errors and the workflow's DB effect is verified.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time

import requests
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, "docs", "screenshots")
os.makedirs(SHOTS, exist_ok=True)
APP = "stryker-uc09-concur-spend"


def sh(*args) -> dict:
    return json.loads(subprocess.run(list(args), capture_output=True, text=True, check=True).stdout)


TOKEN = sh("databricks", "auth", "token", "--profile", "fevm-serverless-stable-bico5u-oauth", "-o", "json")["access_token"]
BASE = sh("databricks", "apps", "get", APP, "--profile", "fevm-serverless-stable-bico5u", "-o", "json")["url"].rstrip("/")
API = requests.Session()
API.headers["Authorization"] = f"Bearer {TOKEN}"

PAGES = [
    ("01-how-it-works", "/", "text=Where it runs"),
    ("02-overview", "/overview", "[data-testid=source-pill]"),
    ("03-org-drilldown", "/org", "[data-testid=source-pill]"),
    ("04-reports", "/reports", "[data-testid=source-pill]"),
    ("06-audit-queue", "/audit", "[data-testid=sla-rules]"),
    ("09-outbox", "/outbox", "[data-testid=source-pill]"),
    ("10-governance", "/governance", "[data-testid=mask-row]"),
    ("12-data-model", "/data-model", ".react-flow"),
    ("13-admin", "/admin", "[data-testid=source-pill]"),
]


def main() -> int:
    fails = []
    errors: list[str] = []
    me = API.get(f"{BASE}/api/me", timeout=60).json()
    my_worker = (me.get("worker") or {}).get("worker_id")
    findings = API.get(f"{BASE}/api/findings", timeout=60).json()["findings"]
    target = next(f for f in findings if f["status"] == "OPEN" and f["employee_id"] != my_worker and f["risk_level"] != "HIGH")
    report_id = API.get(f"{BASE}/api/reports", timeout=60).json()["reports"][0]["report_id"]

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        ctx = browser.new_context(viewport={"width": 1600, "height": 1000})

        def add_auth(route, request):
            headers = {**request.headers, "authorization": f"Bearer {TOKEN}"}
            route.continue_(headers=headers)

        ctx.route(f"{BASE}/**", add_auth)
        page = ctx.new_page()
        page.on("console", lambda m: errors.append(f"[console.{m.type}] {page.url} {m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(f"[pageerror] {page.url} {e}"))

        def visit(name, path, selector, after=None):
            n0 = len(errors)
            t0 = time.time()
            page.goto(BASE + path, wait_until="domcontentloaded", timeout=120000)
            try:
                page.wait_for_selector(selector, timeout=90000)
                page.wait_for_load_state("networkidle", timeout=60000)
                if after:
                    after()
                page.wait_for_timeout(2200)  # let chart / flow entrance animations settle before the screenshot
                synthetic = page.locator("[data-testid=source-pill][data-kind=synthetic]").count()
                page.screenshot(path=os.path.join(SHOTS, f"{name}.png"))
                ok = synthetic == 0 and len(errors) == n0
                print(f"{'PASS' if ok else 'FAIL'}  {name:22s} {path:32s} {time.time() - t0:5.1f}s  synthetic_pills={synthetic} new_errors={len(errors) - n0}")
                if not ok:
                    fails.append(name)
            except Exception as e:  # noqa: BLE001
                page.screenshot(path=os.path.join(SHOTS, f"{name}-FAILED.png"))
                print(f"FAIL  {name}: {type(e).__name__}: {str(e)[:200]}")
                fails.append(name)

        for name, path, sel in PAGES:
            visit(name, path, sel)
        visit("05-report-detail", f"/reports/{report_id}", "[data-testid=source-pill]")

        # governance live proof
        def run_proof():
            page.click("[data-testid=run-proof]")
            page.wait_for_selector("[data-testid=parity-row]", timeout=120000)
            page.wait_for_timeout(800)
            if page.locator("[data-testid=match-no]").count():
                raise AssertionError("parity mismatch shown")
            page.locator("[data-testid=proof]").scroll_into_view_if_needed()
        visit("11-governance-proof", "/governance", "[data-testid=run-proof]", run_proof)

        # view as a director via the navbar switcher (admin)
        def view_as():
            page.select_option("select[name=view_as]", "100107")
            page.wait_for_selector("[data-testid=view-as-banner]", timeout=60000)
            page.wait_for_load_state("networkidle", timeout=60000)
            page.wait_for_timeout(1500)
        visit("14-view-as-director", "/overview", "select[name=view_as]", view_as)
        page.click("[data-testid=exit-view-as]")
        page.wait_for_timeout(1500)

        # UI end-to-end workflow: Flag a finding with a reason -> status FLAGGED -> history row
        eid = target["entry_id"]
        n0 = len(errors)
        page.goto(BASE + "/audit", wait_until="domcontentloaded")
        page.wait_for_selector(f"[data-testid=flag-{eid}]", timeout=90000)
        page.locator(f"[data-testid=finding-{eid}]").scroll_into_view_if_needed()
        page.click(f"[data-testid=flag-{eid}]")
        page.wait_for_selector("[data-testid=disposition-form]")
        page.fill("textarea[name=reason]", "Playwright e2e: ask the manager to confirm the business purpose")
        page.screenshot(path=os.path.join(SHOTS, "07-audit-disposition-dialog.png"))
        page.click("[data-testid=disposition-submit]")
        page.wait_for_function(f"document.querySelector('[data-testid=status-{eid}]')?.textContent?.includes('FLAGGED')", timeout=60000)
        page.click(f"[data-testid=history-{eid}]")
        page.wait_for_selector("[data-testid=history-list]", timeout=60000)
        page.wait_for_timeout(600)
        page.screenshot(path=os.path.join(SHOTS, "08-audit-history.png"))
        ui_ok = len(errors) == n0
        print(f"{'PASS' if ui_ok else 'FAIL'}  UI workflow: flagged {eid} and opened its history")
        if not ui_ok:
            fails.append("ui-workflow")

        # light theme screenshot of the overview
        page.goto(BASE + "/overview", wait_until="domcontentloaded")
        page.wait_for_selector("[data-testid=source-pill]", timeout=90000)
        page.wait_for_load_state("networkidle")
        page.click("[data-testid=theme-toggle]")
        page.wait_for_timeout(800)
        page.screenshot(path=os.path.join(SHOTS, "15-overview-light.png"))
        page.click("[data-testid=theme-toggle]")
        browser.close()

    # DB effect of the UI workflow, verified directly in Lakebase
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import psycopg
    from databricks.sdk import WorkspaceClient

    w = WorkspaceClient(profile="fevm-serverless-stable-bico5u")
    ep = "projects/stryker-demo/branches/production/endpoints/primary"
    host = w.postgres.get_endpoint(name=ep).status.hosts.host
    ip = [x for x in subprocess.run(["dig", "+short", host], capture_output=True, text=True).stdout.split() if x[:1].isdigit()]
    info = dict(host=host, dbname="databricks_postgres", user=w.current_user.me().user_name,
                password=w.postgres.generate_database_credential(endpoint=ep).token, sslmode="require")
    if ip:
        info["hostaddr"] = ip[-1]
    with psycopg.connect(**info) as c, c.cursor() as cur:
        cur.execute("SELECT status, version, reviewer FROM stryker_uc09_concur_spend.finding_disposition WHERE entry_id=%s", (eid,))
        d = cur.fetchone()
        cur.execute("SELECT action, from_status, to_status, actor FROM stryker_uc09_concur_spend.finding_history WHERE entry_id=%s ORDER BY id DESC LIMIT 1", (eid,))
        h = cur.fetchone()
    db_ok = d is not None and d[0] == "FLAGGED" and h is not None and h[2] == "FLAGGED"
    print(f"{'PASS' if db_ok else 'FAIL'}  Lakebase: finding_disposition={d} finding_history={h}")
    if not db_ok:
        fails.append("db-effect")

    print("\nconsole errors:" if errors else "\nno console errors from the app")
    for e in errors:
        print("  ", e[:300])
    print(f"\n{'ALL PASS' if not fails else 'FAILED: ' + ', '.join(fails)}  screenshots in {SHOTS}")
    return 0 if not fails else 1


if __name__ == "__main__":
    raise SystemExit(main())
