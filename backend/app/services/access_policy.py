"""Persisted authority only. AuthContext lists are for legacy session display."""
from collections import Counter

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.roles import ALLOWED_ROLE_SET
from app.models.core import Project, ProjectMember, Role, User, UserRole
from app.models.quality import QualityEvent

ADMIN = "System Administrator"
MANAGER = "QA Manager"
FRONTLINE = "Frontline Employee"
REVIEWERS = ALLOWED_ROLE_SET - {FRONTLINE}
LEADS = {ADMIN, MANAGER, "Quality Governance"}
PROJECT = {
    "VIEW_QUALITY_EVENT": ALLOWED_ROLE_SET,
    "CREATE_QUALITY_EVENT": ALLOWED_ROLE_SET,
    "VIEW_ALL_QUALITY_EVENTS": REVIEWERS,
    "EDIT_QUALITY_EVENT": REVIEWERS,
    "REVIEW_QUALITY_EVENT": REVIEWERS,
    "SUBMIT_REBUTTAL": {FRONTLINE, ADMIN},
    "PERFORM_RCA": ALLOWED_ROLE_SET,
    "MANAGE_CORRECTIVE_ACTION": LEADS | {FRONTLINE},
    "PERFORM_EFFECTIVENESS_REVIEW": LEADS,
    "MANAGE_SOP": {MANAGER, ADMIN},
    "MANAGE_CALIBRATION": {MANAGER, ADMIN},
    "CALIBRATE": REVIEWERS,
    "EXPORT": REVIEWERS,
    "LIVE_REPORT": ALLOWED_ROLE_SET,
    "MANAGE_REPORT": LEADS,
    "SCHEDULE_REPORT": LEADS,
    "AUDIT": REVIEWERS,
    "MANAGE_PROJECT": {ADMIN},
    "EXECUTIVE": LEADS,
    "REOPEN": LEADS,
}
TENANT = {
    "CREATE_PROJECT", "LIST_USERS", "TEST_EMAIL", "READ_SLA", "WRITE_SLA",
    "READ_TAXONOMY", "WRITE_TAXONOMY", "READ_AI_CONFIG", "WRITE_AI_CONFIG", "READ_AI_USAGE",
}


def deny():
    raise HTTPException(status_code=403, detail="Access denied")


async def memberships(db: AsyncSession, tenant: str, actor: str, project=None):
    stmt = (select(ProjectMember.project_id, ProjectMember.role)
            .join(Project, Project.id == ProjectMember.project_id)
            .join(User, User.id == ProjectMember.user_id)
            .where(Project.tenant_id == tenant, User.tenant_id == tenant, User.id == actor, User.disabled.is_(False))
            .order_by(ProjectMember.created_at, ProjectMember.project_id))
    if project is not None:
        stmt = stmt.where(Project.id == project).with_for_update(read=True)
    rows = (await db.execute(stmt)).all()
    counts = Counter(pid for pid, _ in rows)
    return {pid: role for pid, role in rows if counts[pid] == 1 and role in ALLOWED_ROLE_SET}


async def tenant_access(db, auth, capability):
    if capability not in TENANT:
        deny()
    roles = (await db.scalars(
        select(Role.name).join(UserRole, UserRole.role_id == Role.id)
        .join(User, User.id == UserRole.user_id)
        .where(User.id == auth.qems_user_id, User.disabled.is_(False), User.tenant_id == auth.qems_tenant_id,
               Role.tenant_id == auth.qems_tenant_id, Role.name == ADMIN)
        .with_for_update(read=True)
    )).all()
    if roles != [ADMIN]:
        deny()


async def project_role(db, tenant, actor, project, capability):
    if not project or not tenant or not actor:
        deny()
    role = (await memberships(db, tenant, actor, project)).get(project)
    if role not in PROJECT.get(capability, ()):
        deny()
    return role


async def require_member(db, tenant, project, actor):
    await project_role(db, tenant, actor, project, "VIEW_QUALITY_EVENT")


def event_scope(tenant, project, actor, role):
    scope = (QualityEvent.tenant_id == tenant) & (QualityEvent.project_id == project)
    if role in REVIEWERS:
        return scope
    if role != FRONTLINE:
        deny()
    # Legacy team/process rules have no project identifier and cannot expand access.
    return scope & or_(QualityEvent.employee_id == actor, QualityEvent.owner_id == actor,
                       QualityEvent.created_by_id == actor)


async def scoped_event(db, auth, project, event_id, capability="VIEW_QUALITY_EVENT"):
    tenant, actor = auth.qems_tenant_id, auth.qems_user_id
    role = await project_role(db, tenant, actor, project, capability)
    event = await db.scalar(select(QualityEvent).where(
        QualityEvent.id == event_id, event_scope(tenant, project, actor, role))
        .with_for_update(read=capability not in {
            "SUBMIT_REBUTTAL", "REVIEW_QUALITY_EVENT", "PERFORM_RCA",
            "MANAGE_CORRECTIVE_ACTION", "PERFORM_EFFECTIVENESS_REVIEW",
        }).execution_options(populate_existing=True))
    if event is None:
        raise HTTPException(status_code=404, detail="Quality Event not found")
    return event


async def tenant_reference(db, auth, model, value):
    if value is not None and not await db.scalar(
        select(model.id).where(model.id == value, model.tenant_id == auth.qems_tenant_id)
    ):
        deny()


async def member_id(db, tenant, project, value):
    # Preserve legacy name input only when it identifies one exact project member.
    ids = (await db.scalars(select(User.id).join(ProjectMember, ProjectMember.user_id == User.id)
                            .where(User.tenant_id == tenant, ProjectMember.project_id == project,
                                   or_(User.id == value, User.name == value)))).all()
    if len(ids) != 1:
        deny()
    await require_member(db, tenant, project, ids[0])
    return ids[0]


async def allow_transition(db, event, actor, target):
    capability = "EDIT_QUALITY_EVENT"
    if event.status == "Closed":
        capability = "REOPEN"
    elif target == "Effectiveness Review":
        capability = "PERFORM_EFFECTIVENESS_REVIEW"
    elif target == "Logged":
        capability = "CREATE_QUALITY_EVENT"
    elif target == "Rebuttal Pending":
        capability = "SUBMIT_REBUTTAL"
    await project_role(db, event.tenant_id, actor, event.project_id, capability)


def visible_event_ids(tenant, actor, project=None):
    """Subquery for recipient-owned records with an event link, including deferred delivery."""
    from sqlalchemy import func
    unique = (select(ProjectMember.project_id)
              .where(ProjectMember.user_id == actor)
              .group_by(ProjectMember.project_id).having(func.count() == 1))
    stmt = (select(QualityEvent.id)
            .join(Project, Project.id == QualityEvent.project_id)
            .join(ProjectMember, ProjectMember.project_id == Project.id)
            .join(User, User.id == ProjectMember.user_id)
            .where(QualityEvent.tenant_id == tenant, Project.tenant_id == tenant,
                   User.tenant_id == tenant, User.id == actor, User.disabled.is_(False), Project.id.in_(unique),
                   ProjectMember.role.in_(ALLOWED_ROLE_SET),
                   or_(ProjectMember.role.in_(REVIEWERS), QualityEvent.employee_id == actor,
                       QualityEvent.owner_id == actor, QualityEvent.created_by_id == actor)))
    if project is not None:
        stmt = stmt.where(Project.id == project)
    return stmt
