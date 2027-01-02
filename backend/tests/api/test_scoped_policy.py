"""M02 through the mounted ASGI application with disposable PostgreSQL."""
import pytest
from sqlalchemy import select

from app.models.core import ProjectMember
from test_admin_roles import ADMIN, GRANTS, URL, headers, payload, scope, snapshot
from test_security_matrix import security_data
from app.models.core import Project
from app.models.quality import QualityEvent
from app.api.v1.routers.bulk import get_bulk_service

pytestmark = pytest.mark.asyncio
PROJECTS = "/api/v1/projects"


@pytest.mark.parametrize("name", [*GRANTS, "admin", "mixed", "none", "global", "foreign", "duplicate", "ambiguous"])
async def test_project_control(client, scope, name):
    project, _, _, users = scope
    response = await client.patch(f"{PROJECTS}/{project.id}", headers=headers(users[name]), json={"name": "Edited"})
    assert response.status_code == (200 if name == "admin" else 403)


@pytest.mark.parametrize("name", ["global", "admin", "mixed", "none", "foreign"])
async def test_directory(client, scope, name):
    *_, users = scope
    response = await client.get("/api/v1/admin/users", headers=headers(users[name]))
    assert response.status_code == (200 if name == "global" else 403)
    if name == "global":
        assert users["foreign"].id not in {u["id"] for u in response.json()}


async def test_no_restore(client, scope, db_session):
    *_, users = scope
    response = await client.get("/api/v1/auth/me", headers=headers(users["global"]))
    assert response.status_code == 200
    assert response.json()["accessible_projects"] == []
    assert not await db_session.scalar(select(ProjectMember.id).filter_by(user_id=users["global"].id))


async def test_create_scope(client, scope, db_session):
    from app.models.integration import AuditEvent
    from app.models.core import UserRole
    from sqlalchemy import delete

    sibling, _, other, users = scope
    creator = users["global"]
    auth = headers(creator)
    before = await snapshot(db_session)
    for actor, tenant in [("admin", None), ("global", other.tenant_id), ("foreign", sibling.tenant_id)]:
        response = await client.post(PROJECTS, headers=headers(users[actor]), json={"name": "New", "tenant_id": tenant})
        assert response.status_code == 403 and await snapshot(db_session) == before

    response = await client.post(PROJECTS, headers=auth, json={
        "name": "New", "id": sibling.id, "user_id": users["foreign"].id, "role": GRANTS[0]
    })
    assert response.status_code == 200
    pid = response.json()["id"]
    assert pid != sibling.id
    initial = (await db_session.scalars(select(ProjectMember).filter_by(project_id=pid))).one()
    assert (initial.user_id, initial.role) == (creator.id, ADMIN)
    audit = (await db_session.scalars(select(AuditEvent).filter_by(project_id=pid))).one()
    assert (audit.tenant_id, audit.actor_id, audit.entity_type, audit.entity_id, audit.action) == (
        creator.tenant_id, creator.id, "ProjectMember", initial.id, "CREATE_PROJECT_ADMIN")
    assert audit.old_value is None and audit.new_value == {"user_id": creator.id, "role": ADMIN}
    assert (await snapshot(db_session))["user_roles"] == before["user_roles"]
    assert [p["id"] for p in (await client.get(PROJECTS, headers=auth)).json()] == [pid]
    assert (await client.get(f"{PROJECTS}/{pid}/users", headers=auth)).json()[0]["id"] == creator.id
    assert (await client.get(f"{PROJECTS}/{pid}/users", headers=headers(users["foreign"]))).status_code == 403
    assert (await client.patch(f"{PROJECTS}/{sibling.id}", headers=auth, json={"name":"No"})).status_code == 403
    await db_session.execute(delete(UserRole).filter_by(user_id=creator.id))
    await db_session.commit()
    assert (await client.post(PROJECTS, headers=auth, json={"name":"No"})).status_code == 403
    assert (await client.patch(f"{PROJECTS}/{pid}", headers=auth, json={"name":"Owned"})).status_code == 200
    local = Project(id=pid)
    assert (await client.post(URL, headers=auth, json=payload(local, users["target"]))).status_code == 200
    assert (await client.post(URL, headers=auth, json=payload(local, users["target"], ADMIN))).status_code == 403


