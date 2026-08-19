# src/api/v1/certificates.py
#
# Source: Technical PRD v1.1.0, Section 4.1 — Ingest Certificate Discovery Alert

import hashlib
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.api.deps import get_db, get_tenant_id
from src.api.schemas import CertificateIngestRequest, CertificateIngestResponse
from src.infrastructure.persistence.models import CertificateModel, WorkflowExecution
from src.infrastructure.persistence.tenant_transaction import tenant_transaction_scope

router = APIRouter(prefix="/api/v1/certificates", tags=["certificates"])


@router.post("/ingest", response_model=CertificateIngestResponse, status_code=202)
def ingest_certificate(
    payload: CertificateIngestRequest,
    tenant_id: str = Depends(get_tenant_id),
    db: Session = Depends(get_db),
):
    fingerprint = hashlib.sha256(payload.pem_encoded_cert.encode()).hexdigest()

    with tenant_transaction_scope(db, tenant_id):
        cert = CertificateModel(
            tenant_id=tenant_id,
            common_name=payload.common_name,
            fingerprint_sha256=fingerprint,
            serial_number="UNKNOWN",  # real cert parsing lands in a later milestone
            issuer_name="UNKNOWN",
            valid_from=datetime.now(timezone.utc),
            valid_until=datetime.now(timezone.utc) + timedelta(days=90),
            status="DISCOVERED",
            discovery_source=payload.discovery_source,
            raw_pem=payload.pem_encoded_cert,
            metadata_json={
                "port": payload.port,
                "ip_address": payload.ip_address,
                "environment": payload.environment,
                "alert_metadata": payload.alert_metadata.model_dump() if payload.alert_metadata else None,
            },
        )
        db.add(cert)
        db.flush()  # populate cert.id before creating the workflow row

        workflow = WorkflowExecution(
            tenant_id=tenant_id,
            certificate_id=cert.id,
            current_state="AI_RESOLVING_OWNER",
        )
        db.add(workflow)
        db.flush()

        cert_id = str(cert.id)
        workflow_id = str(workflow.id)

    return CertificateIngestResponse(
        status="ACCEPTED",
        certificate_id=cert_id,
        fingerprint_sha256=fingerprint,
        workflow_execution_id=workflow_id,
        current_state="AI_RESOLVING_OWNER",
        message="Certificate ingested successfully. AI Ownership resolution triggered.",
    )
