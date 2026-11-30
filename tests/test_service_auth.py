"""O-6: every non-health endpoint needs the service token, and fails closed."""

import os

os.environ.setdefault("WARDEN_PAMF_URL", "http://127.0.0.1:9")
os.environ.setdefault("WARDEN_GOV_URL", "http://127.0.0.1:9")
os.environ.setdefault("LOOP_WARDEN_URL", "http://127.0.0.1:9")
os.environ.setdefault("LOOP_EVENT_URL", "http://127.0.0.1:9")

import httpx
import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from src.event import app as event_mod
from src.governance import app as gov_mod
from src.loop import app as loop_mod
from src.warden import app as warden_mod
from tests.conftest import SERVICE_HEADERS, SERVICE_TOKEN

APPS = {"event": event_mod.app, "governance": gov_mod.app, "warden": warden_mod.app, "loop": loop_mod.app}
# Endpoints with their own role token (tests/test_privileged_auth.py).
ROLE_ONLY = {"/v1/governance/queue/{decision_id}/resolve", "/v1/warden/thaw"}


def _routes():
    for name, app in APPS.items():
        for route in app.routes:
            if isinstance(route, APIRoute) and route.path.startswith("/v1/"):
                for method in sorted(route.methods):
                    yield name, method, route.path


ALL = list(_routes())
PROTECTED = [r for r in ALL if not r[2].endswith("/health") and r[2] not in ROLE_ONLY]
HEALTH = [r for r in ALL if r[2].endswith("/health")]


def _call(name, method, path, headers=None):
    client = TestClient(APPS[name])
    url = path.replace("{job_id}", "job_x").replace("{decision_id}", "dec_x")
    return client.request(method, url, headers=headers or {}, json={})


def test_route_inventory_is_complete():
    # If a new route appears, this list must be reviewed.
    assert len(PROTECTED) == 12, PROTECTED
    assert len(HEALTH) == 4


@pytest.mark.parametrize("name,method,path", PROTECTED)
def test_no_token_is_401(name, method, path):
    assert _call(name, method, path).status_code == 401


@pytest.mark.parametrize("name,method,path", PROTECTED)
def test_wrong_token_is_403(name, method, path):
    assert _call(name, method, path, {"Authorization": "Bearer wrong-token-0123456789"}).status_code == 403


@pytest.mark.parametrize("name,method,path", PROTECTED)
def test_unset_service_token_fails_closed_503(name, method, path, monkeypatch):
    monkeypatch.delenv("AETHERMESH_SERVICE_TOKEN")
    assert _call(name, method, path, SERVICE_HEADERS).status_code == 503


@pytest.mark.parametrize("name,method,path", PROTECTED)
def test_short_service_token_fails_closed_503(name, method, path, monkeypatch):
    monkeypatch.setenv("AETHERMESH_SERVICE_TOKEN", "short")
    assert _call(name, method, path, {"Authorization": "Bearer short"}).status_code == 503


@pytest.mark.parametrize("name,method,path", HEALTH)
def test_health_stays_public(name, method, path, monkeypatch):
    monkeypatch.delenv("AETHERMESH_SERVICE_TOKEN")
    assert _call(name, method, path).status_code == 200


def test_privileged_token_does_not_unlock_service_routes(monkeypatch):
    monkeypatch.setenv("AETHERMESH_RESOLVER_TOKEN", "resolver-token-0123456789")
    r = _call("governance", "POST", "/v1/governance/evaluate", {"Authorization": "Bearer resolver-token-0123456789"})
    assert r.status_code == 403


def test_warden_sends_service_token_to_governance(monkeypatch):
    seen = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        seen["url"], seen["headers"] = url, headers or {}
        return httpx.Response(200, json={"verdict": "admit", "decision_id": "d"}, request=httpx.Request("POST", url))

    monkeypatch.setattr(warden_mod.httpx, "post", fake_post)
    r = TestClient(warden_mod.app).post("/v1/warden/gate", headers=SERVICE_HEADERS, json={"actor": "loop", "kind": "job_accept", "amount_usd": 10})
    assert r.json()["verdict"] == "admit"
    assert seen["headers"].get("Authorization") == f"Bearer {SERVICE_TOKEN}"


def test_governance_refusal_makes_warden_deny(monkeypatch):
    # Warden reaches governance but is refused (token mismatch): fail closed, deny.
    def refused(url, json=None, headers=None, timeout=None):
        return httpx.Response(403, json={"detail": "service role required"}, request=httpx.Request("POST", url))

    monkeypatch.setattr(warden_mod.httpx, "post", refused)
    r = TestClient(warden_mod.app).post("/v1/warden/gate", headers=SERVICE_HEADERS, json={"actor": "loop", "kind": "job_accept", "amount_usd": 10})
    assert r.json()["verdict"] == "deny"
