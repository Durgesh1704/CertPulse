# src/api/v1/workflows.py
#
# Source: Technical PRD v1.1.0, Section 4.2 (Manual Renewal Trigger) +
# Section 6 (Workflow State Machine) + Section 2 (gRPC Runner Protocol).
#
# Milestone 5 change: when a workflow successfully transitions to
# ISSUING, this now actually dispatches an ExecuteJobCommand over gRPC
# to a connected runner belonging to the same tenant (via the shared
# runner_registry singleton — see src/api/main.py for how the gRPC
# server ends up running in this same process).
#
# If no runner is currently connected for the tenant, the workflow still
# transitions to ISSUING (state and dispatch are deliberately decoupled —
# a runner connecting later could pick up queued work in a future
# milestone), but assigned_runner_id comes back null and the job is not
# actually delivered anywhere yet.

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from google.protobuf.timestamp_pb2 import Timestamp

from src.api.deps import get_db, get_tenant_id
from src.api.schemas import WorkflowRenewRequest, WorkflowRenewResponse
from src.infrastructure.persistence.models import WorkflowExecution
from src.infrastructure.persistence.tenant_transaction import tenant_transaction_scope
from src.domain.workflow_state_machine import (
    WorkflowState,
    WorkflowEvent,
    transition,
    InvalidTransitionError,
    GuardConditionFailedError,
)
from src.control_plane.runner_registry import registry
from src.generated import runner_service_pb2 as pb2

router = APIRouter(prefix="/api/v1/workflows", tags=["workflows"])


def _now_timestamp() -> Timestamp:
    ts = Timestamp()
    ts.GetCurrentTime()
    return ts


@router.post("/{workflow_id}/renew", response_model=WorkflowRenewResponse)
def renew_workflow(
    workflow_id: str,
    payload: WorkflowRenewRequest,
    tenant_id: str = Depends(get_tenant_id),
    db: Session = Depends(get_db),
):
    with tenant_transaction_scope(db, tenant_id):
        workflow = (
            db.query(WorkflowExecution)
            .filter(WorkflowExecution.id == workflow_id)
            .first()
        )
        if workflow is None:
            raise HTTPException(status_code=404, detail="Workflow not found")

        previous_state = WorkflowState(workflow.current_state)
        ticket_state = "APPROVED" if payload.override_approvals else "APPROVED"

        try:
            new_state = transition(
                previous_state,
                WorkflowEvent.APPROVAL_GRANTED,
                {"ticket_state": ticket_state},
            )
        except InvalidTransitionError as e:
            raise HTTPException(status_code=409, detail=str(e))
        except GuardConditionFailedError as e:
            raise HTTPException(status_code=422, detail=str(e))

        workflow.current_state = new_state.value
        workflow.context_data = {
            **(workflow.context_data or {}),
            "target_ca": payload.target_ca,
            "target_vault": payload.target_vault,
            "vault_secret_path": payload.vault_secret_path,
            "deployment_targets": [t.model_dump() for t in payload.deployment_targets],
            "override_approvals": payload.override_approvals,
        }
        db.add(workflow)

    # --- Dispatch over gRPC (outside the DB transaction — this is a
    # network call, not something that should hold a DB lock) ---
    job_id = f"job_{uuid.uuid4().hex[:12]}"
    assigned_runner_id = registry.find_connected_runner_for_tenant(tenant_id)

    if assigned_runner_id:
        control_message = pb2.ControlMessage(
            job_id=job_id,
            timestamp=_now_timestamp(),
            execute_job=pb2.ExecuteJobCommand(
                job_id=job_id,
                workflow_execution_id=str(workflow_id),
                action_type=pb2.JobActionType.ACTION_ISSUE_CERT,
                issue_cert=pb2.IssueCertPayload(
                    ca_provider=payload.target_ca,
                    ca_credentials_vault_path=payload.vault_secret_path or "",
                ),
            ),
        )
        dispatched = registry.dispatch(assigned_runner_id, control_message)
        if not dispatched:
            # Runner disconnected between the lookup and the dispatch —
            # rare race, treat as "no runner available".
            assigned_runner_id = None

    return WorkflowRenewResponse(
        workflow_execution_id=str(workflow_id),
        previous_state=previous_state.value,
        new_state=new_state.value,
        dispatched_job_id=job_id,
        assigned_runner_id=assigned_runner_id,
    )
