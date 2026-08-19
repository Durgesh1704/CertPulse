# src/api/schemas.py
#
# Request/response models for the Milestone 2 REST API skeleton.
# Source: Technical PRD v1.1.0, Section 4.

from typing import Optional
from pydantic import BaseModel, Field


class AlertMetadata(BaseModel):
    grafana_alert_id: Optional[str] = None
    days_remaining: Optional[int] = None


class CertificateIngestRequest(BaseModel):
    discovery_source: str
    common_name: str
    port: Optional[int] = None
    ip_address: Optional[str] = None
    pem_encoded_cert: str
    environment: Optional[str] = None
    alert_metadata: Optional[AlertMetadata] = None


class CertificateIngestResponse(BaseModel):
    status: str
    certificate_id: str
    fingerprint_sha256: str
    workflow_execution_id: str
    current_state: str
    message: str


class DeploymentTarget(BaseModel):
    target_type: str
    host: str
    ssh_user: Optional[str] = None
    cert_path: Optional[str] = None
    key_path: Optional[str] = None
    reload_command: Optional[str] = None


class WorkflowRenewRequest(BaseModel):
    target_ca: str
    target_vault: Optional[str] = None
    vault_secret_path: Optional[str] = None
    deployment_targets: list[DeploymentTarget] = Field(default_factory=list)
    override_approvals: bool = False


class WorkflowRenewResponse(BaseModel):
    workflow_execution_id: str
    previous_state: str
    new_state: str
    dispatched_job_id: Optional[str] = None
    assigned_runner_id: Optional[str] = None
