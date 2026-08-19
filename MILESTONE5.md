# Milestone 5 — Wiring the Workflow Engine to the gRPC Runner Protocol

Source: Technical PRD v1.1.0, Sections 2, 4.2, and 6 — now working together.

## What changed

```
src/api/main.py                        Starts the gRPC server in a background thread on FastAPI startup
src/api/v1/workflows.py                /renew now dispatches a real job over gRPC, not a fake job_id
src/control_plane/runner_registry.py   Runners now register with their tenant_id
src/control_plane/server.py            Incoming JobResults now drive the workflow state machine
src/control_plane/job_result_handler.py  NEW — advances ISSUING -> DEPLOYING on a successful JobResult
```

## The full loop, end to end

1. `POST /certificates/ingest` creates a certificate + workflow (state: `AI_RESOLVING_OWNER`)
2. (manually, until Milestone 6) bump the workflow to `AWAITING_APPROVAL`
3. `POST /workflows/{id}/renew` transitions it to `ISSUING` **and** dispatches an `ExecuteJobCommand` over gRPC to a connected runner for that tenant
4. The runner "executes" the job (simulated) and sends back a `JobResult`
5. The control plane's `job_result_handler` receives it and transitions the workflow `ISSUING -> DEPLOYING` automatically — no extra API call needed

Step 5 is the new part. Previously the workflow just sat in `ISSUING`
forever with nothing watching for the runner's response.

## Known gap worth flagging

The Section 6 transition matrix has no defined transition for a
**failed** issuance (only `DEPLOYING -> FAILED_ROLLBACK` on deploy
failure is defined — there's no `ISSUING -> FAILED_ROLLBACK` or similar
for a CA/CSR failure). `job_result_handler.py` currently just logs a
failed `JobResult` and leaves the workflow stuck in `ISSUING`. Worth
resolving with whoever owns the PRD before this goes further — a
`CSR_FAILED` event with its own guard and target state is probably
needed.

## Setup — no new dependencies, just merge the changed files

```bash
cp -r ~/Downloads/certpulse-m5/* ~/Desktop/Project/
cd ~/Desktop/Project
```

## Important: only one gRPC server now

Milestone 4 let you run `python -m src.control_plane.server` standalone
on port 50051. **Don't run that alongside `uvicorn` now** — `uvicorn`
starts its own copy of the gRPC server on the same port on startup, and
the second one will fail with "Address already in use". Just run
`uvicorn`; it brings the gRPC server up with it.

## Run it

**Terminal 1 — the API (now also runs the gRPC server internally):**
```bash
uvicorn src.api.main:app --reload
```
You should see `[main] gRPC RunnerControlService started on port 50051`
in the startup logs.

**Terminal 2 — a runner (same prototype client from Milestone 4):**
```bash
python -m src.runner.client
```
Watch Terminal 1's logs for `[server] runner connected: ...`.

**Terminal 3 — drive the workflow:**

```bash
# 1. Create a tenant (skip if you already have the demo tenant)
psql -h 127.0.0.1 -p 5432 certpulse_dev -c \
  "INSERT INTO tenants (id, name, slug) VALUES ('11111111-1111-1111-1111-111111111111', 'Demo Tenant', 'demo-tenant') ON CONFLICT DO NOTHING;"

# 2. Ingest a certificate
curl -X POST http://127.0.0.1:8000/api/v1/certificates/ingest \
  -H "Content-Type: application/json" \
  -H "X-Tenant-Id: 11111111-1111-1111-1111-111111111111" \
  -d '{
    "discovery_source": "MANUAL_TEST",
    "common_name": "renewal-demo.example.com",
    "pem_encoded_cert": "-----BEGIN CERTIFICATE-----\nFAKE\n-----END CERTIFICATE-----"
  }'
# note the workflow_execution_id from the response

# 3. Bump it to AWAITING_APPROVAL (replace <ID>)
psql -h 127.0.0.1 -p 5432 certpulse_dev -c \
  "UPDATE workflow_executions SET current_state = 'AWAITING_APPROVAL' WHERE id = '<ID>';"

# 4. Trigger renewal — this is the real test
curl -X POST http://127.0.0.1:8000/api/v1/workflows/<ID>/renew \
  -H "Content-Type: application/json" \
  -H "X-Tenant-Id: 11111111-1111-1111-1111-111111111111" \
  -d '{"target_ca": "SECTIGO_REST", "override_approvals": false}'
```

**What to check:**

- The `/renew` response should now show `assigned_runner_id` populated
  with a real `runner-...` id (Milestone 4's version always returned
  `null` here).
- Terminal 2 (the runner) should print `executing job_id=...` and
  `job_result sent for job_id=...`.
- Terminal 1 (the API/server) should print the `job_result_handler`
  transition log: `workflow <ID>: ISSUING -> DEPLOYING`.
- Confirm in the database directly:
  ```bash
  psql -h 127.0.0.1 -p 5432 certpulse_dev -c \
    "SELECT current_state FROM workflow_executions WHERE id = '<ID>';"
  ```
  Should show `DEPLOYING` — advanced automatically, with no extra API
  call from you.

## Next milestone

Milestone 6: the AI ownership-resolution RAG pipeline (PRD Section 5) —
the highest-risk, most novel part of the system, saved for once
everything around it is solid. This is also where the
`DISCOVERED -> AI_RESOLVING_OWNER -> AWAITING_APPROVAL` path stops
needing to be faked with manual SQL updates.
