import hashlib
from fastapi import HTTPException
from app.services.audit_service import AuditService
from app.services.access_policy import project_role, event_scope, FRONTLINE
import csv
import io
import json
import logging
import uuid
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.integrations.storage.supabase_adapter import report_storage
from app.models.core import Team, User, ProjectMember
from app.models.integration import ReportRun, ReportTemplate
from app.models.quality import QualityEvent, RootCause

logger = logging.getLogger(__name__)

COLUMN_LABELS: Dict[str, str] = {
    "event_number": "Error ID",
    "title": "Title",
    "severity": "Severity",
    "status": "Status",
    "process_id": "Process Area",
    "sub_process_id": "Sub-Category",
    "error_type_id": "Error Type",
    "sop_id": "SOP ID",
    "team_name": "Team",
    "owner_name": "Owner",
    "employee_name": "Employee",
    "root_cause": "Root Cause",
    "sla_status": "SLA Status",
    "sla_due_at": "SLA Due",
    "customer_impact": "Customer Impact",
    "financial_impact": "Financial Impact",
    "created_at": "Created At",
    "updated_at": "Updated At",
}

DEFAULT_STANDARD_REPORTS: List[Dict[str, Any]] = [
    {
        "name": "Quality Events Register",
        "description": "Complete register of all quality events with readable QE IDs, severity levels, workflow status, and SLA compliance.",
        "report_type": "Quality Register",
        "columns": ["event_number", "title", "severity", "status", "process_id", "sla_status", "created_at"],
        "filters": {},
    },
    {
        "name": "SLA Breaches & At-Risk Cases",
        "description": "Escalation tracker of quality events approaching or exceeding SLA response deadlines.",
        "report_type": "SLA Compliance",
        "columns": ["event_number", "title", "severity", "status", "owner_name", "sla_status", "sla_due_at"],
        "filters": {"sla_status": ["BREACHED", "AT_RISK", "WARNING"]},
    },
    {
        "name": "Critical & High Severity Incidents",
        "description": "Executive summary of Critical and High impact deviations, including customer and financial impact.",
        "report_type": "Executive Summary",
        "columns": ["event_number", "title", "severity", "status", "customer_impact", "financial_impact", "created_at"],
        "filters": {"severity": ["CRITICAL", "HIGH"]},
    },
    {
        "name": "Governance, Ownership & RCA Pack",
        "description": "Accountability export linking quality events to teams, assigned owners, root cause categories, and current status.",
        "report_type": "Governance & CAPA",
        "columns": ["event_number", "title", "team_name", "owner_name", "root_cause", "status", "updated_at"],
        "filters": {},
    },
]


def unavailable():
    raise HTTPException(404, "Report unavailable")


def checksum(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def fingerprint(template):
    return checksum([template.tenant_id, template.project_id, template.id, template.created_by,
                     template.report_type, template.columns, template.filters, template.group_by,
                     template.cron_schedule, template.recipients])


def provenance(run, template):
    return dict(project=template.project_id, template=fingerprint(template), actor=run.triggered_by,
                run=run.id, trigger=run.trigger_type, format=run.export_format)


def valid_spec(template):
    return (bool(template.columns) and all(c in COLUMN_LABELS for c in template.columns)
            and isinstance(template.filters, dict)
            and all(key in {"status", "severity", "sla_status"} and isinstance(values, list)
                    and all(isinstance(value, str) for value in values)
                    for key, values in template.filters.items()))


def usable(template):
    return valid_spec(template) and (not (template.cron_schedule or template.recipients)
                                     or template.schedule_scope == fingerprint(template))


def personal_register(tenant, project):
    spec = DEFAULT_STANDARD_REPORTS[0]
    return ReportTemplate(id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"own/{tenant}/{project}")),
                          tenant_id=tenant, project_id=project, name="My quality events",
                          description="Events you own, created or are evaluated on.",
                          report_type=spec["report_type"], columns=spec["columns"], filters={})


def csv_text(columns, rows):
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([COLUMN_LABELS[col] for col in columns])
    writer.writerows([row[col] for col in columns] for row in rows)
    return output.getvalue()