async def test_bootstrap_rollback(scope, db_session, monkeypatch):
    from app.services.audit_service import AuditService
    from app.main import app
    from httpx import ASGITransport, AsyncClient

    *_, users = scope
    before = await snapshot(db_session)
    attempted = []
    original = AuditService.record_action

    async def fail(self, session, **kwargs):
        await original(self, session, **kwargs)
        await session.flush()
        attempted.append(kwargs["action"])
        raise RuntimeError("synthetic failure")

    monkeypatch.setattr(AuditService, "record_action", fail)
    async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test") as ac:
        response = await ac.post(PROJECTS, headers=headers(users["global"]), json={"name": "Must roll back"})
    assert attempted == ["CREATE_PROJECT_ADMIN"] and response.status_code == 500
    assert await snapshot(db_session) == before


async def test_roster_grant(client, scope):
    project, sibling, _, users = scope
    auth = headers(users["admin"])
    assert (await client.get("/api/v1/admin/users", headers=auth)).status_code == 403
    url = f"{PROJECTS}/{project.id}/users"
    result = await client.get(url, headers=auth)
    roster = {row["id"]: row for row in result.json()}
    target = users["member"].id
    assert roster[target]["project_role"] == GRANTS[1]
    for name in ("foreign", "sibling", "duplicate", "legacy", "ambiguous", "none"):
        assert users[name].id not in roster
    body = {"project_id": project.id, "user_id": roster[target]["id"], "role": GRANTS[2]}
    assert (await client.post(URL, headers=auth, json=body)).status_code == 200
    rows = (await client.get(url, headers=auth)).json()
    assert next(row["project_role"] for row in rows if row["id"] == target) == GRANTS[2]
    body.update(project_id=sibling.id, role=GRANTS[3])
    assert (await client.post(URL, headers=auth, json=body)).status_code == 403


async def test_mixed_rows_and_sync(client, db_session, security_data):
    data = security_data
    qa, other = data["u_qa"], data["u_emp2"]
    sibling = Project(tenant_id=qa.tenant_id, name="Sibling")
    db_session.add(sibling)
    await db_session.flush()
    for user in [qa, other]:
        db_session.add(ProjectMember(project_id=sibling.id, user_id=user.id, role=GRANTS[0]))
    rows = []
    for user in [qa, other]:
        event = QualityEvent(tenant_id=qa.tenant_id, project_id=sibling.id,
                             event_number="B-" + user.id[:12], title="Sibling", description="Example",
                             employee_id=user.id, owner_id=user.id, created_by_id=user.id, team_id=data["e1"].team_id,
                             process_id="P", sub_process_id="S", error_type_id="E", sop_id="S",
                             severity="HIGH", status="Logged", customer_impact="None")
        rows.append(event)
        db_session.add(event)
    await db_session.commit()
    auth = headers(qa)
    url = f"{PROJECTS}/{sibling.id}/quality-events"
    result = await client.get(url, headers=auth)
    assert result.status_code == 200
    assert [e["id"] for e in result.json()["items"]] == [rows[0].id]
    for denied in [rows[1], data["e1"]]:
        for suffix in ["", "/evidence", "/conversation", "/ai/insights"]:
            assert (await client.get(f"{url}/{denied.id}{suffix}", headers=auth)).status_code == 404
    assert (await client.patch(f"{url}/{rows[0].id}", headers=auth, json={"title":"Changed"})).status_code == 403
    result = await client.get("/api/v1/sync/changes", headers=auth)
    assert result.status_code == 200
    assert {e["id"] for e in result.json()["changes"]["quality_error"]["upserts"]} == {
        rows[0].id, data["e1"].id, data["e2"].id
    }


