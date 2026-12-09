"""Unity Catalog access through the SQL Statement Execution REST API.

One client, two credentials:
  * `Credential.app()`   the app service principal (SDK env auth on Apps, CLI profile locally);
  * `Credential.user(t)` the viewer's forwarded token (Databricks Apps user authorization, scope `sql`):
                         UC row filters and column masks then evaluate `current_user()` = the real viewer.
Values are bound as named parameters (`:name`), never formatted into SQL.
"""
from __future__ import annotations

import hashlib
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable

import requests

from .config import Settings

_NUM_FLOAT = {"DECIMAL", "DOUBLE", "FLOAT"}
_NUM_INT = {"INT", "BIGINT", "LONG", "SHORT", "BYTE", "TINYINT", "SMALLINT", "INTEGER"}


class UCError(RuntimeError):
    pass


@dataclass(frozen=True)
class Credential:
    kind: str  # "app" | "user"
    key: str   # cache partition: "app" or a hash of the user's email
    headers_fn: Callable[[], dict]

    @staticmethod
    def user(token: str, email: str) -> "Credential":
        k = "user:" + hashlib.sha256(email.lower().encode()).hexdigest()[:16]
        return Credential("user", k, lambda: {"Authorization": f"Bearer {token}"})


class UCClient:
    def __init__(self, settings: Settings, workspace_client_factory: Callable[[], Any] | None = None):
        self.s = settings
        self._wc_factory = workspace_client_factory
        self._wc = None
        self._lock = threading.Lock()
        self._cache: dict[tuple, tuple[float, list[dict]]] = {}
        self._session = requests.Session()

    # --------------------------------------------------------------- credentials
    def workspace_client(self):
        if self._wc is None:
            with self._lock:
                if self._wc is None:
                    if self._wc_factory:
                        self._wc = self._wc_factory()
                    else:
                        from databricks.sdk import WorkspaceClient

                        self._wc = WorkspaceClient(profile=self.s.profile) if self.s.profile else WorkspaceClient()
        return self._wc

    def host(self) -> str:
        return self.s.host or self.workspace_client().config.host.rstrip("/")

    def app_credential(self) -> Credential:
        return Credential("app", "app", lambda: self.workspace_client().config.authenticate())

    # --------------------------------------------------------------- execution
    def query(self, cred: Credential, statement: str, params: dict | None = None, ttl: float = 0.0,
              timeout_s: float = 90.0) -> list[dict]:
        key = (cred.key, statement, tuple(sorted((params or {}).items())))
        now = time.time()
        if ttl > 0:
            hit = self._cache.get(key)
            if hit and hit[0] > now:
                return hit[1]
        rows = self._execute(cred, statement, params, timeout_s)
        if ttl > 0:
            self._cache[key] = (now + ttl, rows)
        return rows

    def invalidate(self) -> None:
        self._cache.clear()

    def _execute(self, cred: Credential, statement: str, params: dict | None, timeout_s: float) -> list[dict]:
        if not self.s.warehouse_id:
            raise UCError("DATABRICKS_WAREHOUSE_ID is not configured")
        body = {
            "warehouse_id": self.s.warehouse_id,
            "statement": statement,
            "wait_timeout": "30s",
            "on_wait_timeout": "CONTINUE",
            "format": "JSON_ARRAY",
            "disposition": "INLINE",
        }
        if params:
            body["parameters"] = [{"name": k, "value": None if v is None else str(v), "type": "STRING"} for k, v in params.items()]
        url = f"{self.host()}/api/2.0/sql/statements"
        r = self._session.post(url, json=body, headers=cred.headers_fn(), timeout=60)
        if r.status_code >= 400:
            raise UCError(f"statement submit failed: HTTP {r.status_code}: {r.text[:300]}")
        resp = r.json()
        deadline = time.time() + timeout_s
        while resp.get("status", {}).get("state") in ("PENDING", "RUNNING"):
            if time.time() > deadline:
                raise UCError("statement timed out")
            time.sleep(0.6)
            g = self._session.get(f"{url}/{resp['statement_id']}", headers=cred.headers_fn(), timeout=30)
            if g.status_code >= 400:
                raise UCError(f"statement poll failed: HTTP {g.status_code}")
            resp = g.json()
        st = resp.get("status", {})
        if st.get("state") != "SUCCEEDED":
            msg = (st.get("error") or {}).get("message") or st.get("state")
            raise UCError(f"statement failed: {msg}"[:500])
        cols = [(c["name"], (c.get("type_name") or "STRING").upper()) for c in resp.get("manifest", {}).get("schema", {}).get("columns", [])]
        data = (resp.get("result") or {}).get("data_array") or []
        return [{n: _conv(v, t) for (n, t), v in zip(cols, row)} for row in data]


def _conv(v, t: str):
    if v is None:
        return None
    if t in _NUM_FLOAT:
        return float(v)
    if t in _NUM_INT:
        return int(v)
    if t == "BOOLEAN":
        return v in (True, "true", "TRUE", "1")
    return v
