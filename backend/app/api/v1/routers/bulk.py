from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, status
from pydantic import BaseModel
from typing import Dict, Any, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps.idempotency import get_idempotency_key
from app.api.deps.auth import require_permissions
from app.schemas.auth import AuthContext
from app.core.database import get_db
from app.services.bulk_service import BulkService
from app.services.audit_service import AuditService, public_status
from app.services.access_policy import project_role, event_scope
from app.services.workflow_service import WorkflowService
from app.services.quality_event_service import QualityEventService
from app.services.timeline_service import TimelineService
from app.services.outbox_service import OutboxService
from app.models.integration import BulkOperationJob, BulkOperationItem
from app.models.quality import QualityEvent

router = APIRouter(prefix="/projects/{project_id}/bulk", tags=["Bulk Operations"])

# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class BulkOperationRequest(BaseModel):
    operation_type: str  # 'status_update', 'assign', 'export'
    filter_criteria: Dict[str, Any]
    operation_payload: Dict[str, Any]

class BulkJobResponse(BaseModel):
    id: str
    operation_type: str
    status: str
    total_count: int
    processed_count: int
    success_count: int
    failure_count: int

    class Config:
        from_attributes = True

class BulkItemResponse(BaseModel):
    entity_id: str
    success: bool
    error_detail: str | None
    old_value: Dict[str, Any] | None
    new_value: Dict[str, Any] | None

    class Config:
        from_attributes = True

# ---------------------------------------------------------------------------
# Dependencies
# ---------------------------------------------------------------------------

def get_bulk_service(db: AsyncSession = Depends(get_db)) -> BulkService:
    workflow_service = WorkflowService(
        event_service=QualityEventService(),
        audit_service=AuditService(),
        timeline_service=TimelineService(),
        outbox_service=OutboxService()
    )
    return BulkService(db, AuditService(), workflow_service)

# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("/", response_model=BulkJobResponse, status_code=status.HTTP_202_ACCEPTED)
async def submit_bulk_operation(
    project_id: str,
    req: BulkOperationRequest,
    background_tasks: BackgroundTasks,
    idempotency_key: str = Depends(get_idempotency_key),
    auth: AuthContext = Depends(require_permissions(["EDIT_QUALITY_EVENT"])),
    service: BulkService = Depends(get_bulk_service)
):
    """
    Submits a bulk operation to be processed in the background.
    """
    
    if req.operation_type not in ["status_update", "assign", "export"]:
        raise HTTPException(status_code=400, detail="Invalid operation_type")

    # Create the job
    job, replay = await service.submit(idempotency_key,
        tenant_id=auth.qems_tenant_id,
        project_id=project_id,
        operation_type=req.operation_type,
        submitted_by=auth.qems_user_id,
        filter_criteria=req.filter_criteria,
        operation_payload=req.operation_payload
    )

    # Launch background processing
    if not replay:
        background_tasks.add_task(service.process_job, job.id)

    return job

async def _results(db, auth, project, job_id):
    tenant, actor = auth.qems_tenant_id, auth.qems_user_id
    job = await db.scalar(select(BulkOperationJob).filter_by(
        id=job_id, tenant_id=tenant, project_id=project, submitted_by=actor))
    if not job or job.operation_type not in {"assign", "status_update", "export"}:
        raise HTTPException(404, "Bulk job not found")
    capability = "EXPORT" if job.operation_type == "export" else "EDIT_QUALITY_EVENT"
    role = await project_role(db, tenant, actor, project, capability)
    items = (await db.scalars(select(BulkOperationItem)
        .join(QualityEvent, QualityEvent.id == BulkOperationItem.entity_id)
        .where(BulkOperationItem.job_id == job_id, BulkOperationItem.tenant_id == tenant,
               BulkOperationItem.entity_type == "quality_error", event_scope(tenant, project, actor, role)))).all()
    if len(items) != job.total_count or len({item.entity_id for item in items}) != len(items):
        raise HTTPException(404, "Bulk job not found")
    return job, items


@router.get("/{job_id}", response_model=BulkJobResponse)
async def get_bulk_job_status(project_id: str, job_id: str,
    auth: AuthContext = Depends(require_permissions(["EDIT_QUALITY_EVENT"])),
    db: AsyncSession = Depends(get_db)
):
    job, _ = await _results(db, auth, project_id, job_id)
    return job


@router.get("/{job_id}/items", response_model=List[BulkItemResponse])
async def get_bulk_job_items(project_id: str, job_id: str,
    auth: AuthContext = Depends(require_permissions(["EDIT_QUALITY_EVENT"])),
    db: AsyncSession = Depends(get_db)
):
    _, items = await _results(db, auth, project_id, job_id)

    def change(value):
        status = public_status(value)
        return {"status": status} if status else None

    return [BulkItemResponse(entity_id=item.entity_id, success=item.success,
             error_detail="Operation unavailable" if item.error_detail else None,
             old_value=change(item.old_value), new_value=change(item.new_value)) for item in items]