@pytest.mark.parametrize("revoke", [True, False])
async def test_pending_bulk(client, db_session, security_data, revoke):
    from sqlalchemy import delete
    qa, event, owner = (security_data[k] for k in ("u_qa", "e1", "u_emp2"))
    service = get_bulk_service(db_session)
    job = await service.create_job(qa.tenant_id, event.project_id, "assign", qa.id,
                                   {"ids": [event.id]}, {"assignee_id": owner.id})
    url = f"{PROJECTS}/{event.project_id}/bulk/{job.id}"
    assert (await client.get(url, headers=headers(qa))).status_code == 200
    if revoke:
        await db_session.execute(delete(ProjectMember).filter_by(user_id=qa.id, project_id=event.project_id))
        await db_session.commit()
    await service.process_job(job.id)
    await db_session.refresh(event)
    assert job.status == ("failed" if revoke else "completed")
    assert event.owner_id == (security_data["u_emp1"].id if revoke else owner.id)
    assert (await client.get(url + "/items", headers=headers(qa))).status_code == (403 if revoke else 200)


async def test_route_matrix():
    from pathlib import Path
    from fastapi.routing import iter_route_contexts
    from app.main import app

    matrix = Path(__file__).resolve().parents[3] / "engineering/production/M02_ROUTES.md"
    expected = [line.split("|")[1].strip() for line in matrix.read_text(encoding="utf-8").splitlines()
                if line.startswith("| ") and " /" in line]
    actual = []
    for route in iter_route_contexts(app.routes):
        assert route.methods and route.path, "Classify any new mount or non-HTTP route explicitly"
        actual.extend(f"{method} {route.path}" for method in route.methods)
    assert sorted(actual) == sorted(expected)
    assert len(set(actual)) == len(actual)


@pytest.mark.parametrize("suffix", ["sla-policies", "escalation-matrices", "taxonomy/categories",
                                    "taxonomy/processes", "taxonomy/sub-processes", "taxonomy/error-types",
                                    "ai-config", "ai-invocations"])
async def test_tenant_reads(client, scope, suffix):
    *_, users = scope
    for name, expected in [("admin", 403), ("global", 200)]:
        response = await client.get("/api/v1/admin/" + suffix, headers=headers(users[name]))
        assert response.status_code == expected


async def test_tenant_taxonomy_writes(client, scope):
    *_, users = scope
    url = "/api/v1/admin/taxonomy/categories"
    for name, expected in [("admin", 403), ("global", 200)]:
        result = await client.post(url, json={"name": "Synthetic"}, headers=headers(users[name]))
        assert result.status_code == expected


async def test_derived_boundaries(client, scope):
    project, sibling, _, users = scope
    for suffix in ["audit-trail", "reports/templates", "calibrations"]:
        auth = headers(users["admin"])
        allowed = await client.get(f"{PROJECTS}/{project.id}/{suffix}", headers=auth)
        assert allowed.status_code == 200
        denied = await client.get(f"{PROJECTS}/{sibling.id}/{suffix}", headers=auth)
        if suffix == "reports/templates":
            assert denied.status_code == 200 and len(denied.json()) == 1
            assert denied.json()[0]["id"] not in {t["id"] for t in allowed.json()}
        else:
            assert denied.status_code == 403


async def test_notification_scope(client, db_session, security_data):
    from app.models.integration import Notification
    from sqlalchemy import delete

    actor = security_data["u_emp1"]
    for key in ("e1", "e2"):
        db_session.add(Notification(tenant_id=actor.tenant_id, user_id=actor.id, link=security_data[key].id,
                                    title="Synthetic", body="Visible only on scoped event"))
    await db_session.commit()
    url = "/api/v1/notifications"
    result = await client.get(url, headers=headers(actor))
    assert [row["linkId"] for row in result.json()] == [security_data["e1"].id]
    await db_session.execute(delete(ProjectMember).filter_by(user_id=actor.id))
    await db_session.commit()
    assert (await client.get(url, headers=headers(actor))).json() == []


