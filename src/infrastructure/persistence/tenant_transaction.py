# src/infrastructure/persistence/tenant_transaction.py
#
# Guarantees PgBouncer transaction-mode safe tenant isolation via SET LOCAL.
# Source: Technical PRD v1.1.0, Section 3.2

from contextlib import contextmanager
from sqlalchemy import text
from sqlalchemy.orm import Session
import uuid


@contextmanager
def tenant_transaction_scope(session: Session, tenant_id: str):
    """
    Guarantees PgBouncer transaction-mode safe tenant isolation via SET LOCAL.
    """
    if not tenant_id:
        raise ValueError("Tenant ID context is required for database access.")

    validated_tenant_id = str(uuid.UUID(tenant_id))

    session.begin()
    try:
        session.execute(
            text(f"SET LOCAL app.current_tenant_id = '{validated_tenant_id}';")
        )
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
