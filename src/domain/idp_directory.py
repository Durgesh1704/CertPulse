# src/domain/idp_directory.py
#
# Source: Technical PRD v1.1.0, Section 5.1 — "Secondary Directory
# Validation Cross-Check: Before auto-populating a ticket or workflow
# state with app_owner_email or app_owner_team, the system performs an
# automated cross-check against the enterprise Directory Service (Okta,
# Entra ID / Active Directory, or SCIM API). If the email/team does NOT
# exist or is marked inactive in the IdP, validation FAILS."
#
# ⚠️ STUB — this does NOT call a real directory service. There's no
# Okta/Entra/SCIM connection wired up. It's a placeholder so the guard
# logic in the workflow (confidence >= 0.70 AND IdP_Check == PASS) has
# something real to call and can be tested end-to-end, but the actual
# check below is fake: it just verifies the email domain looks
# plausible. Replace check_owner() with a real SCIM/Graph API call
# before this goes anywhere near production ownership decisions.

from dataclasses import dataclass


@dataclass
class IdPCheckResult:
    status: str  # "PASS" or "FAIL"
    reason: str


def check_owner(email: str | None, team: str | None, allowed_domain: str = "company.com") -> IdPCheckResult:
    """
    STUB implementation. Real version should query Okta/Entra/SCIM for
    whether `email` exists and is active, and whether `team` is a
    recognized group.
    """
    if not email or not team:
        return IdPCheckResult(status="FAIL", reason="missing email or team")

    if not email.endswith(f"@{allowed_domain}"):
        return IdPCheckResult(status="FAIL", reason=f"email domain is not @{allowed_domain}")

    return IdPCheckResult(status="PASS", reason="stub check passed (no real IdP call made)")
