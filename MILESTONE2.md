# Milestone 2 — Control Plane REST API Skeleton

Source: Technical PRD v1.1.0, Section 4.

Two endpoints, no AI/workflow-engine/gRPC-runner logic yet — just clean
CRUD through the tenant-isolated persistence layer from Milestone 1.

## What's new here

```
src/api/main.py            FastAPI app entrypoint
src/api/deps.py             DB session + tenant context (placeholder auth)
src/api/schemas.py          Request/response models
src/api/v1/certificates.py  POST /api/v1/certificates/ingest
src/api/v1/workflows.py     POST /api/v1/workflows/{id}/renew
requirements-m2.txt         fastapi, uvicorn, httpx
```

## Important simplifications (by design, for this milestone)

- **Auth is a placeholder.** The PRD specifies Bearer JWT / API Key
  (Section 4.1). For now, tenant identity comes from an `X-Tenant-Id`
  header so we can exercise the real tenant-isolated DB layer end-to-end.
  Real auth is a later milestone.
- **No real certificate parsing.** `serial_number` and `issuer_name` are
  placeholders; `valid_until` defaults to +90 days. Real PEM parsing
  (via `cryptography`) comes later.
- **`/renew` doesn't dispatch a real job.** It updates
  `workflow_executions.current_state` and returns a fake `job_id`. Real
  gRPC dispatch to a Hybrid Runner is Milestone 4.

## Setup

```bash
uv pip install -r requirements-m2.txt
```

## Run it

```bash
uvicorn src.api.main:app --reload
```

Visit http://127.0.0.1:8000/docs for interactive OpenAPI docs (FastAPI
generates this automatically).

## Try it with curl

**1. Health check:**
```bash
curl http://127.0.0.1:8000/healthz
```

**2. You need a tenant to exist first (from Milestone 1's schema) — create one:**
```bash
psql -h 127.0.0.1 -p 5432 certpulse_dev -c \
  "INSERT INTO tenants (id, name, slug) VALUES ('11111111-1111-1111-1111-111111111111', 'Demo Tenant', 'demo-tenant');"
```

**3. Ingest a certificate:**
```bash
curl -X POST http://127.0.0.1:8000/api/v1/certificates/ingest \
  -H "Content-Type: application/json" \
  -H "X-Tenant-Id: 11111111-1111-1111-1111-111111111111" \
  -d '{
    "discovery_source": "MANUAL_TEST",
    "common_name": "payments-api.internal.company.com",
    "port": 443,
    "ip_address": "10.240.12.88",
    "pem_encoded_cert": "-----BEGIN CERTIFICATE-----\nFAKE\n-----END CERTIFICATE-----",
    "environment": "PRODUCTION"
  }'
```

Save the `workflow_execution_id` from the response for the next step.

**4. Trigger renewal on that workflow:**
```bash
curl -X POST http://127.0.0.1:8000/api/v1/workflows/<WORKFLOW_ID>/renew \
  -H "Content-Type: application/json" \
  -H "X-Tenant-Id: 11111111-1111-1111-1111-111111111111" \
  -d '{
    "target_ca": "SECTIGO_REST",
    "override_approvals": false
  }'
```

**5. Verify tenant isolation still holds** — retry step 4 with a
different `X-Tenant-Id` (any other valid UUID) and confirm you get a
404, not the other tenant's workflow.

## Next milestone

Milestone 3: the workflow state machine as its own testable module
(PRD Section 6), replacing the direct state writes in `workflows.py`
with proper guard-condition-checked transitions.
