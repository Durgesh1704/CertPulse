# src/api/v1/ownership.py
#
# Source: Technical PRD v1.1.0, Section 5 (AI Ownership Resolution) +
# Section 6 (Mandatory HITL Gate 1 Fallback Rule).
#
# This replaces the manual `UPDATE workflow_executions SET current_state
# = 'AWAITING_APPROVAL'` step you've been doing by hand since Milestone
# 2 — this endpoint is what's actually supposed to drive that
# transition, by calling Gemini and applying the PRD's fallback rules.
#
# NOTE: there's no real Jira/Confluence integration yet (that's its own
# future milestone), so `context_snippets` is accepted directly in the
# request body rather than being fetched automatically. In the real
# system this endpoint would be triggered by an event after ingest and
# would pull context itself; for now, you supply it.

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel

from src.api.deps import get_db, get_tenant_id
from src.infrastructure.persistence.models import WorkflowExecution, CertificateModel
from src.infrastructure.persistence.tenant_transaction import tenant_transaction_scope
from src.domain.workflow_state_machine import (
    WorkflowState,
    WorkflowEvent,
    transition,
    InvalidTransitionError,
    GuardConditionFailedError,
)
from src.domain.ai_owner_resolution import resolve_owner, OwnerResolutionError, AIOwnerResolutionOutput
from src.domain.idp_directory import check_owner

router = APIRouter(prefix="/api/v1/workflows", tags=["ownership"])


class ResolveOwnerRequest(BaseModel):
    context_snippets: str = ""


class ResolveOwnerResponse(BaseModel):
    workflow_execution_id: str
    previous_state: str
    new_state: str
    resolved_email: str | None
    resolved_team: str | None
    confidence_score: float
    idp_check_status: str
    reasoning_summary: str
    fallback_reason: str | None = None


@router.post("/{workflow_id}/resolve-owner", response_model=ResolveOwnerResponse)
def resolve_workflow_owner(
    workflow_id: str,
    payload: ResolveOwnerRequest,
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

        certificate = (
            db.query(CertificateModel)
            .filter(CertificateModel.id == workflow.certificate_id)
            .first()
        )
        if certificate is None:
            raise HTTPException(status_code=404, detail="Certificate not found")

        previous_state = WorkflowState(workflow.current_state)
        if previous_state != WorkflowState.AI_RESOLVING_OWNER:
            raise HTTPException(
                status_code=409,
                detail=f"Workflow is in {previous_state.value}, not AI_RESOLVING_OWNER",
            )

        fallback_reason = None

        try:
            result: AIOwnerResolutionOutput = resolve_owner(
                common_name=certificate.common_name,
                san_domains=certificate.san_domains or [],
                context_snippets=payload.context_snippets,
            )
        except OwnerResolutionError as e:
            # PRD 5.1: malformed/unstructured output -> automatic HITL fallback.
            result = AIOwnerResolutionOutput(
                app_owner_email=None,
                app_owner_team=None,
                confidence_score=0.0,
                reasoning_summary="Schema validation failed; fell back to HITL Gate 1.",
            )
            fallback_reason = str(e)

        idp_result = check_owner(result.app_owner_email, result.app_owner_team)

        event = (
            WorkflowEvent.OWNER_RESOLVED
            if (result.confidence_score >= 0.70 and idp_result.status == "PASS")
            else WorkflowEvent.OWNER_UNRESOLVED
        )
        if event == WorkflowEvent.OWNER_UNRESOLVED and fallback_reason is None:
            fallback_reason = (
                f"confidence={result.confidence_score:.2f} idp_check={idp_result.status} "
                f"({idp_result.reason})"
            )

        try:
            new_state = transition(
                previous_state,
                event,
                {"confidence_score": result.confidence_score, "idp_check": idp_result.status},
            )
        except (InvalidTransitionError, GuardConditionFailedError) as e:
            raise HTTPException(status_code=409, detail=str(e))

        certificate.app_owner_email = result.app_owner_email
        certificate.app_owner_team = result.app_owner_team
        db.add(certificate)

        workflow.current_state = new_state.value
        workflow.context_data = {
            **(workflow.context_data or {}),
            "ai_resolution": {
                "confidence_score": result.confidence_score,
                "reasoning_summary": result.reasoning_summary,
                "idp_check_status": idp_result.status,
            },
        }
        db.add(workflow)

    return ResolveOwnerResponse(
        workflow_execution_id=str(workflow_id),
        previous_state=previous_state.value,
        new_state=new_state.value,
        resolved_email=result.app_owner_email,
        resolved_team=result.app_owner_team,
        confidence_score=result.confidence_score,
        idp_check_status=idp_result.status,
        reasoning_summary=result.reasoning_summary,
        fallback_reason=fallback_reason,
    )
