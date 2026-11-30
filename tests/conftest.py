import os

import pytest

# Service token shared by the tests. Real deployments set their own value.
SERVICE_TOKEN = "service-token-0123456789"
SERVICE_HEADERS = {"Authorization": f"Bearer {SERVICE_TOKEN}"}
os.environ.setdefault("AETHERMESH_SERVICE_TOKEN", SERVICE_TOKEN)


@pytest.fixture(autouse=True)
def _service_token(monkeypatch):
    monkeypatch.setenv("AETHERMESH_SERVICE_TOKEN", SERVICE_TOKEN)
