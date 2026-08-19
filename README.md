# CertPulse AI / CertFlow Enterprise — Milestone 1

Foundation: PostgreSQL schema + Row-Level Security (RLS) + PgBouncer
transaction-scoped tenant isolation (Technical PRD v1.1.0, Section 3).

## Prerequisites (already set up on this machine)

- PostgreSQL 15 running on `localhost:5432`, database `certpulse_dev`
- PgBouncer running on `localhost:6432` in `pool_mode = transaction`

## Setup

1. Create a Python virtual environment and install dependencies:

   ```bash
   uv venv
   source .venv/bin/activate
   uv pip install -r requirements.txt
   ```

2. Apply the schema directly to Postgres (not through PgBouncer — DDL
   should bypass the pooler):

   ```bash
   psql -h 127.0.0.1 -p 5432 certpulse_dev -f db/schema.sql
   ```

3. Run the RLS integration tests (these connect through PgBouncer on
   port 6432, exactly as the real application will):

   ```bash
   pytest tests/integration/test_tenant_rls.py -v
   ```

   Both tests must pass — they are the Milestone 1 acceptance gate from
   the PRD's "Definition of Done" checklist (Section 9):

   - `test_rls_blocks_cross_tenant_read` — Tenant B can never see Tenant A's certificates.
   - `test_rls_blocks_query_without_tenant_context` — queries without a tenant context return zero rows.

## What's here

```
db/schema.sql                                    Tables + RLS policies
src/infrastructure/persistence/models.py          SQLAlchemy ORM models
src/infrastructure/persistence/tenant_transaction.py   SET LOCAL tenant scope
tests/integration/test_tenant_rls.py              RLS acceptance tests
```

## Next milestone

Once these tests pass, Milestone 2 is the Control Plane REST API
skeleton (PRD Section 4) — basic CRUD over these tables, no AI or
workflow engine yet.
