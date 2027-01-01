from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps.auth import require_permissions
from app.core.database import get_db
from sqlalchemy import or_
from app.models.core import ProjectMember, User
from app.services.access_policy import ADMIN, event_scope
from app.services.audit_service import PUBLIC_ACTIONS, public_status
from app.models.integration import AuditEvent
from app.models.quality import (
    CorrectiveAction,
    Decision,
    EffectivenessReview,
    Evidence,
    QualityEvent,
    Rebuttal,
    ReopenEvent,
    RootCause,
)
from app.schemas.auth import AuthContext

router = APIRouter(prefix="/projects/{project_id}/audit-trail", tags=["Audit"])

_CHILD_ENTITY_MODELS = {
    cls.__name__: cls for cls in (Evidence, Rebuttal, Decision, RootCause,
                                  CorrectiveAction, EffectivenessReview, ReopenEvent)
}


async def _resolve_audit_metadata(db, events, tenant, project):
    parents = {(e.entity_type, e.entity_id): e.entity_id for e in events
               if e.entity_type in ("QualityEvent", "quality_error")}
    for kind, model in _CHILD_ENTITY_MODELS.items():
        ids = [e.entity_id for e in events if e.entity_type == kind]
        if ids:
            rows = (await db.execute(select(model.id, model.quality_event_id).where(
                model.tenant_id == tenant, model.project_id == project, model.id.in_(ids)))).all()
            parents.update({(kind, child): event for child, event in rows})
    numbers = {}
    if parents:
        numbers = dict((await db.execute(select(QualityEvent.id, QualityEvent.event_number).where(
            QualityEvent.tenant_id == tenant, QualityEvent.project_id == project,
            QualityEvent.id.in_(set(parents.values()))))).all())
    return {key: dict(entity_display_id=numbers[parent] or f"QE-{parent[:5].upper()}",
                      entity_label=key[0], event_id=parent, event_number=numbers[parent])
            for key, parent in parents.items() if parent in numbers}


def _safe_change(value):
    status = public_status(value)
    return {"status": status} if status else None


@router.get("")
async def get_audit_trail(
    project_id: str,
    entity_type: Optional[str] = None,
    entity_id: Optional[str] = None,
    actor_id: Optional[str] = None,
    action: Optional[str] = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    auth: AuthContext = Depends(require_permissions(["AUDIT"])),
    db: AsyncSession = Depends(get_db)
):
    """Retrieves the audit trail for a given project, optionally filtered by entity or actor."""

    tenant, role = auth.qems_tenant_id, auth.roles[0]
    permitted = select(QualityEvent.id).where(event_scope(tenant, project_id, auth.qems_user_id, role))
    references = [AuditEvent.entity_type.in_(("QualityEvent", "quality_error")) &
                  AuditEvent.entity_id.in_(permitted)]
    for kind, model in _CHILD_ENTITY_MODELS.items():
        children = select(model.id).where(model.tenant_id == tenant, model.project_id == project_id,
                                          model.quality_event_id.in_(permitted))
        references.append((AuditEvent.entity_type == kind) & AuditEvent.entity_id.in_(children))
    if role == ADMIN:
        references.append((AuditEvent.entity_type == "ProjectMember") & AuditEvent.entity_id.in_(
            select(ProjectMember.id).join(User, User.id == ProjectMember.user_id).where(
                ProjectMember.project_id == project_id, User.tenant_id == tenant)))
    stmt = select(AuditEvent).filter_by(tenant_id=tenant, project_id=project_id).where(
        or_(*references), AuditEvent.action.in_(PUBLIC_ACTIONS))
    if actor_id and actor_id != auth.qems_user_id:
        raise HTTPException(403, "Only self filtering is available")
    for key, value in dict(entity_type=entity_type, entity_id=entity_id, actor_id=actor_id, action=action).items():
        if value:
            stmt = stmt.filter_by(**{key: value})
    stmt = stmt.order_by(AuditEvent.created_at.desc(), AuditEvent.id).limit(limit).offset(offset)
    events = (await db.scalars(stmt)).all()
    meta = await _resolve_audit_metadata(db, events, tenant, project_id)
    out = []
    for event in events:
        fields = meta.get((event.entity_type, event.entity_id))
        if event.entity_type == "ProjectMember":
            fields = dict(entity_display_id="Project member", entity_label="Membership",
                          event_id=None, event_number=None)
        if fields:
            out.append(dict(id=event.id, entity_type=event.entity_type, entity_id=event.entity_id,
                            **fields, action=event.action, actor_id=None, actor_name="Project actor",
                            actor_email=None, old_value=_safe_change(event.old_value),
                            new_value=_safe_change(event.new_value), reason=None,
                            timestamp=event.created_at.isoformat()))
    return out