async def test_capability_matrix(db_session, scope):
    from fastapi import HTTPException
    from app.services.access_policy import PROJECT, TENANT, project_role, tenant_access
    from app.services.auth_service import AuthService

    project, _, _, users = scope
    allowed = {
        "VIEW_QUALITY_EVENT": "FAMGS", "CREATE_QUALITY_EVENT": "FAMGS",
        "VIEW_ALL_QUALITY_EVENTS": "AMGS", "EDIT_QUALITY_EVENT": "AMGS", "REVIEW_QUALITY_EVENT": "AMGS",
        "SUBMIT_REBUTTAL": "FS", "PERFORM_RCA": "FAMGS", "MANAGE_CORRECTIVE_ACTION": "FMGS",
        "PERFORM_EFFECTIVENESS_REVIEW": "MGS", "MANAGE_SOP": "MS", "MANAGE_CALIBRATION": "MS",
        "CALIBRATE": "AMGS", "EXPORT": "AMGS", "AUDIT": "AMGS", "MANAGE_PROJECT": "S",
        "LIVE_REPORT": "FAMGS", "MANAGE_REPORT": "MGS", "SCHEDULE_REPORT": "MGS",
        "EXECUTIVE": "MGS", "REOPEN": "MGS",
    }
    assert set(allowed) == set(PROJECT)
    for name, short in zip([*GRANTS, "admin", "global"], "FAMGSX"):
        actor = users[name]
        for cap, roles in {**allowed, "UNKNOWN": ""}.items():
            if short in roles:
                await project_role(db_session, project.tenant_id, actor.id, project.id, cap)
            else:
                with pytest.raises(HTTPException) as denied:
                    await project_role(db_session, project.tenant_id, actor.id, project.id, cap)
                assert denied.value.status_code == 403
        auth = await AuthService.get_auth_context(db_session, actor, actor.tenant_id)
        for cap in TENANT | {"UNKNOWN"}:
            if short == "X" and cap != "UNKNOWN":
                await tenant_access(db_session, auth, cap)
            else:
                with pytest.raises(HTTPException) as denied:
                    await tenant_access(db_session, auth, cap)
                assert denied.value.status_code == 403


async def test_sync_write_boundaries(client, security_data):
    import json
    qa, employee = security_data["u_qa"], security_data["u_emp1"]
    event = security_data["e1"]
    for actor, project, expected in [(employee, event.project_id, False), (qa, None, False),
                                     (qa, security_data["p_b"].id, False), (qa, event.project_id, True)]:
        item = {"entity_type": "quality_error", "entity_local_id": event.id, "operation": "update",
                "idempotency_key": "synthetic", "payload_json": json.dumps({
                    "project_id": project, "_server_version": event.version, "title": "Scoped"
                })}
        result = await client.post("/api/v1/sync/push", headers=headers(actor), json={"items": [item]})
        assert result.json()["results"][0]["success"] is expected
    url = f"{PROJECTS}/{event.project_id}/quality-events/{event.id}"
    assert (await client.get(url, headers=headers(qa))).json()["title"] == "Scoped"


async def test_forged_assignee(client, security_data):
    event = security_data["e1"]
    url = f"{PROJECTS}/{event.project_id}/quality-events/{event.id}"
    result = await client.patch(url, headers=headers(security_data["u_qa"]),
                                json={"owner_id": security_data["u_other"].id})
    assert result.status_code == 403
    assert (await client.get(url, headers=headers(security_data["u_qa"]))).json()["owner_id"] == event.owner_id


