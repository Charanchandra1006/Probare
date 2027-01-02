"""Concurrent transactions on the migrated lab database."""

import asyncio

import pytest
from sqlalchemy import select, func
from sqlalchemy.orm.exc import StaleDataError

from app.api.v1.routers.quality_events import get_workflow_service
from app.domain.exceptions import ConcurrentModificationError
from app.models.integration import AuditEvent, OutboxEvent, TimelineEvent
from app.models.quality import QualityEvent


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [None, "Under Review", "Closed"])
async def test_one_writer(TestingSessionLocal, setup_ai_test_data, db_session, status):
    seed = setup_ai_test_data["event"]
    seed.status = status or "Logged"
    await db_session.commit()
    barrier = asyncio.Barrier(2)

    async def write(value):
        async with TestingSessionLocal() as db:
            event = await db.get(QualityEvent, seed.id)
            assert event.version == seed.version
            await barrier.wait()
            service = get_workflow_service()
            try:
                if status:
                    await service.transition_event(
                        db,
                        event,
                        "Closed" if status != "Closed" else "Under Review",
                        event.owner_id,
                        seed.version,
                        value,
                    )
                else:
                    service.event_service.update_event(
                        db, event, seed.version, {"title": value}
                    )
                await db.commit()
                return value
            except (ConcurrentModificationError, StaleDataError):
                await db.rollback()
                return None

    results = await asyncio.wait_for(
        asyncio.gather(write("first"), write("second")), 15
    )
    assert results.count(None) == 1
    original = seed.version
    await db_session.refresh(seed)
    assert seed.version == original + 1
    if not status:
        assert seed.title == next(v for v in results if v)
    for field in (
        AuditEvent.entity_id,
        OutboxEvent.aggregate_id,
        TimelineEvent.quality_event_id,
    ):
        assert await db_session.scalar(
            select(func.count()).where(field == seed.id)
        ) == int(bool(status))


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["QE", "PRJ", "CAL"])
async def test_parallel_allocations(kind, TestingSessionLocal, setup_ai_test_data):
    from datetime import datetime, timezone
    from app.models.core import Project
    from app.models.calibration import CalibrationSession
    from app.api.v1.routers.projects import next_project_code
    from app.api.v1.routers.calibrations import next_calibration_code

    seed = setup_ai_test_data["event"]
    barrier = asyncio.Barrier(5)
    allocate = {
        "QE": get_workflow_service().event_service.next_event_number,
        "PRJ": next_project_code,
        "CAL": next_calibration_code,
    }[kind]

    async def create():
        async with TestingSessionLocal() as db:
            await barrier.wait()
            code = await allocate(db)
            if kind == "PRJ":
                row = Project(project_code=code, name=code, tenant_id=seed.tenant_id)
            elif kind == "CAL":
                row = CalibrationSession(
                    session_code=code,
                    title=code,
                    tenant_id=seed.tenant_id,
                    scheduled_date=datetime.now(timezone.utc),
                    project_id=seed.project_id,
                    process_id="general",
                    status="Completed",
                )
            else:
                row = QualityEvent(
                    event_number=code,
                    **{
                        c.name: getattr(seed, c.name)
                        for c in QualityEvent.__table__.columns
                        if c.name
                        not in {"id", "event_number", "created_at", "updated_at"}
                    },
                )
            db.add(row)
            await db.commit()
            return code

    codes = await asyncio.wait_for(asyncio.gather(*(create() for _ in range(5))), 20)
    assert len(set(codes)) == 5
    assert all(
        code.startswith(kind + "-") and int(code.split("-")[1]) > 10000
        for code in codes
    )
    async with TestingSessionLocal() as db:
        candidate = await allocate(db)
        await db.rollback()
        assert await allocate(db) == candidate


