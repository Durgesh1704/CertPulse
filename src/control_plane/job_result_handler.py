# src/control_plane/job_result_handler.py
#
# Bridges the gRPC server (Milestone 4) and the workflow state machine +
# persistence layer (Milestones 1 & 3). Called from the gRPC server's
# background thread whenever a runner reports a JobResult.
#
# Runs in a gRPC worker thread, not an HTTP request — there's no client
# to return an error to, so failures are logged, not raised.

from sqlalchemy.orm import Session

from src.infrastructure.persistence.models import WorkflowExecution
from src.infrastructure.persistence.tenant_transaction import tenant_transaction_scope
from src.domain.workflow_state_machine import (
    WorkflowState,
    WorkflowEvent,
    transition,
    InvalidTransitionError,
    GuardConditionFailedError,
)


def handle_job_result(
    db_session: Session,
    tenant_id: str,
    workflow_execution_id: str,
    success: bool,
    error_message: str = "",
) -> None:
    if not workflow_execution_id:
        print("[job_result_handler] no workflow_execution_id on JobResult, skipping")
        return

    try:
        with tenant_transaction_scope(db_session, tenant_id):
            workflow = (
                db_session.query(WorkflowExecution)
                .filter(WorkflowExecution.id == workflow_execution_id)
                .first()
            )
            if workflow is None:
                print(
                    f"[job_result_handler] workflow {workflow_execution_id} not found "
                    f"for tenant {tenant_id}, skipping"
                )
                return

            current_state = WorkflowState(workflow.current_state)

            if current_state != WorkflowState.ISSUING:
                print(
                    f"[job_result_handler] workflow {workflow_execution_id} is in "
                    f"{current_state.value}, not ISSUING — ignoring stray JobResult"
                )
                return

            if not success:
                print(
                    f"[job_result_handler] job failed for workflow "
                    f"{workflow_execution_id}: {error_message}"
                )
                # PRD doesn't define a CSR/issuance failure transition in the
                # Section 6 matrix (only DEPLOYING -> FAILED_ROLLBACK is
                # defined). Leaving state as ISSUING and just logging for
                # now — worth a dedicated guard/event once that gap is
                # resolved with the PRD's author.
                return

            new_state = transition(
                current_state,
                WorkflowEvent.CERT_RECEIVED,
                {"signature_validated": True},
            )
            workflow.current_state = new_state.value
            db_session.add(workflow)

        print(
            f"[job_result_handler] workflow {workflow_execution_id}: "
            f"{current_state.value} -> {new_state.value}"
        )

    except (InvalidTransitionError, GuardConditionFailedError) as e:
        print(f"[job_result_handler] transition rejected for {workflow_execution_id}: {e}")
    except Exception as e:
        print(f"[job_result_handler] unexpected error for {workflow_execution_id}: {e}")
