# Milestone 3 — Workflow State Machine

Source: Technical PRD v1.1.0, Section 6.

## What's new here

```
src/domain/workflow_state_machine.py     States, events, guards, transition matrix
tests/unit/test_workflow_state_machine.py  Unit tests — every matrix row + rejections
src/api/v1/workflows.py                    UPDATED: /renew now goes through the real state machine
```

`workflow_state_machine.py` is framework-free — no DB, no FastAPI — so it's
fast to test in isolation and reusable later by the Celery workers that
will actually drive certificate issuance.

## Important behavior change

Previously, `POST /workflows/{id}/renew` blindly overwrote
`current_state = "ISSUING"` regardless of what state the workflow was
actually in. Now it only succeeds if the workflow is in
`AWAITING_APPROVAL` — matching the PRD's actual transition matrix
(`AWAITING_APPROVAL --APPROVAL_GRANTED--> ISSUING`).

This means: a certificate fresh off `/ingest` starts in
`AI_RESOLVING_OWNER` (per Milestone 2), and calling `/renew` on it now
will correctly fail with **409 Conflict** — because there's no direct
`AI_RESOLVING_OWNER -> ISSUING` transition in the matrix. This is
correct behavior, not a bug: the PRD requires passing through AI
ownership resolution (Milestone 6, not built yet) before a workflow can
reach `AWAITING_APPROVAL`.

## Install

```bash
uv pip install -r requirements.txt -r requirements-m2.txt
```
(No new dependencies for Milestone 3 — just merging files.)

## Run the unit tests (no DB needed — these are pure logic tests)

```bash
pytest tests/unit/test_workflow_state_machine.py -v
```

All 20 should pass: 11 happy-path transitions (one per matrix row), 6
guard-rejection cases, 3 invalid-transition cases.

## Testing the updated `/renew` endpoint end-to-end

Since AI ownership resolution isn't built yet, manually advance a
workflow to `AWAITING_APPROVAL` to test the real success path:

```bash
psql -h 127.0.0.1 -p 5432 certpulse_dev -c \
  "UPDATE workflow_executions SET current_state = 'AWAITING_APPROVAL' WHERE id = '<WORKFLOW_ID>';"
```

Then retry the `/renew` curl call from Milestone 2 — it should now
succeed and transition to `ISSUING`.

To confirm the new guard is actually enforced, try `/renew` again
immediately on the *same* workflow (now in `ISSUING`, not
`AWAITING_APPROVAL`) — expect a **409 Conflict**, since there's no
`ISSUING --APPROVAL_GRANTED-->` transition defined.

## Next milestone

Milestone 4: the gRPC Runner protocol (PRD Section 2) — Protobuf
message definitions, bidirectional streaming, and `job_id`-based
idempotency.