@pytest.mark.asyncio
async def test_parallel_create_retry_and_conflict(
    client, setup_ai_test_data, db_session
):
    from app.models.integration import Notification

    seed = setup_ai_test_data["event"]
    url = f"/api/v1/projects/{seed.project_id}/quality-events"
    headers = {
        "Authorization": f"Bearer dev_{seed.owner_id}",
        "Idempotency-Key": "same-intent",
    }
    body = {
        "title": "parallel",
        "severity": "High",
        "team_id": seed.team_id,
        "description": "synthetic",
        "employee_id": seed.employee_id,
        "status": "Logged",
    }
    responses = await asyncio.gather(
        *(client.post(url, headers=headers, json=body) for _ in range(3))
    )
    assert [r.status_code for r in responses] == [201] * 3
    assert len({r.json()["id"] for r in responses}) == 1
    event_id = responses[0].json()["id"]
    assert (
        await db_session.scalar(
            select(func.count()).where(Notification.link == event_id)
        )
        == 1
    )
    assert (
        await db_session.scalar(
            select(func.count()).where(
                OutboxEvent.aggregate_id == event_id,
                OutboxEvent.event_type == "SEND_EMAIL",
            )
        )
        == 1
    )
    assert (
        await client.post(url, headers=headers, json=dict(body, title="changed"))
    ).status_code == 409
    version = responses[0].json()["version"]
    url += "/" + event_id
    update = {"title": "new", "expected_version": version}
    first = await client.patch(url, headers=headers, json=update)
    assert first.status_code == 200 and first.json()["version"] == version + 1
    assert (await client.patch(url, headers=headers, json=update)).status_code == 200
    stale = await client.patch(
        url, headers={**headers, "Idempotency-Key": "other"}, json=update
    )
    assert (
        stale.status_code == 409
        and stale.json()["error"]["code"] == "CONCURRENT_MODIFICATION"
    )


@pytest.mark.asyncio
async def test_sync_bulk_and_rca(client, db_session, setup_ai_test_data):
    import json
    from app.api.v1.routers.bulk import get_bulk_service
    from app.models.integration import BulkOperationJob, SyncHistoryLog
    from app.models.quality import RootCause

    seed = setup_ai_test_data["event"]
    headers = {
        "Authorization": f"Bearer dev_{seed.owner_id}",
        "Idempotency-Key": "intent",
    }
    bulk = get_bulk_service(db_session)
    args = dict(
        tenant_id=seed.tenant_id,
        project_id=seed.project_id,
        operation_type="assign",
        submitted_by=seed.owner_id,
        filter_criteria={"ids": [seed.id]},
        operation_payload={"assignee_id": seed.owner_id},
    )
    job, replay = await bulk.submit("intent", **args)
    assert not replay
    same, replay = await bulk.submit("intent", **args)
    assert replay and same.id == job.id
    await db_session.commit()

    async def sync(key):
        item = {
            "operation": "update",
            "entity_type": "quality_error",
            "entity_local_id": seed.id,
            "payload_json": json.dumps(
                {
                    "project_id": seed.project_id,
                    "_server_version": seed.version,
                    "title": key,
                }
            ),
            "idempotency_key": key,
        }
        response = await client.post(
            "/api/v1/sync/push", headers=headers, json={"items": [item]}
        )
        return response.json()["results"][0]

    first, retry, other = await asyncio.gather(sync("a"), sync("a"), sync("b"))
    assert first == retry and first["success"] and other["success"]
    assert first["conflict"] != other["conflict"]
    assert (
        await db_session.scalar(
            select(func.count()).where(SyncHistoryLog.entity_id == seed.id)
        )
        == 1
    )
    await bulk.process_job(job.id)
    assert (await db_session.get(BulkOperationJob, job.id)).failure_count == 1
    await db_session.refresh(seed)
    assert seed.version == 2
    url = f"/api/v1/projects/{seed.project_id}/quality-events/{seed.id}/rca"
    data = {"primaryCategory": "Process", "expected_version": 2}
    responses = await asyncio.gather(
        *(client.post(url, headers=headers, json=data) for _ in range(2))
    )
    assert [r.status_code for r in responses] == [201, 201]
    assert responses[0].json() == responses[1].json()
    assert (
        await db_session.scalar(
            select(func.count()).where(RootCause.quality_event_id == seed.id)
        )
        == 1
    )
    await db_session.refresh(seed)
    assert seed.version == 3


@pytest.mark.asyncio
async def test_abandoned_claim_and_actor_isolation(
    TestingSessionLocal, setup_ai_test_data
):
    from app.services.idempotency import claim, complete, operation
    from fastapi import HTTPException

    seed = setup_ai_test_data["event"]

    def intent(actor, project):
        return operation(
            seed.tenant_id, project, actor, "create", None, "retry", {"title": "one"}
        )

    original = intent(seed.owner_id, seed.project_id)
    async with TestingSessionLocal() as db:
        assert await claim(db, *original) is None
        # Simulate connection loss without explicit rollback or completion.
        await (await db.connection()).invalidate()
    async with TestingSessionLocal() as db:
        assert await claim(db, *original) is None
        await complete(db, *original, 201, {"id": seed.id})
        await db.commit()
        assert (await claim(db, *original)).response_body == {"id": seed.id}
        with pytest.raises(HTTPException) as conflict:
            await claim(db, original[0], "changed")
        assert conflict.value.status_code == 409
        assert await claim(db, *intent("other", seed.project_id)) is None
        assert await claim(db, *intent(seed.owner_id, "other")) is None


