"""Runtime settings, all from the environment (bundle-injected on Databricks Apps, profile locally)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _csv(v: str | None) -> list[str]:
    return [x.strip().lower() for x in (v or "").split(",") if x.strip()]


@dataclass(frozen=True)
class Settings:
    app_name: str = field(default_factory=lambda: os.getenv("APP_NAME", "stryker-uc09-concur-spend"))
    catalog: str = field(default_factory=lambda: os.getenv("UC_CATALOG", "serverless_stable_bico5u_catalog"))
    schema: str = field(default_factory=lambda: os.getenv("UC_SCHEMA", "stryker_uc09_concur_spend"))
    warehouse_id: str = field(default_factory=lambda: os.getenv("DATABRICKS_WAREHOUSE_ID", ""))
    lakebase_project: str = field(default_factory=lambda: os.getenv("LAKEBASE_PROJECT", "stryker-demo"))
    lakebase_branch: str = field(default_factory=lambda: os.getenv("LAKEBASE_BRANCH", "projects/stryker-demo/branches/production"))
    lakebase_endpoint: str = field(default_factory=lambda: os.getenv("LAKEBASE_ENDPOINT", "projects/stryker-demo/branches/production/endpoints/primary"))
    lakebase_database: str = field(default_factory=lambda: os.getenv("LAKEBASE_DATABASE", "databricks_postgres"))
    pg_schema: str = field(default_factory=lambda: os.getenv("PG_SCHEMA", "stryker_uc09_concur_spend"))
    bootstrap_admins: list[str] = field(default_factory=lambda: _csv(os.getenv("BOOTSTRAP_ADMINS")))
    medallion_job_id: str = field(default_factory=lambda: os.getenv("MEDALLION_JOB_ID", ""))
    profile: str | None = field(default_factory=lambda: os.getenv("DATABRICKS_PROFILE") or None)
    teams_webhook_url: str = field(default_factory=lambda: os.getenv("TEAMS_WEBHOOK_URL", ""))
    smtp_host: str = field(default_factory=lambda: os.getenv("SMTP_HOST", ""))
    smtp_from: str = field(default_factory=lambda: os.getenv("SMTP_FROM", ""))
    local_dev_email: str | None = field(default_factory=lambda: os.getenv("LOCAL_DEV_EMAIL") or None)

    @property
    def fq(self) -> str:
        return f"{self.catalog}.{self.schema}"

    @property
    def host(self) -> str:
        h = os.getenv("DATABRICKS_HOST", "")
        if h and not h.startswith("http"):
            h = "https://" + h
        return h.rstrip("/")


VERSION = "1.0.0"
