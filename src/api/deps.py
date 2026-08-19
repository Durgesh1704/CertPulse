# src/api/deps.py
#
# Shared FastAPI dependencies: a per-request DB session, and tenant
# context extraction.
#
# NOTE ON AUTH (Milestone 2 scope): The PRD specifies Bearer JWT / API Key
# authentication (Section 4.1), which is NOT implemented yet — that's a
# later milestone. For now, the tenant is taken directly from an
# `X-Tenant-Id` header so we can exercise the tenant-isolated persistence
# layer end-to-end via curl. Every request MUST still go through
# tenant_transaction_scope, so RLS is enforced even with this placeholder
# auth.

import os
from fastapi import Header, HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+psycopg2://certpulse_app@127.0.0.1:6432/certpulse_dev",
)

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_tenant_id(x_tenant_id: str = Header(..., alias="X-Tenant-Id")) -> str:
    """
    Placeholder tenant extraction. Replace with JWT/API-key derived tenant
    context once auth is implemented.
    """
    if not x_tenant_id:
        raise HTTPException(status_code=401, detail="X-Tenant-Id header is required")
    return x_tenant_id
