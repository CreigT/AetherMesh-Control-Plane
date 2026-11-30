"""O-6: queue resolve and Warden thaw need a role token and fail closed."""

import os

os.environ.setdefault("WARDEN_PAMF_URL", "http://127.0.0.1:9")
os.environ.setdefault("WARDEN_GOV_URL", "http://127.0.0.1:9")

import pytest
from fastapi.testclient import TestClient

from src.governance import app as gov_mod
from src.warden import app as warden_mod
from tests.conftest import SERVICE_HEADERS

RESOLVER = "resolver-token-0123456789"
OPERATOR = "operator-token-0123456789"

gov = TestClient(gov_mod.app, headers=SERVICE_HEADERS)
warden = TestClient(warden_mod.app, headers=SERVICE_HEADERS)
# Clients with no default token, for the "no token at all" cases.
gov_bare = TestClient(gov_mod.app)
warden_bare = TestClient(warden_mod.app)


@pytest.fixture(autouse=True)
def tokens(monkeypatch):
    monkeypatch.setenv("AETHERMESH_RESOLVER_TOKEN", RESOLVER)
    monkeypatch.setenv("AETHERMESH_OPERATOR_TOKEN", OPERATOR)


def _queue_item() -> str:
    r = gov.post("/v1/governance/evaluate", json={"actor": "loop", "kind": "job_accept", "amount_usd": 80})
    assert r.json()["verdict"] == "review"
    return r.json()["decision_id"]


def _bearer(t: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {t}"}


def test_resolve_without_token_is_401_and_item_stays_queued() -> None:
    did = _queue_item()
    assert gov_bare.post(f"/v1/governance/queue/{did}/resolve").status_code == 401
    assert any(q["decision_id"] == did for q in gov.get("/v1/governance/queue").json()["items"])


def test_resolve_with_wrong_role_token_is_403() -> None:
    did = _queue_item()
    assert gov.post(f"/v1/governance/queue/{did}/resolve", headers=_bearer(OPERATOR)).status_code == 403
    assert any(q["decision_id"] == did for q in gov.get("/v1/governance/queue").json()["items"])


def test_resolve_with_resolver_token_succeeds() -> None:
    did = _queue_item()
    r = gov.post(f"/v1/governance/queue/{did}/resolve", headers=_bearer(RESOLVER))
    assert r.status_code == 200
    assert not any(q["decision_id"] == did for q in gov.get("/v1/governance/queue").json()["items"])


def test_resolve_fails_closed_when_unconfigured(monkeypatch) -> None:
    monkeypatch.delenv("AETHERMESH_RESOLVER_TOKEN")
    did = _queue_item()
    assert gov.post(f"/v1/governance/queue/{did}/resolve", headers=_bearer(RESOLVER)).status_code == 503
    assert any(q["decision_id"] == did for q in gov.get("/v1/governance/queue").json()["items"])


def test_short_token_config_fails_closed(monkeypatch) -> None:
    monkeypatch.setenv("AETHERMESH_OPERATOR_TOKEN", "short")
    assert warden.post("/v1/warden/thaw", headers=_bearer("short")).status_code == 503


def test_thaw_without_token_keeps_freeze() -> None:
    warden_mod.frozen_local = True
    assert warden_bare.post("/v1/warden/thaw").status_code == 401
    assert warden_mod.frozen_local is True


def test_thaw_with_wrong_role_token_keeps_freeze() -> None:
    warden_mod.frozen_local = True
    assert warden.post("/v1/warden/thaw", headers=_bearer(RESOLVER)).status_code == 403
    assert warden_mod.frozen_local is True


def test_thaw_with_operator_token_unfreezes() -> None:
    warden_mod.frozen_local = True
    r = warden.post("/v1/warden/thaw", headers=_bearer(OPERATOR))
    assert r.status_code == 200
    assert warden_mod.frozen_local is False


def test_evaluate_and_queue_work_with_service_token() -> None:
    assert gov.post("/v1/governance/evaluate", json={"actor": "a", "kind": "k", "amount_usd": 1}).status_code == 200
    assert gov.get("/v1/governance/queue").status_code == 200
