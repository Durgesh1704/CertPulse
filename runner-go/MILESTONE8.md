# Milestone 8 — Vault Integration + Zero-Knowledge Key Flow

Source: Technical PRD v1.1.0, Section 7.

## ⚠️ Testing status — read this first

Same pattern as Milestones 6 and 7: **I could not run any of this
against a live Vault server** — no network access in my environment.
What IS verified without Vault running:

- `certgen` — pure Go crypto, no external dependency. 6 unit tests
  cover RSA-2048 and ECDSA-P256 generation, SAN handling, fingerprint
  correctness, and a specific guard test confirming the private key
  never ends up inside the cert PEM string.

What's NOT verified: the actual `github.com/hashicorp/vault/api` calls
in `internal/vault/client.go`. The Vault Go SDK's `KVv2()` API shape is
one I'm reasonably confident about, but "reasonably confident" isn't
"tested" — expect possible adjustment here too.

## What's here

```
internal/certgen/certgen.go       Local RSA/ECDSA key generation + self-signed cert (CA simulation — see file header)
internal/certgen/certgen_test.go  6 unit tests, no network needed
internal/vault/client.go          Thin Vault KV v2 wrapper — this is the zero-knowledge enforcement point
internal/vault/client_test.go     Integration test, auto-skips if Vault isn't running
internal/client/client.go         UPDATED: executeJob now does real keygen + Vault write for ACTION_ISSUE_CERT
cmd/runner/main.go                UPDATED: wires in optional Vault client from VAULT_ADDR
go.mod                            UPDATED: adds hashicorp/vault/api
```

## Important scope limitations (flagged honestly)

- **No real CA integration.** PRD Section 7 submits the CSR to a real
  CA (Sectigo/ADCS/ACME) and gets a CA-signed cert back. This
  milestone self-signs locally instead (loudly flagged in
  `certgen.go`'s header) — that's a separate, substantial piece of
  future work (CA account credentials, domain validation, rate
  limits), not a small gap.
- **CSR generation and cert issuance aren't properly separated yet.**
  The PRD models these as two distinct job types
  (`ACTION_GENERATE_CSR` then `ACTION_ISSUE_CERT`, chained). This
  milestone collapses them into one step inside `executeIssueCert` for
  simplicity. It also means `IssueCertPayload` doesn't actually carry
  a `common_name`/SAN list (that field lives on `GenerateCsrPayload` in
  the proto) — this build uses `ca_credentials_vault_path` as a
  stand-in identifier, which is a real gap, not a clean design choice.
  Properly chaining `GENERATE_CSR -> ISSUE_CERT` as the PRD intends is
  good follow-up work.
- **Vault auth is a dev root token**, not a real auth method
  (AppRole/Kubernetes/etc.) — fine for local testing, explicitly not
  fine for production (flagged in `vault/client.go`).
- **What IS solid:** the private key genuinely never gets assigned to
  any field that goes into a `RunnerMessage`/`JobResult` sent over
  gRPC — trace through `executeIssueCert` and you'll see
  `certResult.PrivateKeyPEM` only ever gets passed to
  `VaultClient.WriteSecret`, never to anything in the returned
  `*pb.JobResult`. That's the actual zero-knowledge guarantee, and
  it's real regardless of the CA-simulation and CSR-separation gaps
  above.

## Setup

**1. Start a local dev Vault server** (separate terminal, leave it running):
```bash
vault server -dev
```
This prints a `Root Token` and confirms the listener address (normally
`http://127.0.0.1:8200`). Copy the root token — you'll need it next.

**2. In your working terminal, export the Vault environment variables:**
```bash
export VAULT_ADDR='http://127.0.0.1:8200'
export VAULT_TOKEN='<the root token from step 1>'
```
(As with the Gemini key earlier — don't paste the actual token value
into chat. Just tell me you've set it.)

**3. Merge the files:**
```bash
cp -r ~/Downloads/certpulse-m8/* ~/Desktop/Project/runner-go/
cd ~/Desktop/Project/runner-go
```

**4. Fetch the new dependency:**
```bash
go mod tidy
```

## Run the certgen tests FIRST (no Vault needed)

```bash
go test ./internal/certgen/... -v
```

6 tests — this is the part almost certain to just work, same pattern
as Milestone 6's offlinequeue tests.

## Run the Vault integration test (needs step 1-2 done)

```bash
go test ./internal/vault/... -v
```

If `VAULT_ADDR`/`VAULT_TOKEN` aren't set, this test skips itself
cleanly rather than failing — that's expected, not a bug, if you
haven't started Vault yet.

## Full end-to-end test

**Terminal 1** — Vault (from setup step 1, should already be running)

**Terminal 2** — Control plane:
```bash
cd ~/Desktop/Project
uvicorn src.api.main:app --reload
```

**Terminal 3** — Go runner, now Vault-aware:
```bash
cd ~/Desktop/Project/runner-go
go run ./cmd/runner
```
Look for `[runner] vault client configured for http://127.0.0.1:8200`
in the startup logs — if you instead see the "VAULT_ADDR not set"
warning, double check step 2 was run in the same terminal you're
`go run`-ing from.

**Terminal 4** — drive a renewal (same pattern as Milestones 5/6):
```bash
# ingest + bump to AWAITING_APPROVAL + /renew, same as before —
# use a fresh unique fake PEM
```

**What to check:**
- Terminal 3 (runner) should show:
  ```
  [runner] private key + cert chain written to vault path=... (private key NOT sent over gRPC)
  ```
- Confirm the secret actually landed in Vault:
  ```bash
  vault kv get secret/<the vault path from the log line above>
  ```
  You should see `cert_pem`, `private_key_pem`, and `issuer_chain_pem`
  fields.
- **The interesting check:** the `/renew` HTTP response and the
  `JobResult` gRPC message should contain `cert_pem` and
  `fingerprint_sha256` but there should be no `private_key_pem` or
  `PRIVATE KEY` string anywhere in the curl response or in
  Terminal 2's server logs. That's the zero-knowledge guarantee holding
  in practice, not just in the code's structure.

## Next milestone

Milestone 9: rate limiting, staggered rollout, and rollback mechanics
(PRD Section 8) — or closing the CSR/issuance job-separation gap flagged
above, or finally wiring the offline queue into the runner's send path
(the one open item from Milestone 6 that's been carried forward twice
now).
