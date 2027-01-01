"""Scoped display hints must follow persisted membership and tenant authority."""
import pytest
from sqlalchemy import delete

from app.models.core import ProjectMember
from test_admin_roles import scope, headers, ADMIN, GRANTS


@pytest.mark.asyncio
async def test_client_scope(client, db_session, scope):
    project, sibling, _, users = scope
    async def me(name):
        response = await client.get("/api/v1/auth/me", headers=headers(users[name]))
        assert response.status_code == 200
        return response.json()
    mixed = await me("mixed")
    assert mixed["project_roles"] == {project.id:GRANTS[0], sibling.id:ADMIN}
    assert not mixed["can_create_project"] and ADMIN in mixed["roles"]
    assert (await me("global"))["can_create_project"]
    assert not (await me("foreign"))["project_roles"].get(project.id)
    assert not (await me("duplicate"))["project_roles"]
    await db_session.execute(delete(ProjectMember).filter_by(user_id=users["mixed"].id, project_id=sibling.id))
    await db_session.commit()
    assert (await me("mixed"))["project_roles"] == {project.id:GRANTS[0]}


from test_security_matrix import security_data


@pytest.mark.asyncio
async def test_client_notifications(client, db_session, security_data):
    from app.models.integration import Notification
    from app.models.core import Project
    event, actor = security_data["e1"], security_data["u_qa"]
    sibling = Project(tenant_id=actor.tenant_id, name="other")
    db_session.add(sibling)
    await db_session.flush()
    db_session.add(ProjectMember(project_id=sibling.id, user_id=actor.id, role=GRANTS[1]))
    n = Notification(user_id=actor.id,tenant_id=actor.tenant_id,title="private",body="body",link=event.id)
    db_session.add(n)
    await db_session.commit()
    url = "/api/v1/notifications"
    auth = headers(actor)
    for pid in (sibling.id, security_data["p_b"].id):
        params = {"project_id":pid}
        assert (await client.get(url,headers=auth,params=params)).json() == []
        for suffix in ("/read-all",f"/{n.id}/read"):
            assert (await client.post(url+suffix,headers=auth,params=params)).status_code == 204
            await db_session.refresh(n)
            assert not n.is_read
    params = {"project_id":event.project_id}
    assert (await client.get(url,headers=auth,params=params)).json()[0]["id"] == n.id
    assert (await client.post(url+"/read-all",headers=auth,params=params)).status_code == 204
    await db_session.refresh(n)
    assert n.is_read
