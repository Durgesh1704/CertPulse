# src/domain/workflow_state_machine.py
#
# Source: Technical PRD v1.1.0, Section 6 — Complete Workflow State Machine
# & Transition Matrix.
#
# This module is deliberately framework-free (no DB, no FastAPI) so it can
# be unit tested in isolation and reused by both the API layer and, later,
# the Celery workers that will actually drive certificate issuance.

from enum import Enum
from typing import Callable, NamedTuple


class WorkflowState(str, Enum):
    DISCOVERED = "DISCOVERED"
    AI_RESOLVING_OWNER = "AI_RESOLVING_OWNER"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    ISSUING = "ISSUING"
    DEPLOYING = "DEPLOYING"
    COMPLETED = "COMPLETED"
    FAILED_ROLLBACK = "FAILED_ROLLBACK"


class WorkflowEvent(str, Enum):
    EXPIRY_ALERT = "EXPIRY_ALERT"
    OWNER_RESOLVED = "OWNER_RESOLVED"
    OWNER_UNRESOLVED = "OWNER_UNRESOLVED"
    APPROVAL_GRANTED = "APPROVAL_GRANTED"
    CSR_SUBMITTED = "CSR_SUBMITTED"
    CERT_RECEIVED = "CERT_RECEIVED"
    STAGING_PASS = "STAGING_PASS"
    CAB_APPROVED = "CAB_APPROVED"
    PROD_PASS = "PROD_PASS"
    DEPLOY_FAIL = "DEPLOY_FAIL"
    OPERATOR_RESET = "OPERATOR_RESET"


class InvalidTransitionError(Exception):
    """Raised when there is no transition defined for (state, event)."""


class GuardConditionFailedError(Exception):
    """Raised when a transition exists but its guard condition rejects the context."""


class Transition(NamedTuple):
    guard: Callable[[dict], bool]
    guard_description: str
    next_state: WorkflowState


# --- Guard conditions -------------------------------------------------------
# Each guard receives the event `context` dict and returns True/False.
# Descriptions are kept human-readable so failures are debuggable without
# reading the guard's source.

def _guard_expiry_threshold(ctx: dict) -> bool:
    return ctx.get("days_until_expiry", 999) <= 30


def _guard_owner_resolved(ctx: dict) -> bool:
    return ctx.get("confidence_score", 0.0) >= 0.70 and ctx.get("idp_check") == "PASS"


def _guard_owner_unresolved(ctx: dict) -> bool:
    return ctx.get("confidence_score", 0.0) < 0.70 or ctx.get("idp_check") == "FAIL"


def _guard_approval_granted(ctx: dict) -> bool:
    return ctx.get("ticket_state") == "APPROVED"


def _guard_csr_submitted(ctx: dict) -> bool:
    return ctx.get("ca_response_code") == 200


def _guard_cert_received(ctx: dict) -> bool:
    return ctx.get("signature_validated") is True


def _guard_staging_pass(ctx: dict) -> bool:
    return ctx.get("healthcheck_status") == 200


def _guard_cab_approved(ctx: dict) -> bool:
    return ctx.get("servicenow_state") == "CAB_OK"


def _guard_prod_pass(ctx: dict) -> bool:
    return ctx.get("tls_handshake_ok_all_dcs") is True


def _guard_deploy_fail(ctx: dict) -> bool:
    return ctx.get("tls_handshake_error") is True or ctx.get("http_status", 200) >= 500


def _guard_operator_reset(ctx: dict) -> bool:
    return bool(ctx.get("secops_admin_token")) and bool(ctx.get("incident_id"))


# --- Transition matrix -------------------------------------------------------
# (current_state, event) -> Transition(guard, description, next_state)
# Directly mirrors the "Complete Transition Matrix" table in PRD Section 6.

TRANSITIONS: dict[tuple[WorkflowState, WorkflowEvent], Transition] = {
    (WorkflowState.DISCOVERED, WorkflowEvent.EXPIRY_ALERT): Transition(
        _guard_expiry_threshold, "valid_until <= 30 Days", WorkflowState.AI_RESOLVING_OWNER
    ),
    (WorkflowState.AI_RESOLVING_OWNER, WorkflowEvent.OWNER_RESOLVED): Transition(
        _guard_owner_resolved, "confidence >= 0.70 AND IdP_Check == PASS", WorkflowState.AWAITING_APPROVAL
    ),
    (WorkflowState.AI_RESOLVING_OWNER, WorkflowEvent.OWNER_UNRESOLVED): Transition(
        _guard_owner_unresolved, "confidence < 0.70 OR IdP_Check == FAIL", WorkflowState.AWAITING_APPROVAL
    ),
    (WorkflowState.AWAITING_APPROVAL, WorkflowEvent.APPROVAL_GRANTED): Transition(
        _guard_approval_granted, "Jira/SNOW state == APPROVED", WorkflowState.ISSUING
    ),
    (WorkflowState.ISSUING, WorkflowEvent.CSR_SUBMITTED): Transition(
        _guard_csr_submitted, "CA API response == 200 OK", WorkflowState.ISSUING
    ),
    (WorkflowState.ISSUING, WorkflowEvent.CERT_RECEIVED): Transition(
        _guard_cert_received, "Signature Validated", WorkflowState.DEPLOYING
    ),
    (WorkflowState.DEPLOYING, WorkflowEvent.STAGING_PASS): Transition(
        _guard_staging_pass, "Healthcheck == HTTP 200", WorkflowState.DEPLOYING
    ),
    (WorkflowState.DEPLOYING, WorkflowEvent.CAB_APPROVED): Transition(
        _guard_cab_approved, "ServiceNow state == CAB_OK", WorkflowState.DEPLOYING
    ),
    (WorkflowState.DEPLOYING, WorkflowEvent.PROD_PASS): Transition(
        _guard_prod_pass, "TLS Handshake OK on all DCs", WorkflowState.COMPLETED
    ),
    (WorkflowState.DEPLOYING, WorkflowEvent.DEPLOY_FAIL): Transition(
        _guard_deploy_fail, "TLS Handshake Error / 5xx", WorkflowState.FAILED_ROLLBACK
    ),
    (WorkflowState.FAILED_ROLLBACK, WorkflowEvent.OPERATOR_RESET): Transition(
        _guard_operator_reset, "Authorized SecOps Admin Token + Incident ID", WorkflowState.DISCOVERED
    ),
}


def transition(current_state: WorkflowState, event: WorkflowEvent, context: dict) -> WorkflowState:
    """
    Attempt to transition from current_state on event, given context.

    Raises:
        InvalidTransitionError: no (state, event) pair exists in the matrix.
        GuardConditionFailedError: the pair exists but the guard rejected the context.

    Returns:
        The next WorkflowState on success.
    """
    key = (current_state, event)
    entry = TRANSITIONS.get(key)
    if entry is None:
        raise InvalidTransitionError(
            f"No transition defined for state={current_state.value} event={event.value}"
        )
    if not entry.guard(context):
        raise GuardConditionFailedError(
            f"Guard failed for state={current_state.value} event={event.value}: "
            f"required '{entry.guard_description}', got context={context}"
        )
    return entry.next_state