@pytest.mark.parametrize("revoke", [False, True])
async def test_report_job_scope(client, db_session, scope, revoke, monkeypatch):
    # Report uploads now require a private, create-only destination. Exercise
    # the actual report adapter with an inert transport instead of the MinIO stub.
    import httpx
    from app.core.config import settings
    writes = {}
    def handle(request):
        path = request.url.path
        if request.method == "GET" and path == "/storage/v1/bucket/isolated":
            return httpx.Response(200, json={"id":"isolated","name":"isolated","public":False})
        assert request.method == "POST" and path.startswith("/storage/v1/object/isolated/reports/")
        assert request.headers["x-upsert"] == "false" and path not in writes
        writes[path] = request.content
        return httpx.Response(200, json={"Key":path.removeprefix("/storage/v1/object/")})

    client_class = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: client_class(transport=httpx.MockTransport(handle), **kw))
    for name, value in dict(STORAGE_PROVIDER="supabase", SUPABASE_URL="https://synthetic.supabase.co",
                            SUPABASE_SERVICE_ROLE_KEY="inert", SUPABASE_STORAGE_BUCKET="isolated").items():
        monkeypatch.setattr(settings, name, value)
    from sqlalchemy import delete
    from app.services.reporting_service import ReportingService

    project, sibling, _, users = scope
    qa = users["member"]
    url = f"{PROJECTS}/{project.id}/reports"
    sibling_url = f"{PROJECTS}/{sibling.id}/reports"
    result = await client.get(url + "/templates", headers=headers(qa))
    template = result.json()[0]["id"]
    for method, suffix in [("GET", "download"), ("POST", "run")]:
        result = await client.request(method, f"{sibling_url}/templates/{template}/{suffix}",
                                      headers=headers(qa), json={})
        assert result.status_code == 404
    service = ReportingService(db_session)
    run = await service.trigger_run(template, project.tenant_id, qa.id, project.id)
    assert (await client.get(f"{sibling_url}/runs/{run.id}", headers=headers(qa))).status_code == 404
    if revoke:
        await db_session.execute(delete(ProjectMember).filter_by(user_id=qa.id, project_id=project.id))
        await db_session.commit()
    await service.process_report_run(run.id)
    await db_session.refresh(run)
    assert run.status == ("failed" if revoke else "completed")
    assert bool(run.storage_key) is not revoke
    assert len(writes) == int(not revoke)
    assert (await client.get(f"{url}/runs/{run.id}", headers=headers(qa))).status_code == (403 if revoke else 200)


async def test_project_edit_waits_for_demotion(client, db_session, scope):
    import asyncio
    from sqlalchemy import update, text

    project, _, _, users = scope
    actor = users["admin"]
    await db_session.execute(update(ProjectMember).filter_by(
        user_id=actor.id, project_id=project.id
    ).values(role=GRANTS[0]))
    request = asyncio.create_task(client.patch(f"{PROJECTS}/{project.id}", headers=headers(actor),
                                               json={"name": "Forbidden"}))
    blocked = False
    try:
        async with asyncio.timeout(8):
            while not request.done():
                if await db_session.scalar(text("SELECT EXISTS (SELECT FROM pg_locks WHERE NOT granted "
                                                "AND pg_backend_pid() = ANY(pg_blocking_pids(pid)))")):
                    blocked = True
                    break
                await asyncio.sleep(0.02)
    finally:
        await db_session.commit()
        result = await asyncio.wait_for(request, 8)
    await db_session.refresh(project)
    assert blocked and result.status_code == 403 and project.name == "Requested"


async def test_mounted_anonymous_boundaries(client):
    import re
    from fastapi.routing import iter_route_contexts
    from app.main import app

    for route in iter_route_contexts(app.routes):
        if (not route.path.startswith("/api/v1/") or route.path.endswith(
            ("/openapi.json", "/config/state-machine", "/integrations/microsoft/webhooks")
        )):
            continue
        for method in route.methods:
            path = re.sub(r"\{[^}]+\}", "synthetic", route.path)
            result = await client.request(method, path)
            assert result.status_code in (401, 403), (method, route.path, result.status_code)


async def test_ai_object_scope(client, security_data):
    event, unrelated = security_data["e1"], security_data["e2"]
    url = "/api/v1/ai/confirm-duplicate"
    params = {"event_id": event.id, "duplicate_of_id": unrelated.id, "project_id": event.project_id}
    for name, expected in [("u_emp1", 403), ("u_qa", 200)]:
        response = await client.post(url, params=params, headers=headers(security_data[name]))
        assert response.status_code == expected
    params["project_id"] = security_data["p_b"].id
    assert (await client.post(url, params=params, headers=headers(security_data["u_qa"]))).status_code == 403
    result = await client.post("/api/v1/ai/ask", headers=headers(security_data["u_qa"]), json={"query": "Example"})
    assert result.status_code == 403


