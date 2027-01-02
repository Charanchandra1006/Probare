import hashlib
from app.services.access_policy import project_role, require_member, tenant_reference
from app.models.core import Team
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from app.services.idempotency import claim, complete

from app.api.deps.auth import get_current_user
from app.core.database import get_db
from app.models.integration import SyncHistoryLog
from app.models.quality import QualityEvent
from app.schemas.auth import AuthContext
from app.services.quality_event_service import QualityEventService

router = APIRouter()


class SyncPushRequestItem(BaseModel):
    entity_type: str
    entity_local_id: str
    operation: str
    payload_json: str
    idempotency_key: str


class SyncPushRequest(BaseModel):
    items: List[SyncPushRequestItem]


class SyncPushResponseItem(BaseModel):
    idempotency_key: str
    success: bool
    server_id: Optional[str] = None
    server_version: Optional[int] = None
    error: Optional[str] = None
    conflict: Optional[bool] = False


class SyncPushResponse(BaseModel):
    results: List[SyncPushResponseItem]


class SyncChangesResponse(BaseModel):
    server_time: datetime
    changes: Dict[str, Dict[str, List[Any]]]
    has_more: bool
    next_cursor: Optional[str] = None


def _json_safe_event_snapshot(event: QualityEvent) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for col in event.__table__.columns:
        val = getattr(event, col.name, None)
        out[col.name] = val.isoformat() if isinstance(val, datetime) else val
    return out


@router.get("/changes", response_model=SyncChangesResponse)
async def get_sync_changes(
    since: Optional[datetime] = None,
    entity_types: str = Query("quality_error,rebuttal,evidence"),
    limit: int = Query(100, ge=1, le=500),
    cursor: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    auth_context: AuthContext = Depends(get_current_user),
):
    """
    Delta sync endpoint (Section 4.3).
    Returns server-side changes since the last sync, scoped to the caller's Data Scope across accessible projects.
    """
    server_time = datetime.now(timezone.utc)
    requested_types = [et.strip() for et in entity_types.split(",") if et.strip()]
    changes = {et: {"upserts": [], "deletes": []} for et in requested_types}

    has_more = False
    next_cursor_iso: Optional[str] = None

    if "quality_error" in requested_types and auth_context.accessible_projects:
        event_svc = QualityEventService()
        parsed_cursor: Optional[datetime] = None
        if cursor:
            try:
                parsed_cursor = datetime.fromisoformat(cursor.replace("Z", "+00:00"))
            except ValueError:
                parsed_cursor = None

        since_aware: Optional[datetime] = None
        if since:
            since_aware = since if since.tzinfo else since.replace(tzinfo=timezone.utc)

        aggregated_events: List[QualityEvent] = []
        remaining = limit
        for proj_id in auth_context.accessible_projects:
            if remaining <= 0:
                has_more = True
                break
            filters: Dict[str, Any] = {}
            if since_aware:
                filters["updated_since"] = since_aware
            events, _, proj_next_cursor = await event_svc.list_events(
                session=db,
                tenant_id=auth_context.qems_tenant_id,
                project_id=proj_id,
                filters=filters,
                limit=remaining,
                cursor=parsed_cursor,
                auth_context=auth_context,
            )
            aggregated_events.extend(events)
            remaining -= len(events)
            if proj_next_cursor is not None:
                has_more = True
                next_cursor_iso = proj_next_cursor.isoformat()

        if aggregated_events:
            enriched = await event_svc.enrich_events(db, aggregated_events)
            changes["quality_error"]["upserts"].extend(enriched)

    return SyncChangesResponse(
        server_time=server_time,
        changes=changes,
        has_more=has_more,
        next_cursor=next_cursor_iso,
    )