@pytest.mark.asyncio
async def test_sla_stop_excludes_worker(
    TestingSessionLocal, setup_ai_test_data, db_session
):
    from datetime import datetime, timezone, timedelta
    from app.models.meta import SLAPolicy
    from app.models.quality import SLAClock
    from app.services.sla_service import SLAService

    seed = setup_ai_test_data["event"]
    start = datetime.now(timezone.utc) - timedelta(hours=3)
    from app.models.meta import Process

    process = Process(tenant_id=seed.tenant_id, name="Fixture")
    db_session.add(process)
    await db_session.flush()
    policy = SLAPolicy(
        tenant_id=seed.tenant_id,
        process_id=process.id,
        stage="Review",
        duration_minutes=5,
        use_working_hours="calendar",
        effective_from=start,
        warning_threshold_pct=80,
    )
    db_session.add(policy)
    await db_session.flush()
    clock = SLAClock(
        tenant_id=seed.tenant_id,
        project_id=seed.project_id,
        quality_event_id=seed.id,
        stage="Review",
        started_at=start,
        sla_policy_id=policy.id,
    )
    db_session.add(clock)
    await db_session.commit()
    await SLAService.stop_clock(db_session, seed.id, "Review")
    async with TestingSessionLocal() as worker:
        await asyncio.wait_for(
            SLAService.process_active_clocks(worker, seed.tenant_id), 5
        )
        await worker.commit()
    await db_session.commit()
    await db_session.refresh(clock)
    assert clock.status == "completed" and clock.breached_at is None


@pytest.mark.asyncio
async def test_delivery_retry(
    client, db_session, setup_ai_test_data, monkeypatch, TestingSessionLocal
):
    from app.services.email_service import EmailService
    from app.workers.outbox_worker import OutboxWorker
    from app.models.integration import Notification
    from app.services.notification_service import NotificationService

    seed = setup_ai_test_data["event"]
    user = setup_ai_test_data["user"]
    user.email = f"{user.id}@example.invalid"
    await db_session.commit()
    url = f"/api/v1/projects/{seed.project_id}/quality-events"
    headers = {
        "Authorization": f"Bearer dev_{seed.owner_id}",
        "Idempotency-Key": "recover",
    }
    body = {
        "title": "synthetic",
        "severity": "High",
        "employee_id": user.id,
        "team_id": seed.team_id,
    }
    with monkeypatch.context() as m:

        async def crash(*args, **kwargs):
            raise RuntimeError("simulated failure")

        m.setattr(NotificationService, "notify_evaluated_employee", crash)
        assert (await client.post(url, headers=headers, json=body)).status_code == 500
    assert (
        await db_session.scalar(
            select(func.count()).where(QualityEvent.project_id == seed.project_id)
        )
        == 1
    )
    response = await client.post(url, headers=headers, json=body)
    assert response.status_code == 201
    event_id = response.json()["id"]
    audit = await db_session.scalar(select(AuditEvent).filter_by(entity_id=event_id))
    assert audit.request_id == response.headers["x-request-id"] and audit.transaction_id
    sent = []

    async def fake(**kwargs):
        if kwargs["to_email"] == user.email:
            sent.append(kwargs["to_email"])
            if len(sent) == 1:
                raise RuntimeError("stub outage")
        return True, "stub", None

    monkeypatch.setattr(EmailService, "send_email_detailed", fake)

    async def consume():
        async with TestingSessionLocal() as worker:
            await OutboxWorker().process_outbox_queue(worker)
            await worker.commit()

    await asyncio.gather(consume(), consume())
    row = await db_session.scalar(
        select(OutboxEvent).filter_by(aggregate_id=event_id, event_type="SEND_EMAIL")
    )
    assert row.status == "PENDING" and row.retry_count == 1 and row.next_attempt_at
    row.next_attempt_at = None
    await db_session.commit()
    # Transport accepted, worker lost before it could commit the acknowledgement.
    async with TestingSessionLocal() as interrupted:
        await OutboxWorker().process_outbox_queue(interrupted)
        assert sent == [user.email, user.email]
        await interrupted.rollback()
    await asyncio.gather(consume(), consume())
    await db_session.refresh(row)
    assert row.status == "PROCESSED" and sent == [user.email] * 3
    assert (
        await db_session.scalar(
            select(func.count()).where(Notification.link == event_id)
        )
        == 1
    )


