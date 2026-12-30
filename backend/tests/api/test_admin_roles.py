"""M01 at the mounted API. Use the guarded disposable PostgreSQL runner only."""
import asyncio
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text, update

from app.core.config import settings
from app.main import app
from app.models.core import Project, ProjectMember, Role, Tenant, User, UserIdentity, UserRole
from app.models.integration import AuditEvent
from app.services.audit_service import AuditService

pytestmark = pytest.mark.asyncio
URL = "/api/v1/admin/users/roles"
ADMIN = "System Administrator"
GRANTS = ("Frontline Employee", "QA Auditor", "QA Manager", "Quality Governance")


@pytest.fixture
async def scope(db_session, monkeypatch):
    monkeypatch.setattr(settings, "APPLICATION_ENV", "testing")
    monkeypatch.setattr(settings, "AUTH_PROVIDER", "development")
    a, b = Tenant(name="A"), Tenant(name="B")
    db_session.add_all([a, b])
    await db_session.flush()
    project = Project(name="Requested", tenant_id=a.id)
    sibling = Project(name="Sibling", tenant_id=a.id)
    other = Project(name="Other", tenant_id=b.id)
    global_admin = Role(name=ADMIN, tenant_id=a.id)
    users = {
        name: User(name=name, email=f"{uuid4()}@example.invalid", tenant_id=b.id if name.startswith("foreign") else a.id)
        for name in (*GRANTS, "admin", "second", "mixed", "sibling", "none", "global", "foreign", "foreign-new",
                     "target", "member", "dummy", "profile", "New User", "legacy", "duplicate", "ambiguous")
    }
    users["dummy"].email = f"{uuid4()}@demo.internal"
    users["profile"].email = f"{uuid4()}@clerk.local"
    db_session.add_all([project, sibling, other, global_admin, *users.values()])
    await db_session.flush()

    def member(name, role, where=project):
        return ProjectMember(user_id=users[name].id, project_id=where.id, role=role)

    db_session.add_all([
        *(member(role, role) for role in GRANTS),
        member("admin", ADMIN), member("admin", GRANTS[0], sibling), member("second", ADMIN),
        member("mixed", GRANTS[0]), member("mixed", ADMIN, sibling), member("sibling", ADMIN, sibling),
        UserRole(user_id=users["global"].id, role_id=global_admin.id),
        member("foreign", ADMIN, other), member("foreign", ADMIN),  # malformed cross-tenant link
        member("member", GRANTS[1]), member("member", GRANTS[2], sibling),
        member("legacy", "Unknown role"), member("duplicate", GRANTS[0]), member("duplicate", GRANTS[1]),
        member("ambiguous", ADMIN), member("ambiguous", GRANTS[0]),
    ])
    await db_session.commit()
    return project, sibling, other, users


def headers(user):
    return {"Authorization": f"Bearer dev_{user.id}"}


def payload(project, target, role="QA Manager"):
    return {"project_id": project.id, "user_id": target.id, "role": role}


async def snapshot(session):
    # Read columns directly to avoid stale ORM identity-map values after an independent request.
    state = {}
    for model in (Tenant, Project, User, UserIdentity, Role, UserRole, ProjectMember, AuditEvent):
        state[model.__tablename__] = (await session.execute(select(model.__table__).order_by(model.id))).all()
    return state


@pytest.mark.parametrize("actor", [
    *GRANTS, "none", "global", "mixed", "sibling", "ambiguous", "legacy",
])
async def test_denied_actor(client, db_session, scope, actor):
    project, _, _, users = scope
    body = payload(project, users["member"])
    body.update(actor_id=users["admin"].id, roles=[ADMIN], permissions=["MANAGE_USERS"])
    before = await snapshot(db_session)
    response = await client.post(URL, headers=headers(users[actor]), json=body)
    assert (response.status_code, await snapshot(db_session) == before) == (403, True)


