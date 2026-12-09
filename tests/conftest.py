import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))
sys.path.insert(0, os.path.join(ROOT, "tests"))

from backend.config import Settings  # noqa: E402


@pytest.fixture(scope="session")
def snapshot():
    with open(os.path.join(ROOT, "app", "backend", "snapshot.json")) as f:
        return json.load(f)


@pytest.fixture()
def settings(monkeypatch):
    monkeypatch.setenv("DATABRICKS_WAREHOUSE_ID", "wh-test")
    monkeypatch.setenv("DATABRICKS_HOST", "https://example.cloud.databricks.com")
    monkeypatch.setenv("MEDALLION_JOB_ID", "123")
    monkeypatch.setenv("DATABRICKS_CLIENT_ID", "00000000-1111-2222-3333-444444444444")
    monkeypatch.delenv("TEAMS_WEBHOOK_URL", raising=False)
    monkeypatch.delenv("SMTP_HOST", raising=False)
    return Settings()
