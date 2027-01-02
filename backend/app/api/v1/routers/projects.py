import re
import uuid
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func, select
from app.core.database import get_db
from app.core.roles import ALLOWED_ROLE_SET
from app.services.access_policy import ADMIN
from app.services.audit_service import AuditService
from app.api.deps.auth import get_current_user, require_permissions, require_tenant
from app.schemas.auth import AuthContext
from app.models.core import Project, ProjectMember, User
from pydantic import BaseModel

router = APIRouter()

_PROJECT_CODE_PATTERN = re.compile(r"^PRJ-(\d+)$", re.IGNORECASE)


def _default_taxonomy() -> Dict[str, Any]:
    return {
        "teams": [
            "Claims Operations",
            "Card Services",
            "Fraud & Risk",
            "Customer Care",
        ],
        "processes": {
            "Payment Verification": {
                "subCategories": ["Account Validation", "Threshold Exceedance", "Refund Processing", "Two-Factor Match"],
                "errorTypes": ["Missing Secondary Auth", "Skipped Payout Limit Check", "Incorrect Routing Number", "Failure to Read Disclaimer"],
                "defaultSop": {"id": "SOP-PAY-014", "title": "Payment Verification & Wire Thresholds v3.4"},
            },
            "Identity Authentication": {
                "subCategories": ["Voice Biometrics", "ID Document Check", "Out-of-Band Auth", "Security Questions"],
                "errorTypes": ["Unverified Caller Override", "Expired ID Acceptance", "Security Answer Hinting", "Incomplete KYC Log"],
                "defaultSop": {"id": "SOP-SEC-102", "title": "Identity & Authentication Assurance Protocol v4.1"},
            },
        },
        "root_causes": [
            "Training Gap",
            "Process Gap",
            "SOP Ambiguity",
            "System Issue",
        ],
        "sla_policies": [
            {
                "id": "SLA-POL-01",
                "name": "Standard Operational Quality SLA",
                "processArea": "All Standard Operations",
                "rebuttalWindowHours": 48,
                "qaResponseHours": 24,
                "escalationWindowHours": 24,
                "warningThresholdPercent": 75,
            }
        ],
    }


def _format_project_code(p: Project) -> str:
    return p.project_code or f"PRJ-{str(p.id)[:5].upper()}"


async def next_project_code(session: AsyncSession) -> str:
    """Return next sequential readable project ID (PRJ-10001, PRJ-10002, ...)."""
    # Reserve one number and return its predecessor to the existing label formatter.
    from sqlalchemy import text
    res = await session.execute(text("SELECT 'PRJ-' || (allocate_readable_code('PRJ') - 1)::text"))
    max_num = 10000
    for raw in res.scalars().all():
        if not raw:
            continue
        match = _PROJECT_CODE_PATTERN.match(str(raw).strip())
        if match:
            max_num = max(max_num, int(match.group(1)))
    return f"PRJ-{max_num + 1}"


def _serialize_project(p: Project) -> "ProjectResponse":
    return ProjectResponse(
        id=p.id,
        project_code=_format_project_code(p),
        name=p.name,
        description=p.description,
        tenant_id=p.tenant_id,
        taxonomy_config=p.taxonomy_config,
    )