async def test_delivery_scope(db_session, security_data):
    from app.models.integration import NotificationEvent, NotificationDelivery
    from app.services.notification_service import NotificationService

    event = security_data["e1"]
    notice = NotificationEvent(tenant_id=event.tenant_id, event_type="EVALUATION_LOGGED",
                               entity_type="QualityEvent", entity_id=event.id, payload={})
    db_session.add(notice)
    await db_session.flush()
    deliveries = [NotificationDelivery(tenant_id=event.tenant_id, notification_event_id=notice.id,
                                       recipient_user_id=security_data[name].id, channel="in_app")
                  for name in ("u_emp1", "u_emp2", "u_other")]
    db_session.add_all(deliveries)
    await db_session.flush()
    await NotificationService.process_deliveries(db_session)
    assert [d.status for d in deliveries] == ["sent", "skipped", "skipped"]


async def test_tenant_foreign_bindings(client, scope, db_session):
    from app.models.core import Role, UserRole
    project, _, foreign, users = scope
    role = Role(tenant_id=foreign.tenant_id, name="System Administrator")
    db_session.add(role)
    await db_session.flush()
    db_session.add(UserRole(user_id=users["none"].id, role_id=role.id))
    await db_session.commit()
    auth = headers(users["none"])
    assert (await client.get("/api/v1/admin/users", headers=auth)).status_code == 403
    assert (await client.get(f"{PROJECTS}/{project.id}/users", headers=auth)).status_code == 403


async def test_bulk_mounted_scope(TestingSessionLocal, client, security_data):
    event, qa, owner = security_data["e1"], security_data["u_qa"], security_data["u_emp2"]
    url = f"{PROJECTS}/{event.project_id}/bulk/"
    body = {"operation_type": "assign", "filter_criteria": {"ids": [event.id]},
            "operation_payload": {"assignee_id": owner.id}}
    assert (await client.post(url, headers=headers(owner), json=body)).status_code == 403
    result = await client.post(url, headers=headers(qa), json=body)
    assert result.status_code == 202
    from app.workers.jobs import run_one, BulkOperationJob
    assert result.json()["status"] == "pending"
    assert await run_one(TestingSessionLocal, BulkOperationJob, result.json()["id"])
    job = await client.get(url + result.json()["id"], headers=headers(qa))
    assert job.json()["status"] == "completed"
    body["operation_payload"]["assignee_id"] = security_data["u_other"].id
    assert (await client.post(url, headers=headers(qa), json=body)).status_code == 403


@pytest.mark.parametrize("kind", ["team", "process"])
async def test_unbound_legacy_rule(client, security_data, db_session, kind):
    from app.models.core import DataScopeRule
    from app.models.meta import Process

    actor, unrelated = security_data["u_emp1"], security_data["e2"]
    process = Process(tenant_id=actor.tenant_id, name="Shared")
    sibling = Project(tenant_id=actor.tenant_id, name="Sibling")
    db_session.add_all([process, sibling])
    await db_session.flush()
    unrelated.process_id = process.id
    db_session.add(ProjectMember(user_id=actor.id, project_id=sibling.id, role=GRANTS[0]))
    db_session.add(ProjectMember(user_id=unrelated.owner_id, project_id=sibling.id, role=GRANTS[0]))
    copy = QualityEvent(tenant_id=actor.tenant_id, project_id=sibling.id,
                        event_number="S-" + sibling.id[:12], title="Sibling", description="Example",
                        employee_id=unrelated.employee_id, owner_id=unrelated.owner_id,
                        created_by_id=unrelated.created_by_id, team_id=unrelated.team_id,
                        process_id=process.id, sub_process_id="S", error_type_id="E", sop_id="S",
                        severity="HIGH", status="Logged", customer_impact="None")
    db_session.add(copy)
    db_session.add(DataScopeRule(tenant_id=actor.tenant_id, user_id=actor.id, entity_type=kind,
                                 entity_id=process.id if kind == "process" else unrelated.team_id,
                                 access_level="read"))
    await db_session.commit()
    auth = headers(actor)
    for event in [unrelated, copy]:
        url = f"{PROJECTS}/{event.project_id}/quality-events"
        listing = await client.get(url, headers=auth)
        assert listing.status_code == 200
        assert event.id not in {row["id"] for row in listing.json()["items"]}
        assert (await client.get(f"{url}/{event.id}", headers=auth)).status_code == 404
        assert (await client.patch(f"{url}/{event.id}", headers=auth, json={"title": "No"})).status_code == 403
        templates = f"{PROJECTS}/{event.project_id}/reports/templates"
        register = (await client.get(templates, headers=auth)).json()
        assert len(register) == 1
        export = await client.get(f"{templates}/{register[0]['id']}/download", headers=auth)
        assert export.status_code == 200 and event.event_number not in export.text
    sync = await client.get("/api/v1/sync/changes", headers=auth)
    assert [row["id"] for row in sync.json()["changes"]["quality_error"]["upserts"]] == [security_data["e1"].id]


