import uuid
from typing import List
from fastapi import APIRouter, Depends, HTTPException, Request, Security
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.core.database import get_db
from app.core.roles import ALLOWED_ROLE_SET
from app.api.deps.auth import get_current_user, require_tenant, security
from app.schemas.auth import AuthContext
from app.models.core import User, ProjectMember, Project, Role, UserRole
from app.services.audit_service import AuditService

router = APIRouter()

class UserResponse(BaseModel):
    id: str
    name: str
    email: str

class AssignRoleRequest(BaseModel):
    user_id: str
    project_id: str
    role: str

class AssignRoleResponse(BaseModel):
    message: str

@router.get("/users", response_model=List[UserResponse], dependencies=[Depends(require_tenant("LIST_USERS"))])
async def list_all_users(
    auth_context: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """List all users in the tenant. Requires MANAGE_USERS permission."""
    result = await session.execute(
        select(User).filter(User.tenant_id == auth_context.qems_tenant_id)
    )
    users = result.scalars().all()
    
    return [
        UserResponse(id=u.id, name=u.name, email=u.email)
        for u in users
    ]

# This operation has a narrower ceiling than the roles displayed by the application.
_ADMIN = "System Administrator"
_GRANTABLE_ROLES = frozenset({"Frontline Employee", "QA Auditor", "QA Manager", "Quality Governance"})


async def _existing_assignment_actor(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Security(security),
    session: AsyncSession = Depends(get_db),
) -> AuthContext:
    # Keep the M01 defense against future auth-side provisioning before validation.
    # Reject those ORM writes on this request's session only, including on malformed bodies.
    def reject_provisioning(*_):
        raise HTTPException(status_code=403, detail="Existing project administrator required")

    event.listen(session.sync_session, "before_flush", reject_provisioning)
    try:
        actor = await get_current_user(request, credentials, session)
        if not actor.accessible_projects:
            reject_provisioning()
        return actor
    finally:
        event.remove(session.sync_session, "before_flush", reject_provisioning)


@router.post("/users/roles", response_model=AssignRoleResponse)
async def assign_user_role(
    req: AssignRoleRequest,
    auth_context: AuthContext = Depends(_existing_assignment_actor),
    session: AsyncSession = Depends(get_db),
):
    """Assign a non-admin project role to an existing account in the same tenant."""
    actor_id, tenant_id = auth_context.qems_user_id, auth_context.qems_tenant_id
    if req.role not in ALLOWED_ROLE_SET:
        raise HTTPException(status_code=400, detail="Invalid role")
    if req.role not in _GRANTABLE_ROLES or req.user_id == actor_id:
        raise HTTPException(status_code=403, detail="Role assignment denied")
    if any(not value.strip() or "\x00" in value or len(value) > 36 for value in (req.user_id, req.project_id)):
        raise HTTPException(status_code=404, detail="User or project not found or access denied")

    project_name = await session.scalar(
        select(Project.name).where(Project.id == req.project_id, Project.tenant_id == tenant_id)
        .with_for_update(read=True)
    )
    if project_name is None:
        raise HTTPException(status_code=404, detail="Project not found or access denied")

    # Lock the two accounts in stable order before checking memberships. This serializes
    # first grants even though project_members has no unique (project_id, user_id) key.
    accounts = await session.execute(
        select(User.id, User.name, User.email)
        .where(User.tenant_id == tenant_id, User.disabled.is_(False), User.id.in_((actor_id, req.user_id)))
        .order_by(User.id).with_for_update()
    )
    existing = {
        user.id for user in accounts
        if user.name != "New User" and not user.email.strip().lower().endswith(("@demo.internal", "@clerk.local"))
    }
    # Re-read under lock through commit. AuthContext pools roles from unrelated projects.
    members = (await session.scalars(
        select(ProjectMember)
        .where(ProjectMember.project_id == req.project_id, ProjectMember.user_id.in_(existing))
        .order_by(ProjectMember.id).with_for_update().execution_options(populate_existing=True)
    )).all()
    if [m.role for m in members if m.user_id == actor_id] != [_ADMIN]:
        raise HTTPException(status_code=403, detail="Role assignment denied")
    if req.user_id not in existing:
        raise HTTPException(status_code=404, detail="User not found or access denied")

    targets = [m for m in members if m.user_id == req.user_id]
    if len(targets) > 1 or (targets and targets[0].role not in _GRANTABLE_ROLES):
        raise HTTPException(status_code=403, detail="Role assignment denied")

    # Preserve the approved M01 ceiling. Other admin assignments can only deny.
    project_admin = select(ProjectMember.id).where(
        ProjectMember.user_id == req.user_id, ProjectMember.role == _ADMIN,
    )
    user_admin = select(UserRole.id).join(Role, Role.id == UserRole.role_id).where(
        UserRole.user_id == req.user_id, Role.name == _ADMIN,
    )
    if await session.scalar(select(project_admin.exists() | user_admin.exists())):
        raise HTTPException(status_code=403, detail="Role assignment denied")

    response = AssignRoleResponse(message=f"User assigned to role {req.role} in project {project_name}")
    previous = None
    if targets:
        member = targets[0]
        if member.role == req.role:
            return response
        previous = {"user_id": member.user_id, "role": member.role}
        member.role = req.role
    else:
        member = ProjectMember(id=str(uuid.uuid4()), project_id=req.project_id, user_id=req.user_id, role=req.role)
        session.add(member)

    await AuditService().record_action(
        session=session, entity_type="ProjectMember", entity_id=member.id, action="ASSIGN_ROLE",
        actor_id=actor_id, tenant_id=tenant_id, project_id=member.project_id,
        old_value=previous, new_value={"user_id": member.user_id, "role": member.role},
    )
    await session.commit()
    return response


class TestEmailRequest(BaseModel):
    recipient_email: str | None = None


@router.post("/test-email", dependencies=[Depends(require_tenant("TEST_EMAIL"))])
async def send_test_email(
    req: TestEmailRequest | None = None,
    auth_context: AuthContext = Depends(get_current_user),
):
    """Send a single diagnostic test email and report the exact provider response."""
    from app.services.email_service import EmailService, build_evaluation_email

    target = ((req.recipient_email if req else None) or auth_context.user_email or "").strip()
    html_body, text_body = build_evaluation_email(
        recipient_name=auth_context.user_name or "Administrator",
        heading="Probare Email Delivery Test",
        intro="This is a diagnostic test verifying that your Render backend can deliver evaluation alerts.",
        event_number="QE-TEST",
        title="Email Transport Verification",
        severity="LOW",
        process_area="System Administration",
        sop_id="SOP-SYS-001",
        status="Verified",
        evaluator_name=auth_context.user_name or "System Administrator",
        sla_text="Diagnostic Check",
        details="If you received this email, real-time notifications for evaluated employees are active.",
        action_note="No action required.",
    )
    sent, provider, error_detail = await EmailService.send_email_detailed(
        to_email=target,
        subject="[Probare] Email Delivery Diagnostic Test",
        html_body=html_body,
        text_body=text_body,
    )
    return {
        "sent": sent,
        "provider": provider,
        "from_address": EmailService._resolve_from_address(for_smtp=(provider == "smtp")),
        "recipient_email": target,
        "error": error_detail,
    }
