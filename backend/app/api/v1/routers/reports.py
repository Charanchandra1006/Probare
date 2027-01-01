from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, status
from fastapi.responses import StreamingResponse
import io
from pydantic import BaseModel
from typing import Dict, Any, List, Optional
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps.auth import require_permissions
from app.schemas.auth import AuthContext
from app.core.database import get_db, AsyncSessionLocal
from app.services.reporting_service import ReportingService


router = APIRouter(prefix="/projects/{project_id}/reports", tags=["Reporting"])

# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class ReportTemplateCreate(BaseModel):
    name: str
    description: Optional[str] = None
    report_type: str
    columns: List[str]
    filters: Dict[str, Any] = {}
    group_by: Optional[str] = None
    cron_schedule: Optional[str] = None
    recipients: Optional[List[str]] = []

class ReportTemplateResponse(BaseModel):
    id: str
    name: str
    description: Optional[str]
    report_type: str
    columns: List[str]
    filters: Dict[str, Any]
    cron_schedule: Optional[str]

    class Config:
        from_attributes = True

class ReportRunTrigger(BaseModel):
    export_format: str = "csv"

class ReportRunResponse(BaseModel):
    id: str
    template_id: str
    status: str
    export_format: str
    storage_key: Optional[str] = None
    error_detail: Optional[str] = None

    class Config:
        from_attributes = True

# ---------------------------------------------------------------------------
# Dependencies
# ---------------------------------------------------------------------------

def get_reporting_service(db: AsyncSession = Depends(get_db)) -> ReportingService:
    return ReportingService(db)

# ---------------------------------------------------------------------------
async def _process(run_id):
    async with AsyncSessionLocal() as db:
        await ReportingService(db).process_report_run(run_id)


def _public(run):
    return ReportRunResponse(id=run.id, template_id=run.template_id, status=run.status,
        export_format=run.export_format, error_detail="Report unavailable" if run.status == "failed" else None)


# Endpoints
# ---------------------------------------------------------------------------

@router.post("/templates", response_model=ReportTemplateResponse, status_code=status.HTTP_201_CREATED)
async def create_report_template(
    project_id: str,
    req: ReportTemplateCreate,
    auth: AuthContext = Depends(require_permissions(["MANAGE_REPORT"])),
    service: ReportingService = Depends(get_reporting_service)
):
    """Creates a new report template."""
        
    return await service.create_template(
        tenant_id=auth.qems_tenant_id,
        project_id=project_id,
        name=req.name,
        description=req.description,
        report_type=req.report_type,
        columns=req.columns,
        filters=req.filters,
        group_by=req.group_by,
        cron_schedule=req.cron_schedule,
        recipients=req.recipients,
        created_by=auth.qems_user_id
    )

@router.get("/templates", response_model=List[ReportTemplateResponse])
async def get_report_templates(
    project_id: str,
    auth: AuthContext = Depends(require_permissions(["LIVE_REPORT"])),
    service: ReportingService = Depends(get_reporting_service)
):
    """Return the personal register or the authorized project catalogue."""
        
    return await service.get_templates(
        tenant_id=auth.qems_tenant_id,
        project_id=project_id,
        created_by=auth.qems_user_id,
    )


@router.get("/templates/{template_id}/download")
async def download_report_csv(
    project_id: str,
    template_id: str,
    auth: AuthContext = Depends(require_permissions(["LIVE_REPORT"])),
    service: ReportingService = Depends(get_reporting_service),
):
    """Generate and stream a live CSV report for the selected template."""
    try:
        filename, csv_text = await service.build_csv_export(
            tenant_id=auth.qems_tenant_id,
            template_id=template_id,
            project_id=project_id,
            triggered_by=auth.qems_user_id,
        )
    except ValueError:
        raise HTTPException(status_code=404, detail="Report unavailable") from None

    return StreamingResponse(
        io.BytesIO(csv_text.encode("utf-8")),
        media_type="text/csv; charset=utf-8",
        headers={"Cache-Control": "private, no-store", "Content-Disposition": f'attachment; filename="{filename}"'},
    )

@router.post("/templates/{template_id}/run", response_model=ReportRunResponse, status_code=status.HTTP_202_ACCEPTED)
async def trigger_report_run(
    project_id: str,
    template_id: str,
    req: ReportRunTrigger,
    background_tasks: BackgroundTasks,
    auth: AuthContext = Depends(require_permissions(["EXPORT"])),
    service: ReportingService = Depends(get_reporting_service)
):
    """Triggers an on-demand report run."""
        
    try:
        run = await service.trigger_run(
            project_id=project_id,
            template_id=template_id,
            tenant_id=auth.qems_tenant_id,
            triggered_by=auth.qems_user_id,
            export_format=req.export_format
        )
        # Process in background
        background_tasks.add_task(_process, run.id)
        return _public(run)
    except ValueError:
        raise HTTPException(status_code=404, detail="Report unavailable") from None

@router.get("/runs/{run_id}", response_model=ReportRunResponse)
async def get_report_run(
    project_id: str,
    run_id: str,
    auth: AuthContext = Depends(require_permissions(["EXPORT"])),
    service: ReportingService = Depends(get_reporting_service)
):
    return _public(await service.read_run(auth.qems_tenant_id, project_id, auth.qems_user_id, run_id))


@router.get("/runs/{run_id}/download")
async def download_artifact(
    project_id: str,
    run_id: str,
    auth: AuthContext = Depends(require_permissions(["EXPORT"])),
    service: ReportingService = Depends(get_reporting_service)
):
    from fastapi.responses import JSONResponse
    data = await service.read_run(auth.qems_tenant_id, project_id, auth.qems_user_id, run_id, download=True)
    return JSONResponse(data, headers={"Cache-Control": "private, no-store"})