@pytest.mark.asyncio
async def test_allocator_entrypoints(client, setup_ai_test_data, db_session):
    import json
    from app.api.v1.routers.projects import _format_project_code

    seed = setup_ai_test_data["event"]
    project = setup_ai_test_data["project"]
    headers = {"Authorization": f"Bearer dev_{seed.owner_id}"}
    root = "/api/v1/projects"
    assert project.project_code is None
    assert _format_project_code(project) == f"PRJ-{project.id[:5].upper()}"
    edited = await client.patch(
        f"{root}/{project.id}", headers=headers, json={"name": "Legacy"}
    )
    assert edited.status_code == 200
    new = await client.post(root, headers=headers, json={"name": "New"})
    assert new.status_code == 200
    assert len({edited.json()["project_code"], new.json()["project_code"]}) == 2
    assert all(r.json()["project_code"].startswith("PRJ-") for r in (edited, new))
    cal = await client.post(
        f"{root}/{project.id}/calibrations", headers=headers, json={"title": "Test"}
    )
    assert cal.status_code == 201 and cal.json()["sessionCode"].startswith("CAL-")
    body = {
        "project_id": seed.project_id,
        "team_id": seed.team_id,
        "title": "Offline",
        "severity": "Medium",
    }
    item = {
        "entity_type": "quality_error",
        "entity_local_id": "offline",
        "operation": "create",
        "payload_json": json.dumps(body),
        "idempotency_key": "sync-create",
    }
    responses = await asyncio.gather(
        *(
            client.post("/api/v1/sync/push", headers=headers, json={"items": [item]})
            for _ in range(2)
        )
    )
    left, right = (r.json()["results"][0] for r in responses)
    assert left == right and left["success"]
    offline = await db_session.get(QualityEvent, left["server_id"])
    fallback = get_workflow_service().event_service.create_event(
        db_session,
        **{
            key: getattr(seed, key)
            for key in (
                "tenant_id",
                "project_id",
                "title",
                "description",
                "employee_id",
                "team_id",
                "process_id",
                "sub_process_id",
                "error_type_id",
                "sop_id",
                "severity",
                "owner_id",
                "created_by_id",
                "customer_impact",
            )
        },
    )
    await db_session.flush()
    assert (
        int(fallback.event_number.removeprefix("QE-"))
        == int(offline.event_number.removeprefix("QE-")) + 1
    )


@pytest.mark.asyncio
async def test_decision_race_and_replay(client, setup_ai_test_data, db_session):
    from app.models.integration import Notification
    from app.models.quality import Decision

    seed = setup_ai_test_data["event"]
    seed.status = "Under Review"
    await db_session.commit()
    base = f"/api/v1/projects/{seed.project_id}/quality-events/{seed.id}"

    async def decide(key):
        headers = {
            "Authorization": f"Bearer dev_{seed.owner_id}",
            "Idempotency-Key": key,
        }
        return await client.post(
            base + "/rebuttal/decision",
            headers=headers,
            json={
                "decision": "Overturn",
                "rationale": "reviewed",
                "expected_version": seed.version,
            },
        )

    responses = await asyncio.gather(decide("one"), decide("two"))
    assert sorted(r.status_code for r in responses) == [201, 409]
    winner = next(i for i, r in enumerate(responses) if r.status_code == 201)
    replay = await decide(["one", "two"][winner])
    assert replay.status_code == 201 and replay.json() == responses[winner].json()
    assert (
        await db_session.scalar(
            select(func.count()).where(Decision.quality_event_id == seed.id)
        )
        == 1
    )
    recipients = (
        await db_session.scalars(
            select(Notification.user_id).where(Notification.link == seed.id)
        )
    ).all()
    assert recipients == [seed.employee_id]
    assert (
        await db_session.scalar(
            select(func.count()).where(
                OutboxEvent.aggregate_id == seed.id,
                OutboxEvent.event_type == "SEND_EMAIL",
            )
        )
        == 1
    )


