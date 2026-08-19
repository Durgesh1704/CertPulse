# tests/unit/test_workflow_state_machine.py
#
# Covers every row of the PRD Section 6 transition matrix, both the
# success path (guard passes) and the rejection path (guard fails), plus
# invalid (state, event) combinations that shouldn't exist at all.

import pytest

from src.domain.workflow_state_machine import (
    WorkflowState,
    WorkflowEvent,
    transition,
    InvalidTransitionError,
    GuardConditionFailedError,
)


# --- Happy path: every transition in the matrix, in order ------------------

def test_discovered_to_ai_resolving_owner_on_expiry():
    result = transition(
        WorkflowState.DISCOVERED,
        WorkflowEvent.EXPIRY_ALERT,
        {"days_until_expiry": 14},
    )
    assert result == WorkflowState.AI_RESOLVING_OWNER


def test_ai_resolving_owner_to_awaiting_approval_when_resolved():
    result = transition(
        WorkflowState.AI_RESOLVING_OWNER,
        WorkflowEvent.OWNER_RESOLVED,
        {"confidence_score": 0.95, "idp_check": "PASS"},
    )
    assert result == WorkflowState.AWAITING_APPROVAL


def test_ai_resolving_owner_to_awaiting_approval_when_unresolved():
    result = transition(
        WorkflowState.AI_RESOLVING_OWNER,
        WorkflowEvent.OWNER_UNRESOLVED,
        {"confidence_score": 0.40, "idp_check": "PASS"},
    )
    assert result == WorkflowState.AWAITING_APPROVAL


def test_awaiting_approval_to_issuing_when_ticket_approved():
    result = transition(
        WorkflowState.AWAITING_APPROVAL,
        WorkflowEvent.APPROVAL_GRANTED,
        {"ticket_state": "APPROVED"},
    )
    assert result == WorkflowState.ISSUING


def test_issuing_stays_issuing_on_csr_submitted():
    result = transition(
        WorkflowState.ISSUING,
        WorkflowEvent.CSR_SUBMITTED,
        {"ca_response_code": 200},
    )
    assert result == WorkflowState.ISSUING


def test_issuing_to_deploying_on_cert_received():
    result = transition(
        WorkflowState.ISSUING,
        WorkflowEvent.CERT_RECEIVED,
        {"signature_validated": True},
    )
    assert result == WorkflowState.DEPLOYING


def test_deploying_stays_deploying_on_staging_pass():
    result = transition(
        WorkflowState.DEPLOYING,
        WorkflowEvent.STAGING_PASS,
        {"healthcheck_status": 200},
    )
    assert result == WorkflowState.DEPLOYING


def test_deploying_stays_deploying_on_cab_approved():
    result = transition(
        WorkflowState.DEPLOYING,
        WorkflowEvent.CAB_APPROVED,
        {"servicenow_state": "CAB_OK"},
    )
    assert result == WorkflowState.DEPLOYING


def test_deploying_to_completed_on_prod_pass():
    result = transition(
        WorkflowState.DEPLOYING,
        WorkflowEvent.PROD_PASS,
        {"tls_handshake_ok_all_dcs": True},
    )
    assert result == WorkflowState.COMPLETED


def test_deploying_to_failed_rollback_on_deploy_fail():
    result = transition(
        WorkflowState.DEPLOYING,
        WorkflowEvent.DEPLOY_FAIL,
        {"tls_handshake_error": True},
    )
    assert result == WorkflowState.FAILED_ROLLBACK


def test_failed_rollback_to_discovered_on_operator_reset():
    result = transition(
        WorkflowState.FAILED_ROLLBACK,
        WorkflowEvent.OPERATOR_RESET,
        {"secops_admin_token": "tok_abc123", "incident_id": "INC-4471"},
    )
    assert result == WorkflowState.DISCOVERED


# --- Guard rejection path: transition exists but context fails the guard ---

def test_expiry_alert_rejected_when_not_yet_within_30_days():
    with pytest.raises(GuardConditionFailedError):
        transition(
            WorkflowState.DISCOVERED,
            WorkflowEvent.EXPIRY_ALERT,
            {"days_until_expiry": 60},
        )


def test_owner_resolved_rejected_on_low_confidence():
    with pytest.raises(GuardConditionFailedError):
        transition(
            WorkflowState.AI_RESOLVING_OWNER,
            WorkflowEvent.OWNER_RESOLVED,
            {"confidence_score": 0.50, "idp_check": "PASS"},
        )


def test_owner_resolved_rejected_on_idp_failure():
    with pytest.raises(GuardConditionFailedError):
        transition(
            WorkflowState.AI_RESOLVING_OWNER,
            WorkflowEvent.OWNER_RESOLVED,
            {"confidence_score": 0.95, "idp_check": "FAIL"},
        )


def test_approval_granted_rejected_when_ticket_not_approved():
    with pytest.raises(GuardConditionFailedError):
        transition(
            WorkflowState.AWAITING_APPROVAL,
            WorkflowEvent.APPROVAL_GRANTED,
            {"ticket_state": "PENDING"},
        )


def test_operator_reset_rejected_without_incident_id():
    with pytest.raises(GuardConditionFailedError):
        transition(
            WorkflowState.FAILED_ROLLBACK,
            WorkflowEvent.OPERATOR_RESET,
            {"secops_admin_token": "tok_abc123", "incident_id": ""},
        )


def test_operator_reset_rejected_without_admin_token():
    with pytest.raises(GuardConditionFailedError):
        transition(
            WorkflowState.FAILED_ROLLBACK,
            WorkflowEvent.OPERATOR_RESET,
            {"secops_admin_token": "", "incident_id": "INC-4471"},
        )


# --- Invalid transitions: (state, event) pairs that don't exist at all -----

def test_cannot_skip_straight_from_discovered_to_completed():
    with pytest.raises(InvalidTransitionError):
        transition(
            WorkflowState.DISCOVERED,
            WorkflowEvent.PROD_PASS,
            {"tls_handshake_ok_all_dcs": True},
        )


def test_cannot_approve_a_completed_workflow():
    with pytest.raises(InvalidTransitionError):
        transition(
            WorkflowState.COMPLETED,
            WorkflowEvent.APPROVAL_GRANTED,
            {"ticket_state": "APPROVED"},
        )


def test_cannot_operator_reset_from_a_non_failed_state():
    with pytest.raises(InvalidTransitionError):
        transition(
            WorkflowState.ISSUING,
            WorkflowEvent.OPERATOR_RESET,
            {"secops_admin_token": "tok_abc123", "incident_id": "INC-4471"},
        )
