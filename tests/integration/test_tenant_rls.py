# tests/integration/test_tenant_rls.py
#
# Source: Technical PRD v1.1.0, Section 3.3 (adapted: creates real tenant
# rows first, since certificates.tenant_id has a FK constraint against
# tenants.id).

import uuid
from sqlalchemy import text
from sqlalchemy.orm import Session

from src.infrastructure.persistence.models import CertificateModel, Tenant
from src.infrastructure.persistence.tenant_transaction import tenant_transaction_scope


def _create_tenant(session: Session, tenant_id: str, slug: str):
    session.execute(
        text("INSERT INTO tenants (id, name, slug) VALUES (:id, :name, :slug)"),
        {"id": tenant_id, "name": slug, "slug": slug},
    )
    session.commit()


def test_rls_blocks_cross_tenant_read(db_session: Session):
    tenant_a = str(uuid.uuid4())
    tenant_b = str(uuid.uuid4())

    _create_tenant(db_session, tenant_a, f"tenant-a-{tenant_a[:8]}")
    _create_tenant(db_session, tenant_b, f"tenant-b-{tenant_b[:8]}")

    with tenant_transaction_scope(db_session, tenant_a):
        cert_a = CertificateModel(
            tenant_id=tenant_a,
            common_name="app.tenant-a.com",
            fingerprint_sha256="fp_tenant_a_12345",
            raw_pem="CERT_A_PEM",
            issuer_name="Sectigo",
            serial_number="1001",
            valid_from="2026-01-01",
            valid_until="2026-12-31",
            discovery_source="ACTIVE_SCAN",
        )
        db_session.add(cert_a)

    with tenant_transaction_scope(db_session, tenant_b):
        results = db_session.query(CertificateModel).filter(
            CertificateModel.common_name == "app.tenant-a.com"
        ).all()
        assert len(results) == 0, "CRITICAL: Cross-tenant data leak detected!"


def test_rls_blocks_query_without_tenant_context(db_session: Session):
    db_session.begin()
    db_session.execute(text("SET LOCAL app.current_tenant_id = '';"))
    results = db_session.query(CertificateModel).all()
    db_session.rollback()

    assert len(results) == 0, "CRITICAL: RLS failed to block unauthenticated query!"
