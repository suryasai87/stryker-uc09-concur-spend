"""Stryker UC09: Concur spend report (Workday + Concur SAE/DDS/ADE + AppZen), PII masked and rows filtered by the
Workday org hierarchy in Unity Catalog. FastAPI monolith serving the built React app from ./static."""
from __future__ import annotations

import logging
import os
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend import rules
from backend.api import build_router
from backend.config import Settings
from backend.lakebase import Lakebase
from backend.notify import deliver
from backend.service import Service
from backend.synth import COMPLIANCE_DIRECTOR_ID, generate, persona_principal
from backend.uc import UCClient

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper(), format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("uc09")

settings = Settings()
uc = UCClient(settings)
lakebase = Lakebase(settings, uc.workspace_client)
svc = Service(settings, uc, lakebase)
STATIC_DIR = Path(__file__).parent / "static"


def seed_findings() -> list[dict]:
    """Deterministic disposition history for a few scenario entries (entry ids do not depend on the deployer)."""
    b = generate("seed@stryker-demo.example")
    by_vendor = {e["vendor_name"]: e["entry_id"] for e in b.tables["bronze_concur_sae_entry"]}
    comp = persona_principal(COMPLIANCE_DIRECTOR_ID, "seed@stryker-demo.example")
    analyst = persona_principal("100129", "seed@stryker-demo.example")
    return [
        {"entry_id": by_vendor["The Velvet Lounge & Casino"], "steps": [
            {"action": "FLAG", "from": "OPEN", "to": "FLAGGED", "actor": comp, "days_ago": 6,
             "reason": "MCC 7995 (casino) is prohibited; referred to Compliance for investigation"}]},
        {"entry_id": by_vendor["Hotel Am Schlossgarten"], "steps": [
            {"action": "FLAG", "from": "OPEN", "to": "FLAGGED", "actor": analyst, "days_ago": 30,
             "reason": "Folio shows a personal minibar item; asked the employee to confirm"},
            {"action": "RECOVER", "from": "FLAGGED", "to": "RECOVERY", "actor": comp, "days_ago": 28, "recovery": 49.68,
             "reason": "Employee confirmed the personal item; recover EUR 46 via payroll"}]},
        {"entry_id": by_vendor["Lufthansa (Business)"], "steps": [
            {"action": "APPROVE", "from": "OPEN", "to": "APPROVED", "actor": comp, "days_ago": 60,
             "reason": "Business class pre-approved: medical exception EX-2026-114 on file"}]},
        {"entry_id": by_vendor["Hilton Hartford"], "steps": [
            {"action": "APPROVE", "from": "OPEN", "to": "APPROVED", "actor": analyst, "days_ago": 90,
             "reason": "Low risk; within the city hotel cap"}]},
        {"entry_id": by_vendor["Sixt"], "steps": [
            {"action": "APPROVE", "from": "OPEN", "to": "APPROVED", "actor": analyst, "days_ago": 45,
             "reason": "Low risk; rental within policy"}]},
    ]


def startup_lakebase() -> bool:
    try:
        reviewers = [persona_principal(COMPLIANCE_DIRECTOR_ID, "x@y.z"), persona_principal("100129", "x@y.z")]
        lakebase.migrate_and_seed(seed_findings(), settings.bootstrap_admins, reviewers)
        if not lakebase.outbox(limit=1):
            all_f = uc.query(uc.app_credential(), f"SELECT * FROM {settings.fq}.gold_audit_finding")
            disp = lakebase.dispositions()
            views = []
            for f in all_f:
                d = disp.get(f["entry_id"], {})
                v = {**f, "flags_list": rules.flags_list(f.get("flags")), "status": d.get("status") or "OPEN"}
                views.append(v)
            lakebase.enqueue([deliver(m) for m in rules.sla_messages(views)])
        log.info("lakebase migrations + seed complete")
        return True
    except Exception as e:  # noqa: BLE001
        log.error("lakebase startup failed (app stays up, degraded): %s", e)
        return False


_ready = {"lakebase": False, "next_try": 0.0}


def _retry_loop():
    while not _ready["lakebase"]:
        time.sleep(30)
        _ready["lakebase"] = startup_lakebase()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _ready["lakebase"] = startup_lakebase()
    if not _ready["lakebase"]:
        threading.Thread(target=_retry_loop, daemon=True).start()
    yield


app = FastAPI(title="stryker-uc09-concur-spend", lifespan=lifespan)
app.include_router(build_router(svc))


@app.get("/api/{rest:path}")
def api_not_found(rest: str):
    return JSONResponse({"detail": f"unknown endpoint /api/{rest}"}, status_code=404)


if (STATIC_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=STATIC_DIR / "assets"), name="assets")


@app.get("/{full_path:path}")
def spa(full_path: str):
    candidate = STATIC_DIR / full_path
    if full_path and candidate.is_file() and STATIC_DIR in candidate.resolve().parents:
        return FileResponse(candidate)
    index = STATIC_DIR / "index.html"
    if index.exists():
        return FileResponse(index)
    return JSONResponse({"detail": "frontend not built"}, status_code=404)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("DATABRICKS_APP_PORT", "8000")))
