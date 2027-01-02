from fastapi import Request, status
from fastapi.responses import JSONResponse
import uuid
import logging
import re
import json
from pathlib import Path
from http import HTTPStatus
from starlette.exceptions import HTTPException
from fastapi.exception_handlers import http_exception_handler
from app.core.config import settings
from app.domain.exceptions import (
    QEMSBusinessError,
    ProjectAccessDeniedError,
    TenantAccessDeniedError,
    UnauthorizedWorkflowActionError,
    InvalidStateTransitionError,
    ConcurrentModificationError,
    WorkflowPrerequisiteFailedError,
)
from fastapi.exceptions import RequestValidationError

# Public contract only. Unknown dependency messages, nested objects and headers
# must never be echoed, even if a provider raises an HTTPException directly.
PUBLIC_DETAILS = frozenset(
    {
        "A mandatory reason must be provided to reopen.",
        "A reason must be provided when overriding the default CAPA requirement.",
        "AI Analysis failed unexpectedly",
        "AI Analysis returned an error",
        "AI configuration not found",
        "Access denied",
        "Account approval required. Contact your administrator or sign in again.",
        "Analysis is already running for this request",
        "Analysis unavailable",
        "Assigned evaluator required",
        "Assigned facilitator required",
        "Bad Request",
        "Benchmark unavailable",
        "Bulk job not found",
        "CAPA not found",
        "Calibration session not found",
        "Could not delete evidence",
        "Could not determine file type securely",
        "Could not extract indexable clauses from document.",
        "Could not parse DOCX",
        "Could not parse PDF",
        "DOCX contains no extractable text.",
        "Decision can only be made when Under Review, Rebuttal Pending, QA Review, or Escalated",
        "Declared content type does not match file extension",
        "Delivery unavailable",
        "Document exceeds 25 MB limit.",
        "Document is empty.",
        "Evidence already deleted",
        "Evidence not found",
        "Evidence unavailable",
        "Existing project administrator required",
        "Failed to save evidence metadata",
        "File content does not match its extension (magic byte mismatch)",
        "File exceeds maximum allowed size",
        "File is empty",
        "File type is not allowed",
        "IDEMPOTENCY_CONFLICT: Same key with different payload",
        "Invalid Idempotency-Key format",
        "Invalid JSON payload",
        "Invalid challenge",
        "Invalid credentials. Sign in again.",
        "Invalid development credentials",
        "Invalid filename",
        "Invalid filename.",
        "Invalid notification batch",
        "Invalid operation_type",
        "Invalid role",
        "Invalid scheduled date",
        "Invocation log not found",
        "Message not found",
        "Method Not Allowed",
        "Mock AI Provider is not allowed in production",
        "Not Found",
        "Not authenticated",
        "Not authorized to create projects",
        "Only Closed events can be reopened.",
        "Only QA Manager or System Administrator can upload or delete project SOP documents.",
        "Only for testing",
        "Only self filtering is available",
        "PDF contains no extractable text.",
        "Project access denied",
        "Project name cannot be empty",
        "Project name is required",
        "Project not found",
        "Project not found or access denied",
        "Quality Event not found",
        "Quality Event not found in this project.",
        "Rate limit exceeded",
        "Rebuttal can only be submitted when event is Logged or Under Review",
        "Registration is only supported for Clerk currently",
        "Report unavailable",
        "Retain submitted evaluations",
        "Reveal before recording consensus",
        "Role assignment denied",
        "SOP document not found in this project.",
        "Scoring closed",
        "Select eligible project evaluators",
        "Session is not ready to reveal",
        "Sign-in configuration incomplete. Contact your administrator.",
        "Sign-in keys unavailable. Retry shortly.",
        "Storage unavailable",
        "Storage upload failed",
        "Submit only your own score",
        "Traffic control unavailable",
        "Unknown capabilities",
        "Unsupported AI provider",
        "Unsupported SOP document type. Allowed: CSV, DOCX, MD, PDF, TXT.",
        "Unsupported export filter",
        "Unsupported report request",
        "Unsupported template or recipient configuration",
        "Uploaded document is empty.",
        "User not found",
        "User not found or access denied",
        "User or project not found or access denied",
    }
)
STATES = frozenset(
    json.loads(
        (Path(__file__).parents[1] / "core/state_machine.json").read_text(
            encoding="utf-8"
        )
    )["transitions"]
)


async def public_http_error(request: Request, exc: HTTPException):
    detail = exc.detail
    if isinstance(detail, dict) and detail.get("availability") == "unavailable":
        capability = detail.get("capability")
        detail = {
            "availability": "unavailable",
            "capability": capability
            if capability
            in (
                "categorize",
                "suggest_root_cause",
                "ask",
                "duplicate_check",
                "summarize_rebuttal",
                "summarize_evidence",
                "predict_impact",
                "analyze_trends",
                "executive_report",
            )
            else "ai",
            "reason": "AI provider unavailable",
            "message": "AI suggestions unavailable. The manual workflow remains fully operational.",
        }
    elif not isinstance(detail, str) or detail not in PUBLIC_DETAILS:
        try:
            detail = HTTPStatus(exc.status_code).phrase
        except ValueError:
            detail = "Request failed"
    headers = {}
    for key, value in (exc.headers or {}).items():
        name = key.lower()
        if name in {
            "retry-after",
            "x-ratelimit-limit",
            "x-ratelimit-remaining",
            "x-ratelimit-reset",
        }:
            if re.fullmatch(r"[0-9]{1,10}", value):
                headers[key] = value
        elif name == "x-ratelimit-policy" and re.fullmatch(
            r"(?:actor-)?(?:auth|admin|ai|upload|report|bulk|global|webhook|route|peer); [0-9]{1,10}; w=[0-9]{1,10}",
            value,
        ):
            headers[key] = value
        elif name == "www-authenticate" and value == "Bearer":
            headers[key] = value
        elif name == "allow" and re.fullmatch(
            r"(?:GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS|, )+", value
        ):
            headers[key] = value
    return await http_exception_handler(
        request, HTTPException(exc.status_code, detail, headers)
    )