async def test_auth_cannot_restore_a_grantor_before_body_validation(client, db_session, scope):
    project, _, _, users = scope
    before = await snapshot(db_session)
    response = await client.post(URL, headers=headers(users["global"]), json={"project_id": project.id})
    # This request cannot reach the assignment handler, even on the old application.
    assert (response.status_code, await snapshot(db_session) == before) == (403, True)


@pytest.mark.parametrize("case,expected", [
    ("anonymous", 401), ("unknown-actor", 401), ("unknown-project", 404), ("foreign-project", 404),
    ("foreign-actor", 404), ("unknown-target", 404), ("name", 404), ("email", 404),
    ("foreign", 404), ("foreign-new", 404), ("dummy", 404), ("profile", 404), ("New User", 404), ("admin", 403),
    ("global", 403), ("mixed", 403), ("sibling", 403),
    ("second", 403), ("duplicate", 403), ("legacy", 403), ("grant-admin", 403),
    ("self-elevate", 403), ("invalid-role", 400), ("missing-role", 422), ("empty-id", 404),
])
async def test_denied_request(client, db_session, scope, case, expected):
    project, _, other, users = scope
    auth = headers(users["admin"])
    body = payload(project, users.get(case, users["target"]))
    if case == "anonymous":
        auth = {}
    elif case == "unknown-actor":
        auth = {"Authorization": f"Bearer dev_{uuid4()}"}
    elif case == "foreign-actor":
        auth = headers(users["foreign"])
    elif case in ("unknown-project", "foreign-project"):
        body["project_id"] = other.id if case == "foreign-project" else str(uuid4())
    elif case in ("unknown-target", "name", "email"):
        body["user_id"] = {"unknown-target": str(uuid4()), "name": "Other", "email": users["member"].email}[case]
    elif case == "empty-id":
        body["user_id"] = ""
    elif case == "grant-admin":
        body = payload(project, users["member"], ADMIN)
    elif case == "self-elevate":
        auth = headers(users[GRANTS[0]])
        body = payload(project, users[GRANTS[0]], ADMIN)
    elif case == "invalid-role":
        body["role"] = "QA Manager "
    elif case == "missing-role":
        del body["role"]
    before = await snapshot(db_session)
    response = await client.post(URL, headers=auth, json=body)
    assert (response.status_code, await snapshot(db_session) == before) == (expected, True)


@pytest.mark.parametrize("role", GRANTS)
async def test_grant_and_replay(client, db_session, scope, role):
    project, sibling, _, users = scope
    actor, target = users["admin"], users["target"]
    body = payload(project, target, role)
    body.update(actor_id=users["foreign"].id, tenant_id=users["foreign"].tenant_id, previous_role=ADMIN)
    before = await snapshot(db_session)
    response = await client.post(URL, headers=headers(actor), json=body)
    assert response.status_code == 200
    assert response.json() == {"message": f"User assigned to role {role} in project {project.name}"}
    after = await snapshot(db_session)
    for table in before.keys() - {"project_members", "audit_events"}:
        assert before[table] == after[table]
    assert len(after["project_members"]) == len(before["project_members"]) + 1
    assert len(after["audit_events"]) == len(before["audit_events"]) + 1
    member, = [m for m in after["project_members"] if m.user_id == target.id]
    assert (member.project_id, member.role) == (project.id, role)
    event, = [e for e in after["audit_events"] if e.tenant_id == project.tenant_id]
    assert (event.actor_id, event.project_id, event.entity_type, event.entity_id, event.action) == (
        actor.id, project.id, "ProjectMember", member.id, "ASSIGN_ROLE",
    )
    assert event.old_value is None
    assert event.new_value == {"user_id": target.id, "role": role}
    replay = await client.post(URL, headers=headers(actor), json=body)
    assert replay.status_code == 200 and replay.json() == response.json()
    assert await snapshot(db_session) == after
    denied = await client.post(URL, headers=headers(actor), json=payload(sibling, target, role))
    assert denied.status_code == 403 and await snapshot(db_session) == after