def _merge_taxonomy(existing: Optional[Dict[str, Any]], incoming: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    base = dict(existing or _default_taxonomy())
    if not incoming:
        return base
    for key in ("teams", "processes", "root_causes", "sla_policies"):
        if key in incoming and incoming[key] is not None:
            base[key] = incoming[key]
    return base


class TaxonomyConfig(BaseModel):
    processes: Dict[str, Any]
    teams: List[str]
    root_causes: List[str]
    sla_policies: List[Dict[str, Any]]

class ProjectResponse(BaseModel):
    id: str
    project_code: Optional[str] = None
    name: str
    description: Optional[str] = None
    tenant_id: str
    taxonomy_config: Optional[Dict[str, Any]] = None

class ProjectCreate(BaseModel):
    name: str
    description: Optional[str] = None
    tenant_id: Optional[str] = None
    taxonomy_config: Optional[Dict[str, Any]] = None

class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    taxonomy_config: Optional[Dict[str, Any]] = None

@router.get("", response_model=List[ProjectResponse])
async def list_projects(
    auth_context: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """List all projects the current user has access to."""
    if not auth_context.accessible_projects:
        return []
        
    result = await session.execute(
        select(Project)
        .where(Project.tenant_id == auth_context.qems_tenant_id, Project.id.in_(auth_context.accessible_projects))
        .order_by(Project.created_at.asc(), Project.id.asc())
    )
    projects = result.scalars().all()
    
    return [_serialize_project(p) for p in projects]

@router.post("", response_model=ProjectResponse)
async def create_project(
    project_in: ProjectCreate,
    auth_context: AuthContext = Depends(require_tenant("CREATE_PROJECT")),
    session: AsyncSession = Depends(get_db)
):
    """An authorized tenant creator administers only the project created here."""
    # Ensure they specify a tenant or fallback to their current tenant
    tenant_id = project_in.tenant_id or auth_context.qems_tenant_id
    
    if tenant_id != auth_context.qems_tenant_id:
        raise HTTPException(status_code=403, detail="Not authorized to create projects")

    clean_name = (project_in.name or "").strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="Project name is required")

    project_code = await next_project_code(session)
    taxonomy = _merge_taxonomy(_default_taxonomy(), project_in.taxonomy_config)
    
    project = Project(
        id=str(uuid.uuid4()),
        project_code=project_code,
        tenant_id=tenant_id,
        name=clean_name,
        description=(project_in.description or "").strip() or None,
        taxonomy_config=taxonomy,
    )
    
    # The tenant binding is locked by require_tenant until this single commit.
    # Never accept a caller-supplied membership, role, project ID or target user.
    session.add(project)
    await session.flush()
    initial = ProjectMember(
        id=str(uuid.uuid4()), project_id=project.id,
        user_id=auth_context.qems_user_id, role=ADMIN,
    )
    session.add(initial)
    await AuditService().record_action(
        session=session, tenant_id=tenant_id, project_id=project.id,
        actor_id=auth_context.qems_user_id, action="CREATE_PROJECT_ADMIN",
        entity_type="ProjectMember", entity_id=initial.id,
        old_value=None, new_value={"user_id": initial.user_id, "role": initial.role},
    )
    await session.commit()
    await session.refresh(project)
    return _serialize_project(project)


@router.patch("/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: str,
    project_in: ProjectUpdate,
    auth_context: AuthContext = Depends(require_permissions(["MANAGE_PROJECT"])),
    session: AsyncSession = Depends(get_db)
):
    """Update a project's name, description, or taxonomy configuration."""

    # Authorization already holds SHARE. Never block upgrading two concurrent
    # readers while assigning a missing legacy label.
    from sqlalchemy.exc import DBAPIError
    try:
        project = await session.scalar(
            select(Project).filter_by(id=project_id, tenant_id=auth_context.qems_tenant_id)
            .with_for_update(nowait=True).execution_options(populate_existing=True)
        )
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) == "55P03":
            raise HTTPException(409, "Project is busy") from None
        raise
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if project_in.name is not None:
        clean_name = project_in.name.strip()
        if not clean_name:
            raise HTTPException(status_code=400, detail="Project name cannot be empty")
        project.name = clean_name

    if project_in.description is not None:
        project.description = project_in.description.strip() or None

    if project_in.taxonomy_config is not None:
        project.taxonomy_config = _merge_taxonomy(project.taxonomy_config, project_in.taxonomy_config)

    if not project.project_code:
        project.project_code = await next_project_code(session)

    await session.commit()
    await session.refresh(project)
    return _serialize_project(project)

@router.get("/{project_id}/taxonomy", response_model=TaxonomyConfig)
async def get_taxonomy(
    project_id: str,
    auth_context: AuthContext = Depends(require_permissions(["VIEW_QUALITY_EVENT"])),
    session: AsyncSession = Depends(get_db)
):
    """Get the taxonomy for a project."""
        
    result = await session.execute(select(Project).filter_by(id=project_id, tenant_id=auth_context.qems_tenant_id))
    project = result.scalars().first()
    
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
        
    config = project.taxonomy_config or {}

    if not config.get("processes"):
        config = _default_taxonomy()
    
    return TaxonomyConfig(
        processes=config.get("processes", {}),
        teams=config.get("teams", []),
        root_causes=config.get("root_causes", []),
        sla_policies=config.get("sla_policies", [])
    )

@router.get("/{project_id}/users")
async def get_project_users(
    project_id: str,
    auth_context: AuthContext = Depends(require_permissions(["VIEW_QUALITY_EVENT"])),
    session: AsyncSession = Depends(get_db)
):
    """List all users who have access to this project, along with their roles."""
        
    # Count before filtering role names so an invalid duplicate cannot look valid.
    roster = (
        select(ProjectMember.user_id, func.min(ProjectMember.role).label("project_role"))
        .where(ProjectMember.project_id == project_id)
        .group_by(ProjectMember.user_id)
        .having(func.count() == 1)
        .subquery()
    )
    result = await session.execute(
        select(User.id, User.name, User.email, roster.c.project_role)
        .join(roster, roster.c.user_id == User.id)
        .where(User.tenant_id == auth_context.qems_tenant_id, User.disabled.is_(False),
               roster.c.project_role.in_(ALLOWED_ROLE_SET))
        .order_by(User.name, User.id)
    )
    return [dict(row) for row in result.mappings()]


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: str,
    auth_context: AuthContext = Depends(require_permissions(["MANAGE_PROJECT"])),
    session: AsyncSession = Depends(get_db)
):
    """Delete a project."""
        
    project_res = await session.execute(select(Project).filter_by(id=project_id, tenant_id=auth_context.qems_tenant_id))
    project = project_res.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
        
    await session.delete(project)
    await session.commit()
    return None
