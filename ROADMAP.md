# CertPulse AI / CertFlow Enterprise — Roadmap & Status

Last updated: after Milestone 8, path-to-pilot-customer milestones added.
Source PRD: Technical PRD v1.1.0 ("Approved for Engineering Implementation").

This doc tracks what's actually built and verified vs. what's still a
gap. "Verified" means tested live against a running instance of the
real thing (not just "the code looks right") — see each milestone's
own `MILESTONEN.md` for the detailed test transcript.

---

## Status at a glance — foundation (built)

| # | Milestone | Status | Verified how |
|---|-----------|--------|---------------|
| 1 | DB schema + RLS tenant isolation | ✅ Done | pytest, against non-superuser role |
| 2 | Control Plane REST API (`/ingest`, `/renew`) | ✅ Done | Live curl, cross-tenant 404 confirmed |
| 3 | Workflow state machine | ✅ Done | 20/20 unit tests + live 409s on invalid transitions |
| 4 | gRPC runner protocol (Python) | ✅ Done | End-to-end demo script |
| 5 | Engine ↔ Runner integration | ✅ Done | Live 3-terminal test, DB-confirmed auto-advance |
| 6 | Go runner + offline queue | ✅ Done* | 4/4 queue unit tests; Go runner proven live |
| 7 | AI ownership resolution (Gemini) | ✅ Done | Live: correct extraction, correct fallback, injection attempt resisted |
| 8 | Vault / zero-knowledge key flow | ✅ Done* | Verified by reading raw bytes out of Vault directly |

\* "Done" with known follow-up gaps — see below.

---

## Status at a glance — path to first pilot customer (not started)

These are the milestones between "working prototype" and "something a
real customer could safely use." Ordered by dependency, not just
priority — each roughly builds on the one before it.

| # | Milestone | Why it's required | Depends on |
|---|-----------|--------------------|------------|
| 9 | Split CSR generation from cert issuance into two proper job types | Untangles the collapsed Milestone 8 shortcut; real CAs need this shape | M8 |
| 10 | Real CA integration (Let's Encrypt / ACME first) | Certificates must be real, not self-signed | M9 |
| 11 | mTLS between Control Plane and Runner | Can't run against a real customer network unencrypted | M4 (revisit) |
| 12 | Real authentication (API keys / JWT per tenant) | Currently anyone can claim to be any tenant | M2 (revisit) |
| 13 | Installable Runner package (Docker image + setup guide) | A customer's IT team needs to actually run this themselves | M6, M8 |
| 14 | Basic approval notifications (email at minimum) | HITL Gate 1 currently notifies no one | M7 |

### Should-fix, not launch-blocking for a small/aware pilot

- Wire the offline queue into the Go runner's actual send path (open since M6)
- Add a failed-issuance transition to the state machine (only `DEPLOYING→FAILED_ROLLBACK` exists today — open since M5)
- Real IdP integration (Okta/Entra) instead of the current stub (M7)
- Real Jira/Confluence integration instead of manually-supplied context (M7)
- Real ticket creation for HITL Gate 1, not just a state transition

### Not code — needed before a customer can onboard at all

- Signup/onboarding flow (tenant creation is currently manual SQL)
- Production hosting (currently runs on a laptop)
- Basic monitoring/alerting for yourself
- Terms of service, pricing, billing

---

## Milestone 9 — Split CSR generation from cert issuance

**Goal:** match the PRD's two-job-type model
(`ACTION_GENERATE_CSR` → `ACTION_ISSUE_CERT`) instead of the collapsed
single step from Milestone 8.

**Why first:** real CA integration (Milestone 10) is much cleaner to
build on top of this than to build alongside untangling it at the same
time.

**Rough scope:**
- Control plane dispatches `ACTION_GENERATE_CSR` first; runner
  generates the keypair + CSR locally (private key → Vault immediately,
  same as today), returns only the CSR (public) via `JobResult`
- Control plane stores the CSR, then dispatches `ACTION_ISSUE_CERT`
  separately with the CSR attached
- Runner (for now) still self-signs in the issuance step — CA
  integration is Milestone 10, this milestone is just about the job
  shape being correct
- State machine may need an intermediate state/event for
  "CSR generated, awaiting issuance" — check against PRD Section 6

## Milestone 10 — Real CA integration (Let's Encrypt / ACME)

**Goal:** the `ACTION_ISSUE_CERT` step from Milestone 9 talks to a real
CA instead of self-signing.

**Why Let's Encrypt first:** free, fully automated (ACME protocol),
well-documented Go libraries exist. Sectigo/DigiCert (what the PRD
assumes for enterprise) can come later — those need paid accounts and
manual account setup, more friction to prototype against.

**Rough scope:**
- Runner uses an ACME client library to submit the CSR from Milestone 9
- Handle domain validation (Let's Encrypt requires proving you control
  the domain — HTTP-01 or DNS-01 challenge)
- Handle real CA error cases (rate limits, validation failures) —
  the PRD's Section 8 rate-limiting/backoff logic becomes relevant here
- Real signed cert + chain gets stored in Vault (same pattern as M8)

## Milestone 11 — mTLS between Control Plane and Runner

**Goal:** replace `insecure.NewCredentials()` with real mutual TLS.

**Rough scope:**
- Generate/manage certs for the Control Plane and each Runner (a bit
  of a bootstrapping puzzle — likely a private internal CA just for
  this, separate from customer certs)
- Update both the Python gRPC server and Go client to use TLS creds
- Custom X.509 pinning per the PRD (Section 1.3)

## Milestone 12 — Real authentication

**Goal:** replace the placeholder `X-Tenant-Id` header with real
per-tenant credentials.

**Rough scope:**
- API key or JWT issuance per tenant
- Middleware/dependency in FastAPI to validate and extract tenant
  identity from the real credential instead of trusting a raw header
- Update all existing endpoints to use it

## Milestone 13 — Installable Runner package

**Goal:** a customer's IT team can actually install and run this
without you on the call.

**Rough scope:**
- Dockerize the Go runner (distroless image per PRD Section 1.1)
- Config via environment variables / a simple config file (tenant ID,
  control plane address, Vault address — no more hardcoded defaults)
- A short setup doc a customer could follow independently

## Milestone 14 — Basic approval notifications

**Goal:** HITL Gate 1 actually notifies a human.

**Rough scope:**
- Simplest version: send an email when a workflow hits
  `AWAITING_APPROVAL`
- Later: real Jira/ServiceNow ticket creation (PRD's actual design) —
  can be a follow-up past this milestone

---

## Environment reference

- PostgreSQL 15 (port 5432, db `certpulse_dev`) + PgBouncer (port
  6432, transaction pooling) via Homebrew
- Python venv managed by `uv`, FastAPI + gRPC server in one process
  (`src/api/main.py`)
- Go 1.26.5, runner in `runner-go/`
- Gemini API (`google-genai` SDK) for AI ownership resolution
- HashiCorp Vault (`vault server -dev` for local testing — remember
  dev mode is in-memory and wipes on restart)
- Project root: `~/Desktop/Project`, git-tracked, Graphify-indexed