@pytest.mark.asyncio
async def test_children_replay_and_employee_scope(
    client, setup_ai_test_data, db_session, monkeypatch, TestingSessionLocal
):
    from app.models.core import User, ProjectMember
    from app.models.integration import Notification
    from app.services.email_service import EmailService
    from app.workers.outbox_worker import OutboxWorker

    # Exercise this path under the runtime session setting.
    from app.core.database import get_db
    from app.main import app

    async def runtime_session():
        async with TestingSessionLocal(autoflush=False) as session:
            yield session

    monkeypatch.setitem(app.dependency_overrides, get_db, runtime_session)
    seed = setup_ai_test_data["event"]
    employee = User(
        name="Fixture", tenant_id=seed.tenant_id, email=f"{seed.id}@example.invalid"
    )
    db_session.add(employee)
    await db_session.flush()
    db_session.add(
        ProjectMember(
            project_id=seed.project_id, user_id=employee.id, role="Frontline Employee"
        )
    )
    seed.status = "Logged"
    await db_session.commit()
    project = f"/api/v1/projects/{seed.project_id}"
    base = project + f"/quality-events/{seed.id}"

    async def twice(method, url, data, actor=seed.owner_id, key="retry"):
        headers = {"Authorization": f"Bearer dev_{actor}", "Idempotency-Key": key}
        first, second = await asyncio.gather(
            *(method(url, headers=headers, json=data) for _ in range(2))
        )
        assert (
            first.status_code in (200, 201) and first.status_code == second.status_code
        )
        assert first.json() == second.json()
        return first.json()

    await twice(client.patch, base, {"employee_id": employee.id, "expected_version": 1})
    await twice(
        client.post,
        base + "/rebuttal",
        {"category": "Process", "explanation": "check", "expected_version": 2},
        employee.id,
    )
    await twice(
        client.post,
        base + "/rebuttal/decision",
        {"decision": "Upheld", "rationale": "reviewed", "expected_version": 4},
    )
    result = await twice(
        client.post,
        base + "/corrective-actions",
        {
            "title": "Check",
            "description": "Fixture",
            "dueDate": "2030-01-01T00:00:00Z",
            "owner": seed.owner_id,
            "priority": "High",
            "expected_version": 5,
        },
    )
    await twice(
        client.patch,
        project + "/corrective-actions/" + result["data"]["id"],
        {"status": "Completed", "expected_version": 6},
    )
    recipients = (
        await db_session.scalars(
            select(Notification.user_id).where(Notification.link == seed.id)
        )
    ).all()
    assert recipients == [employee.id, employee.id]
    # The old employee is still a member. Reassignment must block deferred mail.
    await twice(
        client.patch,
        base,
        {"employee_id": seed.owner_id, "expected_version": 7},
        key="reassign",
    )
    sent = []

    async def fake(**kwargs):
        sent.append(kwargs["to_email"])
        return True, "stub", None

    monkeypatch.setattr(EmailService, "send_email_detailed", fake)
    async with TestingSessionLocal() as worker:
        await OutboxWorker().process_outbox_queue(worker)
        await worker.commit()
    assert employee.email not in sent
    await db_session.refresh(seed)
    assert seed.version == 8


@pytest.mark.asyncio
async def test_effectiveness_parallel_replay(client, setup_ai_test_data, db_session):
    from app.models.quality import EffectivenessReview

    seed = setup_ai_test_data["event"]
    seed.status = "Effectiveness Review"
    await db_session.commit()
    headers = {
        "Authorization": f"Bearer dev_{seed.owner_id}",
        "Idempotency-Key": "effectiveness",
    }
    body = {
        "errorRateBefore": 2,
        "errorRateAfter": 0,
        "recurrenceRate": 0,
        "comparisonPeriod": "monthly",
        "supportingEvidence": "Fixture",
        "decision": "Effective",
        "rationale": "reviewed",
        "expected_version": 1,
    }
    path = f"/api/v1/projects/{seed.project_id}/quality-events/{seed.id}/effectiveness-review"
    results = await asyncio.gather(
        *(client.post(path, json=body, headers=headers) for _ in range(2))
    )
    assert [r.status_code for r in results] == [201, 201]
    assert results[0].json() == results[1].json()
    assert (
        await db_session.scalar(
            select(func.count()).where(EffectivenessReview.quality_event_id == seed.id)
        )
        == 1
    )
    await db_session.refresh(seed)
    assert seed.version == 2 and seed.status == "Closed"