async def test_inflight_analysis_revocation(client, security_data, db_session, monkeypatch):
    from sqlalchemy import delete
    from app.integrations.ai.mock_provider import MockAIProvider
    from app.models.integration import AIAnalysisRun, AIInsight

    event, actor = security_data["e1"], security_data["u_qa"]
    original = MockAIProvider.analyze

    async def revoke_while_running(provider, request):
        await db_session.execute(delete(ProjectMember).filter_by(project_id=event.project_id, user_id=actor.id))
        await db_session.commit()
        return await original(provider, request)

    monkeypatch.setattr(MockAIProvider, "analyze", revoke_while_running)
    result = await client.post(f"{PROJECTS}/{event.project_id}/quality-events/{event.id}/ai/analyze",
                               headers=headers(actor), json={"analysis_type": "classification",
                               "event_version": 1, "structured_input": {"text": "Synthetic"}})
    assert result.status_code == 403
    assert await db_session.scalar(select(AIAnalysisRun.status).filter_by(quality_event_id=event.id)) == "FAILED"
    assert not await db_session.scalar(select(AIInsight.id).filter_by(quality_event_id=event.id))


async def test_outbox_exact_recipient(db_session, security_data, monkeypatch):
    from sqlalchemy import delete
    from unittest.mock import AsyncMock
    from app.models.integration import OutboxEvent
    from app.services.email_service import EmailService
    from app.workers.outbox_worker import OutboxWorker

    event, owner = security_data["e1"], security_data["u_emp1"]
    send = AsyncMock(return_value=(True, "stub"))
    monkeypatch.setattr(EmailService, "send_email", send)
    def pending(actor, project, operation="SEND_EMAIL"):
        return OutboxEvent(tenant_id=event.tenant_id, project_id=project, aggregate_type="QualityEvent",
                           aggregate_id=event.id, event_type=operation,
                           payload={"user_id": actor.id, "recipient_email": "forged@example.invalid"})

    allowed = pending(owner, event.project_id)
    denied = [pending(security_data[name], event.project_id) for name in ("u_emp2", "u_other", "u_qa")]
    denied.extend([pending(owner, security_data["p_b"].id), pending(owner, None),
                   pending(owner, event.project_id, "SEND_TEAMS_MESSAGE")])
    db_session.add_all([allowed, *denied])
    await db_session.flush()
    await db_session.execute(delete(ProjectMember).filter_by(user_id=security_data["u_qa"].id))
    await OutboxWorker().process_outbox_queue(db_session)
    assert allowed.status == "PROCESSED"
    assert all(row.retry_count == 1 and not row.processed_at for row in denied)
    send.assert_awaited_once()
    assert send.await_args.kwargs["to_email"] == owner.email