@router.post("/push", response_model=SyncPushResponse)
async def push_sync_changes(
    request: SyncPushRequest,
    db: AsyncSession = Depends(get_db),
    auth_context: AuthContext = Depends(get_current_user),
):
    """
    Batched outbox push endpoint.
    Processes offline mutations idempotently with Optimistic Concurrency Control and SyncHistoryLog auditing.
    """
    results: List[SyncPushResponseItem] = []
    svc = QualityEventService()

    for item in request.items:
        try:
            payload = json.loads(item.payload_json)
            if not isinstance(payload, dict) or item.entity_type != "quality_error" or item.operation not in ("create", "update"):
                raise ValueError("Invalid sync operation")
            target_project = payload.get("project_id")
            actor, tenant = auth_context.qems_user_id, auth_context.qems_tenant_id
            capability = "CREATE_QUALITY_EVENT" if item.operation == "create" else "EDIT_QUALITY_EVENT"
            await project_role(db, tenant, actor, target_project, capability)
            key = [tenant, actor, target_project, item.operation, item.entity_local_id, item.idempotency_key]
            scoped_idem_key = "sync:" + hashlib.sha256(json.dumps(key).encode()).hexdigest()
            payload_hash = hashlib.sha256(item.payload_json.encode()).hexdigest()
            if not item.idempotency_key.strip():
                raise ValueError("Missing sync key")
            existing_idem = await claim(db, scoped_idem_key, payload_hash)
            if existing_idem:
                await db.commit()
                results.append(SyncPushResponseItem(**existing_idem.response_body))
                continue

            server_id: Optional[str] = item.entity_local_id
            server_version: Optional[int] = None
            conflict = False

            if item.entity_type == "quality_error":
                if item.operation == "create":
                    for field in ("owner_id", "employee_id"):
                        await require_member(db, tenant, target_project, payload.get(field) or actor)
                    await tenant_reference(db, auth_context, Team, payload.get("team_id"))
                    if payload.get("status", "Logged") not in ("Draft", "Logged"):
                        raise ValueError("Invalid initial status")
                    event_num = await svc.next_event_number(db)
                    created_event = svc.create_event(
                        session=db,
                        tenant_id=auth_context.qems_tenant_id,
                        project_id=target_project,
                        title=payload.get("title") or "Offline Quality Event",
                        description=payload.get("description") or "",
                        employee_id=payload.get("employee_id") or auth_context.qems_user_id,
                        team_id=payload.get("team_id") or "",
                        process_id=payload.get("process_id") or "General",
                        sub_process_id=payload.get("sub_process_id") or "",
                        error_type_id=payload.get("error_type_id") or "",
                        sop_id=payload.get("sop_id") or "SOP-GEN-001",
                        severity=payload.get("severity") or "MEDIUM",
                        owner_id=payload.get("owner_id") or auth_context.qems_user_id,
                        created_by_id=auth_context.qems_user_id,
                        customer_impact=payload.get("customer_impact") or "None",
                        status=payload.get("status") or "Logged",
                        financial_impact=payload.get("financial_impact"),
                        compliance_impact=payload.get("compliance_impact"),
                        expected_outcome=payload.get("expected_outcome"),
                        actual_outcome=payload.get("actual_outcome"),
                        event_number=event_num,
                    )
                    await db.flush()
                    server_id = created_event.id
                    server_version = created_event.version

                elif item.operation == "update":
                    client_version = int(payload.get("_server_version") or 0)
                    current_event = await svc.get_event(
                        db,
                        item.entity_local_id, project_id=target_project,
                        tenant_id=auth_context.qems_tenant_id,
                        auth_context=auth_context, lock=True,
                    )
                    if not current_event:
                        raise ValueError(f"QualityEvent {item.entity_local_id} not found")

                    content_fields = [
                        "title",
                        "description",
                        "customer_impact",
                        "financial_impact",
                        "compliance_impact",
                    ]
                    updatable_fields = content_fields + ["sop_id", "process_id", "sub_process_id", "error_type_id"]

                    if current_event.version != client_version:
                        # Server wins for workflow-critical fields; preserve audit trail in SyncHistoryLog.
                        server_snapshot = _json_safe_event_snapshot(current_event)
                        log = SyncHistoryLog(
                            tenant_id=auth_context.qems_tenant_id,
                            project_id=current_event.project_id,
                            entity_type="quality_error",
                            entity_id=current_event.id,
                            superseded_local_version=payload,
                            server_winning_version=server_snapshot,
                            conflict_reason="Concurrent modification detected on update",
                            resolved_by_user_id=auth_context.qems_user_id,
                        )
                        db.add(log)
                        conflict = True
                        server_id = current_event.id
                        server_version = current_event.version
                    else:
                        updates = {
                            k: payload[k]
                            for k in updatable_fields
                            if k in payload
                        }
                        if updates:
                            svc.update_event(
                                db,
                                current_event,
                                expected_version=current_event.version,
                                updates=updates,
                            )
                        server_id = current_event.id
                        server_version = current_event.version
                else:
                    raise ValueError(f"Unsupported sync operation: {item.operation}")

            if not conflict and (item.operation == "create" or updates):
                from app.services.audit_service import AuditService
                await AuditService().record_action(
                    db, "QualityEvent", server_id, item.operation.upper(), actor, tenant,
                    target_project, new_value={"version": server_version},
                )
            res_item = SyncPushResponseItem(
                idempotency_key=item.idempotency_key,
                success=True,
                server_id=server_id,
                server_version=server_version,
                conflict=conflict,
            )
            await complete(db, scoped_idem_key, payload_hash, 200, res_item.model_dump())
            await db.commit()
            results.append(res_item)

        except Exception:
            await db.rollback()
            results.append(
                SyncPushResponseItem(
                    idempotency_key=item.idempotency_key,
                    success=False,
                    error="Sync operation denied or invalid",
                )
            )

    return SyncPushResponse(results=results)