@pytest.mark.asyncio
async def test_legacy_actor_key_is_retained(db_session, setup_ai_test_data):
    import json
    import hashlib
    from datetime import datetime, timezone
    from app.models.integration import IdempotencyRecord
    from app.models.quality import RootCause

    seed = setup_ai_test_data["event"]
    scope = [seed.tenant_id, seed.project_id, seed.id, seed.owner_id, "rca", "historic"]
    payload = {"primaryCategory": "Legacy"}
    body = {"id": "retained", "primary_category": "Legacy"}
    db_session.add(
        IdempotencyRecord(
            idempotency_key="workflow:"
            + hashlib.sha256(json.dumps(scope).encode()).hexdigest(),
            request_hash=hashlib.sha256(
                json.dumps(payload, sort_keys=True).encode()
            ).hexdigest(),
            response_status=201,
            response_body=body,
            created_at=datetime(2000, 1, 1, tzinfo=timezone.utc),
        )
    )
    await db_session.commit()
    result = await get_workflow_service().submit_rca(
        db_session, seed, payload, seed.owner_id, "historic"
    )
    assert result == body
    assert (
        await db_session.scalar(
            select(func.count()).where(RootCause.quality_event_id == seed.id)
        )
        == 0
    )


@pytest.mark.asyncio
async def test_http_status_race_and_retry(client, setup_ai_test_data, db_session):
    seed = setup_ai_test_data["event"]
    seed.status = "Under Review"
    await db_session.commit()
    path = f"/api/v1/projects/{seed.project_id}/quality-events/{seed.id}/transitions"

    async def move(target):
        return await client.post(
            path,
            headers={
                "Authorization": f"Bearer dev_{seed.owner_id}",
                "Idempotency-Key": target,
            },
            json={"expected_version": 1, "target_state": target},
        )

    results = await asyncio.gather(move("Closed"), move("Escalated"))
    assert sorted(r.status_code for r in results) == [200, 409]
    assert (
        next(r for r in results if r.status_code == 409).json()["error"]["code"]
        == "CONCURRENT_MODIFICATION"
    )
    await db_session.refresh(seed)
    assert seed.version == 2 and (await move(seed.status)).status_code == 200
    for field in (
        AuditEvent.entity_id,
        TimelineEvent.quality_event_id,
        OutboxEvent.aggregate_id,
    ):
        assert (
            await db_session.scalar(select(func.count()).where(field == seed.id)) == 1
        )


@pytest.mark.asyncio
async def test_auditor_close_replay_and_reopen_denial(
    client, db_session, setup_ai_test_data
):
    from app.models.core import User, ProjectMember

    seed = setup_ai_test_data["event"]
    seed.status = "Under Review"
    actor = User(
        name="Auditor", tenant_id=seed.tenant_id, email=f"{seed.id}@example.invalid"
    )
    db_session.add(actor)
    await db_session.flush()
    member = ProjectMember(
        project_id=seed.project_id, user_id=actor.id, role="QA Auditor"
    )
    db_session.add(member)
    await db_session.commit()
    path = f"/api/v1/projects/{seed.project_id}/quality-events/{seed.id}/transitions"

    async def move(key, target="Closed", version=1):
        return await client.post(
            path,
            headers={"Authorization": f"Bearer dev_{actor.id}", "Idempotency-Key": key},
            json={"target_state": target, "expected_version": version},
        )

    first, second = await asyncio.gather(move("a"), move("b"))
    winner = "a" if first.status_code == 200 else "b"
    replay = await move(winner)
    assert (sorted([first.status_code, second.status_code]), replay.status_code) == (
        [200, 409],
        200,
    )
    assert replay.json()["status"] == "Closed" and replay.json()["version"] == 2
    assert (await move("new", "Under Review", 2)).status_code == 403
    member.role = "Frontline Employee"
    await db_session.commit()
    assert (await move(winner)).status_code == 404
    await db_session.refresh(seed)
    assert seed.status == "Closed" and seed.version == 2
    for field in (
        AuditEvent.entity_id,
        TimelineEvent.quality_event_id,
        OutboxEvent.aggregate_id,
    ):
        assert (
            await db_session.scalar(select(func.count()).where(field == seed.id)) == 1
        )
