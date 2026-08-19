# src/infrastructure/persistence/models.py
#
# SQLAlchemy ORM models matching db/schema.sql (PRD Section 3).
# Kept intentionally thin for Milestone 1 — just enough to exercise RLS.

import uuid
from sqlalchemy import (
    Column,
    String,
    Integer,
    Text,
    ForeignKey,
    ARRAY,
    JSON,
    TIMESTAMP,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class Tenant(Base):
    __tablename__ = "tenants"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False)
    slug = Column(String(100), unique=True, nullable=False)
    plan_tier = Column(String(50), nullable=False, default="ENTERPRISE")
    max_managed_certs = Column(Integer, nullable=False, default=500)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at = Column(TIMESTAMP(timezone=True), server_default=func.now())


class Runner(Base):
    __tablename__ = "runners"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    runner_name = Column(String(255), nullable=False)
    public_key_fingerprint = Column(String(64), nullable=False)
    status = Column(String(50), nullable=False, default="OFFLINE")
    ip_address = Column(String(45))
    last_heartbeat_at = Column(TIMESTAMP(timezone=True))
    version = Column(String(32))
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())


class CertificateModel(Base):
    __tablename__ = "certificates"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    common_name = Column(String(255), nullable=False)
    san_domains = Column(ARRAY(String), nullable=False, default=list)
    fingerprint_sha256 = Column(String(64), nullable=False)
    serial_number = Column(String(128), nullable=False)
    issuer_name = Column(String(255), nullable=False)
    key_algorithm = Column(String(32), nullable=False, default="RSA-2048")
    valid_from = Column(TIMESTAMP(timezone=True), nullable=False)
    valid_until = Column(TIMESTAMP(timezone=True), nullable=False)
    status = Column(String(50), nullable=False, default="DISCOVERED")
    app_owner_email = Column(String(255))
    app_owner_team = Column(String(255))
    discovery_source = Column(String(100), nullable=False)
    raw_pem = Column(Text, nullable=False)
    metadata_json = Column("metadata", JSON, default=dict)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at = Column(TIMESTAMP(timezone=True), server_default=func.now())


class WorkflowExecution(Base):
    __tablename__ = "workflow_executions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    certificate_id = Column(UUID(as_uuid=True), ForeignKey("certificates.id", ondelete="CASCADE"), nullable=False)
    current_state = Column(String(64), nullable=False)
    jira_issue_key = Column(String(64))
    servicenow_ticket_id = Column(String(64))
    retry_count = Column(Integer, nullable=False, default=0)
    context_data = Column(JSON, default=dict)
    error_details = Column(JSON)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
