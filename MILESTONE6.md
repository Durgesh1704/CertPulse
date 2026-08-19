# Milestone 6 — Go Hybrid Runner + Offline Queue

Source: Technical PRD v1.1.0, Sections 1.1, 1.2, and 2.

## ⚠️ Testing status — read this first

Unlike Milestones 1–5, **I could not compile or run any of this Go code
myself** — my environment has no Go toolchain and no network access to
fetch Go modules. Everything here is written carefully against
standard Go/gRPC patterns, but Go is strict about types and imports in
ways that are easy to get subtly wrong without a compiler checking you.
**Treat this milestone as a first draft that needs your build to find
the bugs, not as pre-verified code** the way Milestones 1–5 were before
I handed them to you. Expect at least one round of fixing compile
errors together.

## What's here

```
proto/runner_service.proto           Same protocol as Milestones 4/5, Go-targeted
generate_proto.sh                    Compiles .proto -> Go stubs (installs protoc plugins if missing)
go.mod                                Module + dependencies
internal/offlinequeue/queue.go       In-memory ring buffer + encrypted SQLite spillover (PRD 1.2)
internal/offlinequeue/queue_test.go  Unit tests for the queue — run these FIRST, no gRPC needed
internal/client/client.go            Go port of the Python runner client (PRD Section 2)
cmd/runner/main.go                   Runner binary entrypoint
```

## Important scope limitations (by design, flagged honestly)

- **The offline queue is built and unit-tested on its own, but NOT yet
  wired into the runner client.** `client.go` still talks directly over
  gRPC with no fallback — if the connection drops, messages are lost,
  not queued. Wiring `offlinequeue.Queue` into `client.go`'s send paths
  (buffer on failure, drain and resend on reconnect, honor the 300s
  `DISPATCHED_UNACKNOWLEDGED` window from PRD Section 2.2) is real
  remaining work, not a rounding error.
- **Encryption key derivation is dev-mode only.** The PRD requires a
  TPM 2.0 or OS-secret-store-derived key (Section 1.2). This build
  generates and persists a plain secret file instead (flagged loudly in
  `queue.go`'s doc comment). Do not treat this as production-ready
  encryption — the mechanism (AES-256-GCM via HKDF-SHA256) matches the
  PRD, but the key source does not yet.
- **No mTLS** — same gap as Milestone 4's Python version.
- **No real CA/Vault calls** — `executeJob` still simulates success
  after a sleep, same as the Python prototype.
- **Production spool path** (`/var/lib/certpulse-runner/spool.db`)
  isn't writable by a normal user account. Local dev defaults to
  `~/.certpulse-runner/spool.db` instead (override with
  `CERTPULSE_SPOOL_PATH`).

## Setup

**1. Generate the protobuf stubs:**
```bash
cd runner-go
chmod +x generate_proto.sh
./generate_proto.sh
```
This installs `protoc-gen-go` and `protoc-gen-go-grpc` via `go install`
if you don't already have them (needs network access — should be fine).

**2. Fetch Go module dependencies:**
```bash
go mod tidy
```
This will likely pull in a few transitive dependencies beyond what's
listed in `go.mod` — that's normal.

## Test the offline queue FIRST (no gRPC server needed)

```bash
go test ./internal/offlinequeue/... -v
```

Four tests:
- Basic enqueue/drain through the in-memory path
- Disk spillover actually encrypts (checks the raw DB row isn't plaintext)
- Audit-priority events survive eviction that discovery events wouldn't
- The machine secret persists across reopening the queue (same key
  every time, not regenerated)

**This is the part most likely to just work** — it's pure Go with no
network dependency once `go mod tidy` succeeds. If something's broken
here, paste the compiler error or test failure and we'll fix it
together.

## Test the runner client against your existing Python control plane

Your Milestone 5 setup (`uvicorn` running the FastAPI + gRPC server)
should still work as the control plane — the Go runner speaks the same
protocol.

**Terminal 1** (if not already running):
```bash
cd ~/Desktop/Project
uvicorn src.api.main:app --reload
```

**Terminal 2 — the new Go runner:**
```bash
cd ~/Desktop/Project/runner-go
go run ./cmd/runner
```

You should see the same `[server] runner connected: runner-...` log in
Terminal 1 that you saw with the Python runner — except now the
`runner_id` will look like `runner-<8 hex chars>` from the Go build
instead of the Python one's UUID-based ID.

Once connected, re-run the `/renew` curl test from Milestone 5 — the
Go runner should pick up the dispatched job and report back, exactly
like the Python one did.

## Next milestone

Wire `offlinequeue.Queue` into `client.go` so a dropped connection
actually buffers instead of losing messages — this is the natural
next step before Milestone 7 (AI ownership resolution), which is a
good moment to pause the runner work and switch to the highest-risk
part of the system while the rest is stable.
