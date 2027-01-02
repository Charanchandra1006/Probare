from app.services.access_policy import allow_transition, member_id, project_role, deny, event_scope
from fastapi import HTTPException
import uuid
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.models.integration import BulkOperationJob, BulkOperationItem
from app.models.quality import QualityEvent
from app.domain.exceptions import QEMSBusinessError
from app.services.audit_service import AuditService
from app.services.workflow_service import WorkflowService

logger = logging.getLogger(__name__)

class BulkService:
    def __init__(self, db: AsyncSession, audit_service: AuditService, workflow_service: WorkflowService):
        self.db = db
        self.audit_service = audit_service
        self.workflow_service = workflow_service

    async def submit(self, key, **kwargs):
        from app.services.idempotency import claim, operation
        tenant, actor, project = kwargs["tenant_id"], kwargs["submitted_by"], kwargs["project_id"]
        capability = "EXPORT" if kwargs["operation_type"] == "export" else "EDIT_QUALITY_EVENT"
        await project_role(self.db, tenant, actor, project, capability)
        intent = operation(tenant, project, actor, "bulk", None, key, kwargs)
        existing = await claim(self.db, *intent)
        if existing:
            job = await self.db.scalar(select(BulkOperationJob).filter_by(
                tenant_id=tenant, project_id=project, submitted_by=actor, id=existing.response_body["id"]
            ))
            if not job:
                deny()
            return job, True
        return await self.create_job(**kwargs, intent=intent), False

    async def create_job(self, tenant_id: str, project_id: str, operation_type: str, submitted_by: str, filter_criteria: Dict[str, Any], operation_payload: Dict[str, Any], *, intent=None) -> BulkOperationJob:
        if operation_type not in {"export", "assign", "status_update"}:
            deny()
        capability = "EXPORT" if operation_type == "export" else "EDIT_QUALITY_EVENT"
        role = await project_role(self.db, tenant_id, submitted_by, project_id, capability)
        if operation_type == "export" and (set(filter_criteria) - {"id", "ids", "status"} or
                any(not isinstance(v, list) or not v or not all(isinstance(i, str) for i in v)
                    for v in filter_criteria.values())):
            raise HTTPException(422, "Unsupported export filter")
        if operation_type == "assign":
            operation_payload = dict(operation_payload, assignee_id=await member_id(
                self.db, tenant_id, project_id, operation_payload.get("assignee_id")))
        job_id = str(uuid.uuid4())
        
        # 1. Evaluate filter_criteria to get the target event IDs
        stmt = select(QualityEvent).where(event_scope(tenant_id, project_id, submitted_by, role))
            
        if "id" in filter_criteria and filter_criteria["id"]:
            stmt = stmt.filter(QualityEvent.id.in_(filter_criteria["id"]))
        if "ids" in filter_criteria and filter_criteria["ids"]:
            stmt = stmt.filter(QualityEvent.id.in_(filter_criteria["ids"]))
        if "status" in filter_criteria and filter_criteria["status"]:
            stmt = stmt.filter(QualityEvent.status.in_(filter_criteria["status"]))
            
        events = (await self.db.execute(stmt)).scalars().all()
        target_ids = {e.id: e.version for e in events}
        
        job = BulkOperationJob(
            id=job_id,
            tenant_id=tenant_id,
            project_id=project_id,
            operation_type=operation_type,
            submitted_by=submitted_by,
            filter_criteria=filter_criteria,
            operation_payload=operation_payload,
            total_count=len(target_ids),
            status="pending", attempts=0
        )
        self.db.add(job)
        await self.db.flush()  # Items reference a job without an ORM relationship.
        
        # Pre-create pending items
        for eid in target_ids:
            item = BulkOperationItem(
                id=str(uuid.uuid4()),
                tenant_id=tenant_id,
                job_id=job_id,
                entity_id=eid,
                expected_version=target_ids[eid] if operation_type != "export" else None,
                success=False # default
            )
            self.db.add(item)
            
        if intent:
            from app.services.idempotency import complete
            await complete(self.db, *intent, 202, {"id": job.id})
        await self.db.commit()
        await self.db.refresh(job)
        return job

    async def process_job(self, job_id: str):
        """Explicit single-session execution for callers holding a pending row."""
        job = await self.db.scalar(select(BulkOperationJob).filter_by(id=job_id, status="pending")
                                   .with_for_update().execution_options(populate_existing=True))
        if job and job.attempts == 0:
            job.started_at = datetime.now(timezone.utc)
            await self.process_batch(job, limit=None)
            await self.db.commit()

    async def process_batch(self, job, limit=25):
        """Caller holds the job lock through the item, audit and counter commit."""
        items_stmt = (select(BulkOperationItem).filter_by(job_id=job.id, tenant_id=job.tenant_id,
                      success=False, error_detail=None).order_by(BulkOperationItem.id).limit(limit))
        items = (await self.db.execute(items_stmt)).scalars().all()
        
        capability = "EXPORT" if job.operation_type == "export" else "EDIT_QUALITY_EVENT"
        for item in items:
            try:
                role = await project_role(self.db, job.tenant_id, job.submitted_by, job.project_id, capability)
            except HTTPException:
                job.status = "failed"
                job.completed_at = datetime.now(timezone.utc)
                return
            event = await self.db.scalar(select(QualityEvent).where(
                QualityEvent.id == item.entity_id, event_scope(job.tenant_id, job.project_id, job.submitted_by, role)
            ).with_for_update().execution_options(populate_existing=True))
            if not event or item.entity_type != "quality_error":
                item.error_detail = "Event not found"
                item.success = False
                job.failure_count += 1
                job.processed_count += 1
                continue
                
            old_val = {}
            new_val = {}
            try:
                async with self.db.begin_nested():
                    if item.expected_version is not None and item.expected_version != event.version:
                        raise ValueError("Concurrent modification")
                    if job.operation_type == "status_update":
                        target_status = job.operation_payload.get("target_status")
                        await allow_transition(self.db, event, job.submitted_by, target_status)
                        old_val = {"status": event.status}

                        # Use workflow service to ensure transitions are valid and side effects fire
                        await self.workflow_service.transition_event(
                            session=self.db,
                            event=event,
                            target_state=target_status,
                            actor_id=job.submitted_by,
                            expected_version=event.version,
                            reason=f"Bulk Operation {job.id}"
                        )
                        new_val = {"status": event.status}

                    elif job.operation_type == "assign":
                        assignee_id = await member_id(self.db, job.tenant_id, job.project_id,
                                                      job.operation_payload.get("assignee_id"))
                        old_val = {"assignee_id": event.owner_id}
                        event.owner_id = assignee_id
                        event.version += 1
                        new_val = {"assignee_id": assignee_id}

                    elif job.operation_type == "export":
                        # This API returns authorized event IDs through /items only.
                        # Stored CSV and JSON belong to reporting_service.
                        item.error_detail = None
                    else:
                        raise ValueError(f"Unknown operation type: {job.operation_type}")

                    item.success = True
                    item.old_value = old_val
                    item.new_value = new_val

                    # Write individual audit record per spec Section 12
                    if job.operation_type in ["status_update", "assign"]:
                        await self.audit_service.record_action(
                            session=self.db,
                            tenant_id=job.tenant_id,
                            project_id=job.project_id,
                            entity_type="QualityEvent",
                            entity_id=event.id,
                            action=f"BULK_{job.operation_type.upper()}",
                            actor_id=job.submitted_by,
                            old_value=old_val,
                            new_value=new_val
                        )
                job.success_count += 1
            except (HTTPException, ValueError, QEMSBusinessError):
                item.success = False
                item.error_detail = "Operation denied or failed"
                job.failure_count += 1
                
            job.processed_count += 1
        if job.processed_count < job.total_count:
            if not items:
                raise RuntimeError("Incomplete item ledger")
            job.status = "pending"
            job.attempts = 0
            return

        job.completed_at = datetime.now(timezone.utc)
        if job.failure_count == 0:
            job.status = "completed"
        elif job.success_count == 0:
            job.status = "failed"
        else:
            job.status = "partial"