class ReportingService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_template(
        self,
        tenant_id: str,
        project_id: str,
        name: str,
        description: Optional[str],
        report_type: str,
        columns: List[str],
        filters: Dict[str, Any],
        group_by: Optional[str],
        cron_schedule: Optional[str],
        recipients: Optional[List[str]],
        created_by: Optional[str],
    ) -> ReportTemplate:
        await project_role(self.db, tenant_id, created_by, project_id, "MANAGE_REPORT")
        template = ReportTemplate(
            id=str(uuid.uuid4()),
            tenant_id=tenant_id,
            project_id=project_id,
            name=name,
            description=description,
            report_type=report_type,
            columns=columns,
            filters=filters or {},
            group_by=group_by,
            cron_schedule=cron_schedule,
            recipients=recipients,
            created_by=created_by,
        )
        if not valid_spec(template) or (recipients and not cron_schedule):
            raise HTTPException(422, "Unsupported template or recipient configuration")
        if cron_schedule:
            await self._schedule(template, created_by)
            template.schedule_scope = fingerprint(template)
        self.db.add(template)
        await self.db.commit()
        return template

    async def ensure_default_templates(
        self, tenant_id: str, project_id: str, created_by: Optional[str] = None
    ) -> List[ReportTemplate]:
        await project_role(self.db, tenant_id, created_by, project_id, "EXPORT")
        stmt = (
            select(ReportTemplate)
            .filter_by(tenant_id=tenant_id, project_id=project_id)
            .order_by(ReportTemplate.created_at.asc(), ReportTemplate.id.asc())
        )
        existing = list((await self.db.execute(stmt)).scalars().all())
        if existing:
            return existing

        for spec in DEFAULT_STANDARD_REPORTS:
            self.db.add(
                ReportTemplate(
                    id=str(uuid.uuid4()),
                    tenant_id=tenant_id,
                    project_id=project_id,
                    name=spec["name"],
                    description=spec["description"],
                    report_type=spec["report_type"],
                    columns=spec["columns"],
                    filters=spec["filters"],
                    created_by=created_by,
                )
            )
        await self.db.flush()
        seeded = list((await self.db.execute(stmt)).scalars().all())
        await self.db.commit()
        return seeded

    async def get_templates(
        self, tenant_id: str, project_id: str, created_by: Optional[str] = None
    ) -> List[ReportTemplate]:
        role = await project_role(self.db, tenant_id, created_by, project_id, "LIVE_REPORT")
        if role == FRONTLINE:
            return [personal_register(tenant_id, project_id)]
        templates = await self.ensure_default_templates(tenant_id, project_id, created_by=created_by)
        return [tpl for tpl in templates if usable(tpl)]

    async def _query_events_for_template(
        self, tenant_id: str, template: ReportTemplate, actor: str, role: str
    ) -> List[QualityEvent]:
        event_stmt = (
            select(QualityEvent)
            .where(event_scope(tenant_id, template.project_id, actor, role))
            .order_by(QualityEvent.created_at.desc(), QualityEvent.id)
            .execution_options(populate_existing=True)
        )
        filters = template.filters or {}
        if "status" in filters and filters["status"]:
            event_stmt = event_stmt.filter(QualityEvent.status.in_(filters["status"]))
        if "severity" in filters and filters["severity"]:
            event_stmt = event_stmt.filter(QualityEvent.severity.in_(filters["severity"]))
        if "sla_status" in filters and filters["sla_status"]:
            event_stmt = event_stmt.filter(QualityEvent.sla_status.in_(filters["sla_status"]))
        return list((await self.db.execute(event_stmt)).scalars().all())

    async def _collect_report_rows(
        self, tenant_id: str, template: ReportTemplate, actor: str, role: str
    ) -> Tuple[List[str], List[Dict[str, str]], List[QualityEvent]]:
        events = await self._query_events_for_template(tenant_id, template, actor, role)

        user_ids = set()
        team_ids = set()
        event_ids = set()
        for ev in events:
            event_ids.add(ev.id)
            if "owner_name" in template.columns and ev.owner_id:
                user_ids.add(ev.owner_id)
            if "employee_name" in template.columns and ev.employee_id:
                user_ids.add(ev.employee_id)
            if "team_name" in template.columns and ev.team_id:
                team_ids.add(ev.team_id)

        users_map: Dict[str, str] = {}
        if user_ids:
            u_rows = (await self.db.execute(select(User.id, User.name).join(
                ProjectMember, ProjectMember.user_id == User.id).where(
                User.tenant_id == tenant_id, User.disabled.is_(False), ProjectMember.project_id == template.project_id,
                User.id.in_(user_ids)))).all()
            users_map = {uid: uname for uid, uname in u_rows}

        teams_map: Dict[str, str] = {}
        if team_ids:
            t_rows = (await self.db.execute(select(Team.id, Team.name).where(Team.tenant_id == tenant_id, Team.id.in_(team_ids)))).all()
            teams_map = {tid: tname for tid, tname in t_rows}

        rca_map: Dict[str, str] = {}
        if event_ids and "root_cause" in template.columns:
            r_rows = (
                await self.db.execute(
                    select(RootCause.quality_event_id, RootCause.primary_category).where(
                        RootCause.tenant_id == tenant_id, RootCause.project_id == template.project_id,
                        RootCause.quality_event_id.in_(event_ids)
                    )
                )
            ).all()
            rca_map = {eid: cat for eid, cat in r_rows}

        rows: List[Dict[str, str]] = []
        for ev in events:
            row_dict: Dict[str, str] = {}
            for col in template.columns:
                if col == "event_number":
                    val = ev.event_number or f"QE-{str(ev.id)[:5].upper()}"
                elif col == "owner_name":
                    val = users_map.get(ev.owner_id, "Unassigned")
                elif col == "employee_name":
                    val = users_map.get(ev.employee_id, "Unknown")
                elif col == "team_name":
                    val = teams_map.get(ev.team_id, "")
                elif col == "root_cause":
                    val = rca_map.get(ev.id, "")
                else:
                    raw = getattr(ev, col, "")
                    if isinstance(raw, datetime):
                        val = raw.strftime("%Y-%m-%d %H:%M UTC")
                    else:
                        val = "" if raw is None else str(raw)
                row_dict[col] = val
            rows.append(row_dict)

        return list(template.columns), rows, events

    async def _template(self, tenant, project, tid):
        stmt = select(ReportTemplate).filter_by(id=tid, tenant_id=tenant, project_id=project)
        template = await self.db.scalar(stmt.with_for_update(read=True).execution_options(populate_existing=True))
        if not template or not usable(template):
            unavailable()
        return template

    async def _schedule(self, template, actor):
        if (not template.cron_schedule or not template.cron_schedule.strip() or actor != template.created_by
                or not template.recipients or any(not value for value in template.recipients)):
            unavailable()
        await project_role(self.db, template.tenant_id, actor, template.project_id, "SCHEDULE_REPORT")
        for recipient in sorted(set(template.recipients)):
            await project_role(self.db, template.tenant_id, recipient, template.project_id, "EXPORT")

    async def build_csv_export(self, tenant_id, template_id, project_id, triggered_by=None):
        role = await project_role(self.db, tenant_id, triggered_by, project_id, "LIVE_REPORT")
        if role == FRONTLINE:
            template = personal_register(tenant_id, project_id)
            if template.id != template_id:
                unavailable()
        else:
            template = await self._template(tenant_id, project_id, template_id)
        columns, rows, events = await self._collect_report_rows(tenant_id, template, triggered_by, role)
        now = datetime.now(timezone.utc)
        content = csv_text(columns, rows)
        if role != FRONTLINE:
            self.db.add(ReportRun(tenant_id=tenant_id, template_id=template.id, triggered_by=triggered_by,
                trigger_type="manual", status="completed", row_count=len(events), export_format="csv",
                started_at=now, completed_at=now))
        await AuditService().record_action(self.db, "ReportTemplate", template.id, "DOWNLOAD_CSV",
                                           triggered_by, tenant_id, project_id)
        await self.db.commit()
        slug = "".join(ch.lower() if ch.isalnum() else "-" for ch in template.name).strip("-")
        return f"{slug}-{now:%Y-%m-%d}.csv", content

    async def trigger_run(self, template_id, tenant_id, triggered_by, project_id,
                          trigger_type="manual", export_format="csv"):
        if export_format not in ("csv", "json") or trigger_type not in ("manual", "scheduled"):
            raise HTTPException(422, "Unsupported report request")
        await project_role(self.db, tenant_id, triggered_by, project_id, "EXPORT")
        template = await self._template(tenant_id, project_id, template_id)
        if trigger_type == "scheduled":
            await self._schedule(template, triggered_by)
            if template.schedule_scope != fingerprint(template):
                unavailable()
        run = ReportRun(id=str(uuid.uuid4()), tenant_id=tenant_id, template_id=template_id,
                        triggered_by=triggered_by, trigger_type=trigger_type,
                        status="pending", attempts=0, export_format=export_format)
        run.scope = provenance(run, template)
        self.db.add(run)
        await self.db.commit()
        return run

    async def _authorize(self, run, project, viewer):
        if (not run or not isinstance(run.scope, dict) or not run.triggered_by
                or not project or run.scope.get("project") != project
                or run.trigger_type not in ("manual", "scheduled") or run.export_format not in ("csv", "json")):
            unavailable()
        template = await self._template(run.tenant_id, project, run.template_id)
        if run.scope != provenance(run, template):
            unavailable()
        recipients = (template.recipients or []) if run.trigger_type == "scheduled" else []
        if viewer != run.triggered_by and viewer not in recipients:
            unavailable()
        if run.trigger_type == "scheduled":
            await self._schedule(template, run.triggered_by)
        role = await project_role(self.db, run.tenant_id, run.triggered_by, project, "EXPORT")
        return template, role

    async def _render(self, run, template, role, destination):
        columns, rows, events = await self._collect_report_rows(run.tenant_id, template, run.triggered_by, role)
        if run.export_format == "csv":
            data, mime = csv_text(columns, rows), "text/csv; charset=utf-8"
        else:
            data = json.dumps({"columns": columns, "rows": rows, "count": len(rows)}, indent=2)
            mime = "application/json"
        digest = checksum([destination, run.scope, [event.id for event in events], data])
        path = f"reports/{run.tenant_id}/{template.project_id}/{run.id}/{digest}.{run.export_format}"
        return path, data.encode("utf-8"), mime, len(rows)

    async def process_report_run(self, run_id):
        stmt = select(ReportRun).filter_by(id=run_id, status="pending", attempts=0).with_for_update()
        run = await self.db.scalar(stmt.execution_options(populate_existing=True))
        if not run:
            return
        run.started_at = datetime.now(timezone.utc)
        try:
            template, role = await self._authorize(run, (run.scope or {}).get("project"), run.triggered_by)
            storage = report_storage()
            path, data, mime, count = await self._render(run, template, role, storage.destination)
            key = await storage.upload_file(io.BytesIO(data), object_name=path,
                    content_type=mime)
            if key != path:
                unavailable()
            run.storage_key, run.row_count, run.status = key, count, "completed"
        except Exception:
            logger.warning("Report unavailable")
            run.status, run.error_detail = "failed", "Report unavailable"
            run.storage_key, run.row_count = None, None
        run.completed_at = datetime.now(timezone.utc)
        await self.db.commit()

    async def read_run(self, tenant, project, actor, run_id, *, download=False):
        await project_role(self.db, tenant, actor, project, "EXPORT")
        stmt = select(ReportRun).filter_by(id=run_id, tenant_id=tenant)
        run = await self.db.scalar(stmt.with_for_update(read=True).execution_options(populate_existing=True))
        template, role = await self._authorize(run, project, actor)
        if run.status not in {"pending", "running", "completed", "failed"}:
            unavailable()
        if not download and run.status != "completed":
            return run
        if run.status != "completed" or not run.completed_at:
            unavailable()
        try:
            storage = report_storage()
        except Exception:
            raise HTTPException(503, "Report unavailable") from None
        path, _, _, count = await self._render(run, template, role, storage.destination)
        age = datetime.now(timezone.utc) - run.completed_at
        if (path != run.storage_key or count != run.row_count
                or not timedelta(0) <= age < timedelta(hours=24) - timedelta(seconds=60)):
            unavailable()
        if not download:
            return run
        try:
            url = await storage.generate_presigned_url(path, expiration_seconds=60)
        except Exception:
            raise HTTPException(503, "Report unavailable") from None
        return {"url": url, "expires_in": 60}