async def test_deferred_employee_delivery(db_session, security_data, monkeypatch):
    from sqlalchemy import delete
    from unittest.mock import AsyncMock
    from app.services.email_service import EmailService
    from app.services.notification_service import send_email_background_task

    event, actor = security_data["e1"], security_data["u_emp1"]
    send = AsyncMock()
    monkeypatch.setattr(EmailService, "send_email_detailed", send)
    body = {"tenant_id": event.tenant_id, "event_id": event.id, "user_id": actor.id, "to_email": actor.email}
    await send_email_background_task(dict(body, to_email="forged@example.invalid"))
    send.assert_not_awaited()
    await send_email_background_task(body)
    send.assert_awaited_once()
    await db_session.execute(delete(ProjectMember).filter_by(user_id=actor.id))
    await db_session.commit()
    await send_email_background_task(body)
    send.assert_awaited_once()


async def test_sla_and_role_fanout_scope(db_session, security_data):
    from datetime import datetime, timezone, timedelta
    from app.models.core import Role, Team
    from app.models.integration import NotificationRule, NotificationEvent, NotificationDelivery
    from app.models.meta import Process
    from sqlalchemy import text
    from uuid import uuid4
    from app.models.quality import SLAClock
    from app.workers.sla_worker import SLAWorker

    actor, event, foreign = (security_data[k] for k in ("u_qa", "e1", "u_other"))
    team = Team(tenant_id=foreign.tenant_id, name="Other")
    db_session.add(team)
    await db_session.flush()
    other = QualityEvent(tenant_id=foreign.tenant_id, project_id=security_data["p_b"].id,
                         event_number="X-" + foreign.id[:12], title="Other", description="Example",
                         employee_id=foreign.id, owner_id=foreign.id, created_by_id=foreign.id, team_id=team.id,
                         process_id="P", sub_process_id="S", error_type_id="E", sop_id="S",
                         severity="HIGH", status="Logged", customer_impact="None")
    db_session.add(other)
    await db_session.flush()
    role = await db_session.scalar(select(Role).filter_by(tenant_id=event.tenant_id, name=GRANTS[1]))
    db_session.add(NotificationRule(tenant_id=event.tenant_id, event_type="sla_breach",
                                    role_id=role.id, channels=["in_app"]))
    for denied in [foreign, security_data["u_emp2"]]:
        db_session.add(NotificationRule(tenant_id=event.tenant_id, event_type="sla_breach",
                                        user_id=denied.id, channels=["in_app"]))
    start = datetime.now(timezone.utc) - timedelta(hours=2)
    clocks = []
    for row in [event, other]:
        process = Process(tenant_id=row.tenant_id, name="Review")
        db_session.add(process)
        await db_session.flush()
        row.process_id = process.id
        # The migrated schema still requires both threshold columns and a process.
        policy_id = str(uuid4())
        await db_session.execute(text("""
            INSERT INTO sla_policies
                (id, tenant_id, process_id, stage, duration_minutes, use_working_hours,
                 warning_threshold_percent, warning_threshold_pct, effective_from, active)
            VALUES (:id, :tenant, :process, 'Review', 1, 'calendar', 80, 80, :start, true)
        """), dict(id=policy_id, tenant=row.tenant_id, process=process.id, start=start))
        clock = SLAClock(tenant_id=row.tenant_id, project_id=row.project_id, quality_event_id=row.id,
                         stage="Review", started_at=start, sla_policy_id=policy_id)
        clocks.append(clock)
        db_session.add(clock)
    await db_session.flush()
    await SLAWorker().run_sla_monitoring_cycle(db_session, event.tenant_id)
    await db_session.flush()
    assert [clock.status for clock in clocks] == ["breached", "running"]
    notice = (await db_session.scalars(select(NotificationEvent).where(
        NotificationEvent.entity_id.in_([event.id, other.id]), NotificationEvent.event_type == "sla_breach"
    ))).one()
    assert (notice.tenant_id, notice.entity_id) == (event.tenant_id, event.id)
    recipients = await db_session.scalars(select(NotificationDelivery.recipient_user_id).filter_by(
        tenant_id=event.tenant_id, notification_event_id=notice.id))
    assert recipients.all() == [actor.id]
