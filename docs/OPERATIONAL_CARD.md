# AetherMesh Control Plane Operational Card
**Policy-mediated control plane slice (event → governance → Warden gate → money loop)**  
Sponsored by CREIGNIFICENT LLC · Status: Prototype slice with stubs

## Purpose
Illustrate a motion-by-default control plane for a single janitorial money loop: request intake, risk thresholds, review/freeze gates, and traceable decisions. Review only on over-cap or irreversible actions.

## Trust Boundaries
- Caps are explicit: REVIEW_CAP_USD=50, FREEZE_CAP_USD=250 (overridable).
- $45 example → admit and proceed (stubs).
- $80 example → review queue, no collect.
- $300 example → Warden kill + PAMF freeze request.
- Collect and ads are stubs. No live Stripe or real payment execution.
- Services are separate (ports 8100–8130). They share one service token (`AETHERMESH_SERVICE_TOKEN`) for calls to each other; it is a shared secret, not per-service identity.
- A requested freeze is not proof of hardware isolation or tamper-proof enforcement.

## Core Flow
POST /v1/loop/jobs (bearer token) → event/governance check → Warden gate (if threshold) → stub collect/ledger or review/freeze

## Current Enforcement (slice)
- Threshold logic present for review and freeze.
- Warden gate and PAMF freeze request are implemented as illustrated calls.
- Collection and payment steps are stubs only.
- No durable production store or live external integrations in this slice.
- Queue resolve (`POST /v1/governance/queue/{id}/resolve`) needs the `governance_resolver` role token (`AETHERMESH_RESOLVER_TOKEN`), and Warden thaw (`POST /v1/warden/thaw`) needs the `warden_operator` role token (`AETHERMESH_OPERATOR_TOKEN`). Missing or short (<16 chars) config fails closed with 503; no token is 401; the wrong role's token is 403 (`src/auth.py`, `tests/test_privileged_auth.py`).
- Every other endpoint except the four `/health` checks (evaluate, queue read, gate, event publish/list/subscribe, and all six loop routes) needs the `service` token (`AETHERMESH_SERVICE_TOKEN`), with the same 503 / 401 / 403 behavior. Warden and the loop send it on their calls to governance, Warden and events; if the receiving service refuses, the caller fails closed (deny, no money moves). `tests/test_service_auth.py` enumerates every route so a new unauthenticated route fails the suite.
- Health checks stay public and expose no secrets.
- Fail closed: when governance is unreachable, Warden returns `deny` (`local-deny`) for every amount with a stated reason, and triggers no freeze. When Warden is unreachable or returns no verdict, the loop blocks the job (423) and moves no money (`tests/test_fail_closed.py`).

## Explicit Non-Goals (current)
- Does not process real payments.
- Does not provide hardware-level isolation.
- Does not automatically enforce across unrelated agents.
- Stubs are not production enforcement.

## Verification Points
1. $45 job proceeds through stubs without review.
2. $80 job enters review queue and does not collect.
3. $300 job triggers Warden kill + freeze request.
4. No live Stripe or real fund movement occurs.

## Next Secure Step
Replace stubs with real (or clearly isolated) execution paths and add durable audit logging before any sensitive deployment. Validate kill-switch and freeze behavior against actual failure cases.
