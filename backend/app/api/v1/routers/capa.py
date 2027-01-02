from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.api.deps.auth import require_event, require_permissions
from app.schemas.auth import AuthContext
from app.api.deps.idempotency import get_idempotency_key
from app.schemas.workflows import CAPACreate, CAPAUpdate, IdempotencyResponse
from app.services.workflow_service import WorkflowService
from app.services.quality_event_service import QualityEventService
from app.services.audit_service import AuditService
from app.services.timeline_service import TimelineService
from app.services.outbox_service import OutboxService

router = APIRouter(tags=["CAPA"])

def get_workflow_service():
    return WorkflowService(QualityEventService(), AuditService(), TimelineService(), OutboxService())

@router.post("/projects/{project_id}/quality-events/{event_id}/corrective-actions", response_model=IdempotencyResponse, status_code=status.HTTP_201_CREATED)
async def create_capa(
    project_id: str,
    event_id: str,
    payload: CAPACreate,
    auth: AuthContext = Depends(require_event("MANAGE_CORRECTIVE_ACTION")),
    db: AsyncSession = Depends(get_db),
    idempotency_key: str = Depends(get_idempotency_key),
    workflow_service: WorkflowService = Depends(get_workflow_service)
):
    from app.repositories.quality_event_repository import QualityEventRepository
    event_repo = QualityEventRepository()
    event = await event_repo.get(db, event_id, tenant_id=auth.qems_tenant_id, project_id=project_id)
    if not event:
        raise HTTPException(status_code=404, detail="Quality Event not found")

    result = await workflow_service.add_capa(
        session=db,
        event=event,
        capa_data=payload.model_dump(by_alias=True),
        actor_id=auth.qems_user_id,
        idempotency_key=idempotency_key
    )
    
    await db.commit()
    return IdempotencyResponse(data=result)

@router.patch("/projects/{project_id}/corrective-actions/{action_id}", response_model=IdempotencyResponse)
async def update_capa(
    project_id: str,
    action_id: str,
    payload: CAPAUpdate,
    auth: AuthContext = Depends(require_permissions(["MANAGE_CORRECTIVE_ACTION"])),
    db: AsyncSession = Depends(get_db),
    idempotency_key: str = Depends(get_idempotency_key),
    workflow_service: WorkflowService = Depends(get_workflow_service)
):
    from app.repositories.workflow_repositories import CorrectiveActionRepository
    capa_repo = CorrectiveActionRepository()
    capa = await capa_repo.get(db, action_id, tenant_id=auth.qems_tenant_id, project_id=project_id)
    if not capa or capa.project_id != project_id:
        raise HTTPException(status_code=404, detail="CAPA not found")

    from app.services.access_policy import scoped_event
    await scoped_event(db, auth, project_id, capa.quality_event_id, "MANAGE_CORRECTIVE_ACTION")
    await db.refresh(capa, with_for_update=True)
    result = await workflow_service.update_capa(
        session=db,
        capa=capa,
        update_data=payload.model_dump(),
        actor_id=auth.qems_user_id,
        tenant_id=auth.qems_tenant_id,
        idempotency_key=idempotency_key
    )
    
    await db.commit()
    return IdempotencyResponse(data=result)
