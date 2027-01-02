from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException, Query
from typing import List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps.auth import require_event
from app.schemas.auth import AuthContext
from app.core.database import get_db
from app.services.evidence_service import EvidenceService
from app.repositories.evidence_repository import EvidenceRepository
from app.repositories.quality_event_repository import QualityEventRepository
from app.integrations.storage.factory import get_storage_adapter
from app.services.audit_service import AuditService
from app.services.timeline_service import TimelineService
from app.schemas.quality import EvidenceResponse

router = APIRouter(prefix="/projects/{project_id}/quality-events/{event_id}/evidence", tags=["Evidence"])

def get_evidence_service(db: AsyncSession = Depends(get_db)):
    try:
        storage = get_storage_adapter()
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail="Storage unavailable")
    evidence_repo = EvidenceRepository()
    event_repo = QualityEventRepository()
    audit_service = AuditService()
    timeline_service = TimelineService()
    return EvidenceService(db, storage, evidence_repo, event_repo, audit_service, timeline_service)

@router.post("", response_model=EvidenceResponse, status_code=201)
async def upload_evidence(
    project_id: str,
    event_id: str,
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    auth: AuthContext = Depends(require_event("CREATE_QUALITY_EVENT")),
    service: EvidenceService = Depends(get_evidence_service)
):
    evidence = await service.upload_evidence(
        tenant_id=auth.qems_tenant_id,
        project_id=project_id,
        event_id=event_id,
        user_id=auth.qems_user_id,
        file=file,
        title=(title or file.filename or "Evidence"),
        description=description
    )
    return evidence

@router.get("", response_model=List[EvidenceResponse])
async def list_evidence(
    project_id: str,
    event_id: str,
    auth: AuthContext = Depends(require_event("VIEW_QUALITY_EVENT")),
    service: EvidenceService = Depends(get_evidence_service)
):
    return await service.get_evidence_list(project_id, event_id)

@router.get("/{evidence_id}/download")
async def download_evidence(
    project_id: str,
    event_id: str,
    evidence_id: str,
    inline: bool = Query(False),
    auth: AuthContext = Depends(require_event("VIEW_QUALITY_EVENT")),
    service: EvidenceService = Depends(get_evidence_service),
    session: AsyncSession = Depends(get_db)
):
    url = await service.get_download_url(project_id, event_id, evidence_id, inline=inline)
    
    # Immutably log access per spec Section 9
    from app.models.quality import EvidenceAccessLog
    import uuid
    log = EvidenceAccessLog(
        id=str(uuid.uuid4()),
        tenant_id=auth.qems_tenant_id,
        project_id=project_id,
        evidence_id=evidence_id,
        accessed_by=auth.qems_user_id,
        action="view" if inline else "download",
    )
    session.add(log)
    await session.commit()
    
    return {"download_url": url}

@router.delete("/{evidence_id}", status_code=204)
async def delete_evidence(
    project_id: str,
    event_id: str,
    evidence_id: str,
    auth: AuthContext = Depends(require_event("EDIT_QUALITY_EVENT")),
    service: EvidenceService = Depends(get_evidence_service)
):
    await service.delete_evidence(
        tenant_id=auth.qems_tenant_id,
        project_id=project_id,
        event_id=event_id,
        evidence_id=evidence_id,
        user_id=auth.qems_user_id
    )