async def test_update_preserves_sibling_and_records_old_role(client, db_session, scope):
    project, sibling, _, users = scope
    target = users["member"]
    before = await snapshot(db_session)
    response = await client.post(URL, headers=headers(users["admin"]), json=payload(project, target, GRANTS[3]))
    assert response.status_code == 200
    after = await snapshot(db_session)
    old, = [m for m in before["project_members"] if m.user_id == target.id and m.project_id == project.id]
    changed, = [m for m in after["project_members"] if m.id == old.id]
    assert (changed.role, changed.user_id, changed.project_id) == (GRANTS[3], target.id, project.id)
    assert [m for m in before["project_members"] if m.id != old.id] == [
        m for m in after["project_members"] if m.id != old.id
    ]
    event, = [e for e in after["audit_events"] if e.tenant_id == project.tenant_id]
    assert (event.actor_id, event.project_id, event.entity_id) == (users["admin"].id, project.id, old.id)
    assert event.old_value == {"user_id": target.id, "role": GRANTS[1]}
    assert event.new_value == {"user_id": target.id, "role": GRANTS[3]}
    # Directory lookup is a separate tenant capability under M02.
    assert (await client.get("/api/v1/admin/users", headers=headers(users["admin"]))).status_code == 403
    assert (await client.get("/api/v1/admin/users", headers=headers(users["global"]))).status_code == 200
    me = await client.get("/api/v1/auth/me", headers=headers(target))
    assert me.status_code == 200 and set(me.json()["accessible_projects"]) == {project.id, sibling.id}


@pytest.mark.parametrize("target", ["member", "target"])
async def test_audit_failure_rolls_back(db_session, scope, monkeypatch, target):
    project, _, _, users = scope
    before = await snapshot(db_session)

    attempted = False

    async def fail_audit(self, session, **kwargs):
        nonlocal attempted
        await session.flush()
        attempted = True
        raise RuntimeError("synthetic audit failure")

    monkeypatch.setattr(AuditService, "record_action", fail_audit)
    async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test") as ac:
        response = await ac.post(URL, headers=headers(users["admin"]), json=payload(project, users[target]))
    assert attempted and response.status_code == 500 and "synthetic audit failure" not in response.text
    assert await snapshot(db_session) == before


@pytest.mark.parametrize("subject,new_role", [("admin", GRANTS[0]), ("member", ADMIN)])
async def test_pending_role_change_wins(client, db_session, scope, subject, new_role):
    project, _, _, users = scope
    await db_session.execute(update(ProjectMember).where(
        ProjectMember.project_id == project.id, ProjectMember.user_id == users[subject].id,
    ).values(role=new_role))
    expected = await snapshot(db_session)
    request = asyncio.create_task(client.post(
        URL, headers=headers(users["admin"]), json=payload(project, users["member"]),
    ))
    blocked = False
    try:
        async with asyncio.timeout(8):
            while not request.done():
                if await db_session.scalar(text(
                    "SELECT EXISTS (SELECT FROM pg_locks WHERE NOT granted "
                    "AND pg_backend_pid() = ANY(pg_blocking_pids(pid)))"
                )):
                    blocked = True
                    break
                await asyncio.sleep(0.02)
    finally:
        await db_session.commit()
        response = await asyncio.wait_for(request, 8)
    assert blocked and response.status_code == 403 and await snapshot(db_session) == expected


async def test_simultaneous_first_grants(client, db_session, scope):
    project, _, _, users = scope
    body = payload(project, users["target"])
    responses = await asyncio.gather(*(
        client.post(URL, headers=headers(users[name]), json=body) for name in ("admin", "second")
    ))
    assert [r.status_code for r in responses] == [200, 200]
    state = await snapshot(db_session)
    member, = [m for m in state["project_members"] if m.user_id == users["target"].id]
    event, = [e for e in state["audit_events"] if e.entity_id == member.id]
    assert event.actor_id in (users["admin"].id, users["second"].id)
    assert member.role == body["role"] and event.old_value is None
