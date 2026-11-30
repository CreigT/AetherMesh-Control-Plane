"""Governance or Warden unreachable: every amount is blocked with a clear reason."""

import os

os.environ.setdefault("WARDEN_PAMF_URL", "http://127.0.0.1:9")
os.environ.setdefault("WARDEN_GOV_URL", "http://127.0.0.1:9")
os.environ.setdefault("LOOP_WARDEN_URL", "http://127.0.0.1:9")
os.environ.setdefault("LOOP_EVENT_URL", "http://127.0.0.1:9")

import pytest
from fastapi.testclient import TestClient

from src.loop import app as loop_mod
from src.warden import app as warden_mod
from tests.conftest import SERVICE_HEADERS

warden = TestClient(warden_mod.app, headers=SERVICE_HEADERS)
loop = TestClient(loop_mod.app, headers=SERVICE_HEADERS)


@pytest.mark.parametrize("amount", [0, 1, 45, 49.99, 50, 80, 249, 250, 300])
def test_warden_denies_every_amount_when_governance_unreachable(amount) -> None:
    warden_mod.frozen_local = False
    r = warden.post("/v1/warden/gate", json={"actor": "loop", "kind": "job_accept", "amount_usd": amount})
    assert r.status_code == 200
    body = r.json()
    assert body["verdict"] == "deny"
    assert body["decision_id"] == "local-deny"
    assert "governance unreachable" in body["reason"]
    assert "freeze" not in body
    assert warden_mod.frozen_local is False


def test_loop_blocks_small_job_when_warden_unreachable() -> None:
    before = len(loop_mod.ledger)
    r = loop.post("/v1/loop/jobs", json={"customer": "c", "amount_usd": 45})
    assert r.status_code == 423
    detail = r.json()["detail"]
    assert detail["state"] == "blocked"
    assert "warden unreachable" in detail["gate"]["reason"]
    assert len(loop_mod.ledger) == before


def test_loop_blocks_unknown_verdict(monkeypatch) -> None:
    monkeypatch.setattr(loop_mod, "_gate", lambda *a, **k: {"detail": "error body without a verdict"})
    before = len(loop_mod.ledger)
    r = loop.post("/v1/loop/jobs", json={"customer": "c", "amount_usd": 10})
    assert r.status_code == 423
    assert len(loop_mod.ledger) == before


def test_loop_refund_blocked_on_deny(monkeypatch) -> None:
    loop_mod.jobs["job_t"] = {"job_id": "job_t", "amount_usd": 20, "state": "collected", "net_usd": 18.4, "tax_reserve_usd": 1.6}
    monkeypatch.setattr(loop_mod, "_gate", lambda *a, **k: {"verdict": "deny", "reason": "x"})
    before = len(loop_mod.ledger)
    assert loop.post("/v1/loop/jobs/job_t/refund").status_code == 423
    assert loop_mod.jobs["job_t"]["state"] == "collected"
    assert len(loop_mod.ledger) == before


def test_loop_admit_still_collects(monkeypatch) -> None:
    monkeypatch.setattr(loop_mod, "_gate", lambda *a, **k: {"verdict": "admit"})
    r = loop.post("/v1/loop/jobs", json={"customer": "c", "amount_usd": 45})
    assert r.status_code == 201
    assert r.json()["state"] == "collected"