def public_business_error(exc):
    details = exc.details
    if isinstance(exc, ConcurrentModificationError):
        fields = {
            k: details[k]
            for k in ("expected_version", "actual_version")
            if type(details.get(k)) is int
        }
        if details.get("entity_type") == "QualityEvent":
            fields["entity_type"] = "QualityEvent"
        # Preserve canonical entity identifiers for conflict resolution. Never
        # echo arbitrary request paths, actor identities or idempotency keys.
        entity = details.get("entity_id")
        if isinstance(entity, str) and re.fullmatch(
            r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", entity
        ):
            fields["entity_id"] = entity
        return "CONCURRENT_MODIFICATION", "Concurrent modification detected", fields
    if isinstance(exc, InvalidStateTransitionError):
        fields = {
            k: details[k]
            for k in ("current_state", "target_state")
            if details.get(k) in STATES
        }
        fields["allowed_transitions"] = [
            state for state in details.get("allowed_transitions", []) if state in STATES
        ]
        return "INVALID_STATE_TRANSITION", "Invalid state transition", fields
    if isinstance(exc, WorkflowPrerequisiteFailedError):
        reason = details.get("reason", "")
        if reason in (
            "Root Cause Analysis must be completed before Corrective Action.",
            "At least one Corrective Action must exist before Effectiveness Review.",
            "All linked Corrective Actions must be Completed before Effectiveness Review.",
        ) or re.fullmatch(
            r"Missing required fields for state Logged: (?:process_id|sub_process_id|error_type_id|sop_id|description|customer_impact|, )+",
            reason,
        ):
            return (
                "WORKFLOW_PREREQUISITE_FAILED",
                f"Workflow prerequisite failed: {reason}",
                {"reason": reason},
            )
        return "WORKFLOW_PREREQUISITE_FAILED", "Workflow prerequisite failed", {}
    messages = {
        "UNAUTHORIZED_WORKFLOW_ACTION": "Unauthorized workflow action",
        "PROJECT_ACCESS_DENIED": "Project access denied",
        "TENANT_ACCESS_DENIED": "Tenant access denied",
        "IDEMPOTENCY_CONFLICT": "Idempotency conflict",
        "SLA_POLICY_NOT_FOUND": "SLA policy not found",
    }
    if exc.code in messages:
        return exc.code, messages[exc.code], {}
    return "REQUEST_FAILED", "Request failed", {}


class QEMSAPIException(Exception):
    def __init__(self, status_code: int, code: str, message: str, details: dict = None):
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or {}


def _with_cors_headers(request: Request, response: JSONResponse) -> JSONResponse:
    """Ensure error responses emitted outside CORSMiddleware (e.g. ServerErrorMiddleware 500s) keep CORS headers."""
    response.headers["X-Request-ID"] = getattr(
        request.state, "request_id", str(uuid.uuid4())
    )
    origin = request.headers.get("origin")
    if origin and (
        origin in settings.CORS_ORIGINS
        or (settings.loopback_regex and re.fullmatch(settings.loopback_regex, origin))
    ):
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Vary"] = "Origin"
    return response


async def qems_exception_handler(request: Request, exc: QEMSAPIException):
    request_id = (
        request.state.request_id
        if hasattr(request.state, "request_id")
        else str(uuid.uuid4())
    )
    code, message, details = public_business_error(exc)
    return _with_cors_headers(
        request,
        JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": code,
                    "message": message,
                    "details": details,
                    "request_id": request_id,
                }
            },
        ),
    )


async def business_error_handler(request: Request, exc: QEMSBusinessError):
    request_id = (
        request.state.request_id
        if hasattr(request.state, "request_id")
        else str(uuid.uuid4())
    )

    code, message, details = public_business_error(exc)
    # Map domain errors to appropriate HTTP statuses
    status_code = status.HTTP_400_BAD_REQUEST
    if isinstance(
        exc,
        (
            ProjectAccessDeniedError,
            TenantAccessDeniedError,
            UnauthorizedWorkflowActionError,
        ),
    ):
        status_code = status.HTTP_403_FORBIDDEN
    elif isinstance(exc, ConcurrentModificationError):
        status_code = status.HTTP_409_CONFLICT

    return _with_cors_headers(
        request,
        JSONResponse(
            status_code=status_code,
            content={
                "error": {
                    "code": code,
                    "message": message,
                    "details": details,
                    "request_id": request_id,
                }
            },
        ),
    )


async def validation_exception_handler(request: Request, exc: RequestValidationError):
    request_id = (
        request.state.request_id
        if hasattr(request.state, "request_id")
        else str(uuid.uuid4())
    )
    return _with_cors_headers(
        request,
        JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Invalid request parameters.",
                    "details": {
                        "errors": [
                            {"type": "invalid", "loc": list(item["loc"][:1])}
                            for item in exc.errors()[:20]
                        ]
                    },
                    "request_id": request_id,
                }
            },
        ),
    )


async def global_exception_handler(request: Request, exc: Exception):
    request_id = (
        request.state.request_id
        if hasattr(request.state, "request_id")
        else str(uuid.uuid4())
    )

    logging.getLogger(__name__).error("internal_error")
    details = {}
    return _with_cors_headers(
        request,
        JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": {
                    "code": "INTERNAL_SERVER_ERROR",
                    "message": "An unexpected error occurred.",
                    "details": details,
                    "request_id": request_id,
                }
            },
        ),
    )
