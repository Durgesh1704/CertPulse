# Milestone 4 — gRPC Runner Protocol

Source: Technical PRD v1.1.0, Section 2.

## What's new here

```
proto/runner_service.proto           The full protocol definition (Section 2.1)
generate_proto.sh                    Compiles the .proto into Python stubs
src/control_plane/runner_registry.py In-memory registry of connected runners
src/control_plane/server.py          gRPC server: ConnectStream + Ping
src/runner/client.py                 Prototype Hybrid Runner (Python, not Go/Rust yet)
scripts/demo_end_to_end.py           Single-process demo proving the round trip
requirements-m4.txt                  grpcio, grpcio-tools
```

## Important notes on scope and simplifications

- **The runner is Python for now, not Go/Rust.** The PRD calls for a
  native Go or Rust binary (Section 1.1) for the real Hybrid Runner.
  This Python version exists purely to validate the wire protocol
  quickly. Porting to Go is a good task once the protocol is proven —
  the `.proto` file doesn't change either way.
- **`CancelJobCommand`, `ConfigureScannerCommand`, `DiscoveryPayload`,
  and `AuditLogBatch` message bodies were reconstructed**, not copied
  verbatim from the PRD — the source PDF's code block for these was cut
  off. They're referenced by the `oneof` fields in `RunnerMessage`/
  `ControlMessage` so something had to fill them in; double check these
  four message shapes against the original PRD document (or your team)
  before relying on them for anything beyond this demo.
- **Job dispatch is in-memory, single-process, and not wired to the
  workflow engine yet.** `scripts/demo_end_to_end.py` calls
  `registry.dispatch()` directly to prove the gRPC round trip works.
  Real dispatch — triggered by the workflow state machine transitioning
  to `ISSUING` — is Milestone 5.
- **No mTLS yet.** The PRD requires mTLS with custom X.509 pinning
  (Section 1.3) for Control Plane <-> Runner communication. This
  milestone uses `grpc.insecure_channel` / `add_insecure_port` — fine
  for localhost testing, not for anything beyond your laptop.
- **The 300-second `DISPATCHED_UNACKNOWLEDGED` buffer and 7-day
  idempotency store (Section 2.2) aren't implemented yet** — the
  registry currently just tracks "acknowledged or not" with no
  expiry/retry logic. That's worth a dedicated pass once the basic
  protocol is proven out.

## Setup

```bash
uv pip install -r requirements-m4.txt
```

## Generate the Python gRPC stubs

```bash
chmod +x generate_proto.sh
./generate_proto.sh
```

This creates `src/generated/runner_service_pb2.py`,
`runner_service_pb2_grpc.py`, and a `.pyi` stub file. These are
generated code — don't hand-edit them, just re-run the script after
changing the `.proto`.

## Run the end-to-end demo

```bash
python scripts/demo_end_to_end.py
```

Expected output: the runner connects, a job gets dispatched, the
runner "executes" it (simulated — no real CA/Vault calls), sends a
`JobResult` back, and the script prints:

```
RESULT: SUCCESS — job_id=job_... was dispatched and acknowledged
```

## Running server and runner as separate processes (closer to real topology)

Two terminals:

```bash
# Terminal 1
python -m src.control_plane.server

# Terminal 2
python -m src.runner.client
```

You'll see connection and heartbeat logs on both sides. There's no
job-dispatch trigger wired up in this mode yet (that needs the
workflow-engine integration from Milestone 5) — this mode is just for
confirming the connection and heartbeat loop hold up as two independent
processes.

## Next milestone

Milestone 5: wire the workflow state machine (Milestone 3) to actually
dispatch jobs over this gRPC protocol when a workflow transitions to
`ISSUING` — replacing the direct `registry.dispatch()` call in the demo
script with a real trigger from `/renew`.
