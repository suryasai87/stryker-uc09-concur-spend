"""Stryker UC09 Concur spend app (bootstrap build: health + identity probe)."""
import os

from fastapi import FastAPI, Request

app = FastAPI(title="stryker-uc09-concur-spend")


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/probe/identity")
def probe(request: Request):
    tok = request.headers.get("x-forwarded-access-token")
    out = {
        "forwarded_email": request.headers.get("x-forwarded-email"),
        "has_user_token": bool(tok),
    }
    try:
        from databricks import sql
        from databricks.sdk.core import Config

        cfg = Config()
        http_path = f"/sql/1.0/warehouses/{os.environ['DATABRICKS_WAREHOUSE_ID']}"
        with sql.connect(server_hostname=cfg.host, http_path=http_path, credentials_provider=lambda: cfg.authenticate) as c:
            with c.cursor() as cur:
                cur.execute("SELECT current_user()")
                out["sp_current_user"] = cur.fetchone()[0]
        if tok:
            with sql.connect(server_hostname=cfg.host, http_path=http_path, access_token=tok) as c:
                with c.cursor() as cur:
                    cur.execute("SELECT current_user()")
                    out["obo_current_user"] = cur.fetchone()[0]
    except Exception as e:  # probe only
        out["error"] = f"{type(e).__name__}: {e}"[:400]
    return out


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("DATABRICKS_APP_PORT", "8000")))
