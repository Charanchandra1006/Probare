"""Only synthetic Graph traffic via mounted ASGI and a disposable PostgreSQL database."""
import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.models.core import Tenant, Project, User
from app.models.integration import AuditEvent, IntegrationEvent, MicrosoftSubscription, MicrosoftResourceMapping
from app.workers.inbox_worker import InboxWorker
from test_security_matrix import security_data

pytestmark = pytest.mark.asyncio
URL = "/api/v1/integrations/microsoft/webhooks"


async def test_mock_denies_delivery(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "MS_GRAPH_PROVIDER", "mock")
    monkeypatch.setattr(settings, "MS_GRAPH_WEBHOOK_SECRET", None)
    sid = str(uuid4())
    result = await client.post(URL, json={"value":[{"subscriptionId":sid}]})
    assert result.status_code == 403
    assert not await db_session.scalar(select(IntegrationEvent).filter_by(subscription_id=sid))


async def test_post_challenge(client):
    response = await client.post(URL+"?validationToken=a%2Bb%20c", headers={"Content-Type":"text/plain"})
    assert response.status_code == 200 and response.text == "a+b c"
    assert response.headers["content-type"].startswith("text/plain")
    assert response.headers["cache-control"] == "no-store"
    for method in ("GET","POST"):
        for query in ("validationToken=", "validationToken=a&validationToken=b", "validationToken=%0a"):
            assert (await client.request(method, URL+"?"+query)).status_code == 400
    assert (await client.post(URL+"?validationToken=x", json={"value":[]})).status_code == 400



@pytest.fixture
async def graph_delivery(db_session, monkeypatch, security_data):
    from app.services.graph_inbox import client_state

    monkeypatch.setattr(settings, "APPLICATION_ENV", "testing")
    monkeypatch.setattr(settings, "MS_GRAPH_PROVIDER", "graph")
    monkeypatch.setattr(settings, "MS_GRAPH_WEBHOOK_ENABLED", True)
    monkeypatch.setattr(settings, "MS_GRAPH_WEBHOOK_SECRET", uuid4().hex)
    project = security_data["p_a"]
    directory, mailbox = str(uuid4()), str(uuid4())
    tenant = await db_session.get(Tenant, project.tenant_id)
    tenant.entra_tenant_id = directory
    actor = User(tenant_id=tenant.id, name="Service", email=uuid4().hex+"@example.invalid", disabled=True)
    db_session.add(actor)
    await db_session.flush()
    sub = MicrosoftSubscription(tenant_id=tenant.id, project_id=project.id, audit_actor_id=actor.id,
        subscription_id=str(uuid4()), resource=f"users/{mailbox}/messages", lifecycle_status="active",
        expiration_date=datetime.now(timezone.utc)+timedelta(hours=1))
    db_session.add(sub)
    await db_session.flush()
    mapping = MicrosoftResourceMapping(tenant_id=tenant.id, subscription_ref=sub.id,
        microsoft_resource_type="message", microsoft_resource_id="opaque", internal_entity_type="QualityEvent",
        internal_entity_id=security_data["e1"].id)
    db_session.add(mapping)
    await db_session.commit()
    item = dict(subscriptionId=sub.subscription_id, tenantId=directory, clientState=client_state(sub,directory),
                subscriptionExpirationDateTime=sub.expiration_date.isoformat(), changeType="updated",
                resource=f"users/{mailbox}@{directory}/messages/opaque",
                resourceData={"id":"opaque","@odata.etag":"version","subject":"private",
                              "@odata.id":f"Users/{mailbox}@{directory}/Messages/opaque",
                              "@odata.type":"#Microsoft.Graph.Message"})
    return sub, mapping, item


async def rows(db, sub):
    return (await db.scalars(select(IntegrationEvent).filter_by(subscription_id=sub.subscription_id)
                             .execution_options(populate_existing=True))).all()


async def run(db):
    await InboxWorker().process_inbox_queue(db)
    await db.commit()


async def test_atomic_rejections(client, graph_delivery, db_session, monkeypatch):
    sub, mapping, item = graph_delivery
    for bad in ({"clientState":None},{"clientState":"wrong"},{"tenantId":str(uuid4())},
                {"subscriptionId":str(uuid4())},{"resource":"users/other/messages/opaque"},
                {"resource":item["resource"]+"X","resourceData":{}},
                {"resourceData":{"id":"wrong"}},{"resourceData":{"id":"opaque"}},
                {"lifecycleEvent":"subscriptionRemoved"},{"encryptedContent":{}},
                {"subscriptionExpirationDateTime":"invalid"}):
        result = await client.post(URL,json={"value":[item,{**item,**bad}]})
        assert result.status_code == 403
        assert item["clientState"] not in result.text
    absent = dict(item)
    del absent["clientState"]
    assert (await client.post(URL,json={"value":[absent]})).status_code == 403
    for name, value in (("MS_GRAPH_WEBHOOK_ENABLED",False),("MS_GRAPH_WEBHOOK_SECRET",None),
                        ("MS_GRAPH_PROVIDER","unknown"),("MS_GRAPH_PROVIDER","mock")):
        with monkeypatch.context() as patch:
            patch.setattr(settings,name,value)
            assert (await client.post(URL,json={"value":[item]})).status_code == 403
    assert not await rows(db_session,sub)


async def test_replay_concurrent(client, graph_delivery, db_session, TestingSessionLocal):
    sub, mapping, item = graph_delivery
    async def deliver():
        return await client.post(URL,json={"value":[item,item]})
    assert all(r.status_code == 202 for r in await asyncio.gather(deliver(),deliver()))
    event, = await rows(db_session,sub)
    assert (event.tenant_id,event.project_id) == (sub.tenant_id,sub.project_id)
    assert set(event.payload) == {"kind","mapping","target","seal"}
    assert all(x not in str(event.payload) for x in ("private", item["clientState"], "opaque"))
    async with TestingSessionLocal() as other:
        await asyncio.gather(run(db_session),run(other))
    assert (await deliver()).status_code == 202
    await run(db_session)
    event, = await rows(db_session,sub)
    assert event.status == "PROCESSED"
    audit, = (await db_session.scalars(select(AuditEvent).filter_by(actor_id=sub.audit_actor_id))).all()
    assert audit.entity_id == mapping.internal_entity_id and audit.project_id == sub.project_id
    assert audit.new_value == {"kind":"updated"}
    item["resourceData"]["@odata.etag"] = "second"
    assert (await deliver()).status_code == 202
    assert len(await rows(db_session,sub)) == 2


def lifecycle(item,kind):
    return dict(lifecycleEvent=kind, **{k:v for k,v in item.items()
                                      if k not in ("resource","resourceData","changeType")})


@pytest.mark.parametrize("kind",["subscriptionRemoved","missed","reauthorizationRequired"])
async def test_lifecycle(client, graph_delivery, db_session, kind):
    sub, _, item = graph_delivery
    expiry = sub.expiration_date
    body = {"value":[lifecycle(item,kind)]}
    assert (await client.post(URL,json=body)).status_code == 202
    await run(db_session)
    await db_session.refresh(sub)
    assert sub.lifecycle_status == kind and sub.expiration_date == expiry
    assert (await client.post(URL,json=body)).status_code == 202
    assert len(await rows(db_session,sub)) == 1
    if kind == "subscriptionRemoved":
        assert (await client.post(URL,json={"value":[item]})).status_code == 403


@pytest.mark.parametrize("change",["project","tenant","actor","mapping","legacy","expiry","key","tamper"])
async def test_worker_revalidation(client, graph_delivery, db_session, security_data, change, monkeypatch):
    sub, mapping, item = graph_delivery
    if change != "mapping":
        item = lifecycle(item,"subscriptionRemoved")
    assert (await client.post(URL,json={"value":[item]})).status_code == 202
    event, = await rows(db_session,sub)
    if change == "project":
        sub.project_id = security_data["p_b"].id
    elif change == "tenant":
        event.tenant_id = security_data["p_b"].tenant_id
    elif change == "actor":
        sub.audit_actor_id = security_data["u_qa"].id
    elif change == "mapping":
        mapping.internal_entity_id = security_data["e2"].id
    elif change == "legacy":
        event.payload = item
    elif change == "expiry":
        sub.expiration_date = datetime.now(timezone.utc)-timedelta(hours=1)
    elif change == "key":
        monkeypatch.setattr(settings,"MS_GRAPH_WEBHOOK_SECRET",uuid4().hex)
    else:
        event.payload = {**event.payload,"kind":"missed"}
    await db_session.commit()
    await run(db_session)
    await db_session.refresh(sub)
    assert sub.lifecycle_status == "active"
    assert (await rows(db_session,sub))[0].status == "FAILED"
    assert not await db_session.scalar(select(AuditEvent).filter_by(actor_id=sub.audit_actor_id,
                                                                    action="MS_GRAPH_WEBHOOK"))



async def test_distinct_owners(client, graph_delivery, db_session, security_data):
    from app.services.graph_inbox import client_state

    first, mapping, item = graph_delivery
    sibling = Project(tenant_id=first.tenant_id,name="Sibling")
    db_session.add(sibling)
    await db_session.flush()
    item = dict(lifecycle(item,"missed"), id="same-id")
    batch = [item]
    owners = [first]
    for project in (sibling,security_data["p_b"]):
        tenant = await db_session.get(Tenant,project.tenant_id)
        if not tenant.entra_tenant_id:
            tenant.entra_tenant_id = str(uuid4())
        actor = User(tenant_id=tenant.id, name="Service", email=uuid4().hex+"@example.invalid", disabled=True)
        db_session.add(actor)
        await db_session.flush()
        sub = MicrosoftSubscription(tenant_id=tenant.id, project_id=project.id, audit_actor_id=actor.id,
            subscription_id=str(uuid4()), resource=first.resource, lifecycle_status="active",
            expiration_date=first.expiration_date)
        db_session.add(sub)
        await db_session.flush()
        owners.append(sub)
        db_session.add(MicrosoftResourceMapping(tenant_id=tenant.id,subscription_ref=sub.id,
            microsoft_resource_type="message",microsoft_resource_id="opaque",
            internal_entity_type="QualityEvent",internal_entity_id=mapping.internal_entity_id))
        batch.append(dict(item,tenantId=tenant.entra_tenant_id,subscriptionId=sub.subscription_id,
                          clientState=client_state(sub,tenant.entra_tenant_id)))
    await db_session.commit()
    for forged in batch[1:]:
        crossed = dict(forged, clientState=item["clientState"])
        assert (await client.post(URL,json={"value":[crossed]})).status_code == 403
        # The foreign mapping points at the first project's event. Even the correct state must fail.
        changed = dict(forged,changeType="created",resource=first.resource+"/opaque")
        del changed["lifecycleEvent"]
        assert (await client.post(URL,json={"value":[changed]})).status_code == 403
    for _ in range(2):
        assert (await client.post(URL,json={"value":batch})).status_code == 202
    assert (await client.post(URL,json={"value":[dict(item,lifecycleEvent="subscriptionRemoved")]})).status_code == 403
    await run(db_session)
    for owner in owners:
        event, = await rows(db_session,owner)
        assert event.status == "PROCESSED" and event.project_id == owner.project_id
        assert event.tenant_id == owner.tenant_id and owner.lifecycle_status == "missed"


async def test_disabled_worker_and_failure(client, graph_delivery, db_session, monkeypatch):
    from app.services import graph_inbox

    sub, _, item = graph_delivery
    body = {"value":[lifecycle(item,"subscriptionRemoved")]}
    assert (await client.post(URL,json=body)).status_code == 202
    with monkeypatch.context() as patch:
        patch.setattr(settings,"MS_GRAPH_WEBHOOK_ENABLED",False)
        await run(db_session)
        assert (await rows(db_session,sub))[0].status == "PENDING"
    def fail(**kwargs):
        raise RuntimeError("private")
    with monkeypatch.context() as patch:
        patch.setattr(graph_inbox,"AuditEvent",fail)
        await run(db_session)
    await db_session.refresh(sub)
    assert sub.lifecycle_status == "active"
    event, = await rows(db_session,sub)
    assert event.retry_count == 1 and event.error_info == "Processing failed"
    event.next_attempt_at = None
    await db_session.commit()
    await run(db_session)
    await db_session.refresh(sub)
    assert sub.lifecycle_status == "subscriptionRemoved"


async def test_legacy_and_reconciliation(client, graph_delivery, db_session):
    from app.services.microsoft_subscription_service import MicrosoftSubscriptionService
    sub, mapping, item = graph_delivery
    sub.project_id = None
    await db_session.commit()
    assert (await client.post(URL,json={"value":[item]})).status_code == 403
    with pytest.raises(ValueError):
        await MicrosoftSubscriptionService().handle_lifecycle_notification(
            db_session,"subscriptionRemoved",sub.subscription_id,sub.tenant_id)
    assert not await rows(db_session,sub)


async def test_commit_failure(client, graph_delivery, db_session, monkeypatch):
    from sqlalchemy.ext.asyncio import AsyncSession
    sub, _, item = graph_delivery
    async def fail(self):
        raise RuntimeError("private")
    with monkeypatch.context() as patch:
        patch.setattr(AsyncSession,"commit",fail)
        response = await client.post(URL,json={"value":[item]})
        assert response.status_code == 503 and "private" not in response.text
    assert not await rows(db_session,sub)



async def test_access_log_scope_and_duplicate_fields(client, graph_delivery):
    from httpx import AsyncClient, ASGITransport
    from app.main import app

    seen = []
    async def probe(scope, receive, send):
        async def capture(message):
            if message["type"] == "http.response.start":
                seen.append(scope["query_string"])
            await send(message)
        await app(scope,receive,capture)
    async with AsyncClient(transport=ASGITransport(app=probe),base_url="http://test") as ac:
        result = await ac.post(URL+"?validationToken=opaque")
    assert seen == [b""] and result.text == "opaque"
    assert (await client.post(URL,content='{"value":[],"value":[]}')).status_code == 400
    assert (await client.post(URL,json={"validationTokens":[],"value":[graph_delivery[2]]})).status_code == 400


@pytest.mark.parametrize("kind",["created","deleted"])
async def test_resource_without_id(client, graph_delivery, db_session, kind):
    sub, mapping, item = graph_delivery
    item.pop("resourceData")
    item["changeType"] = kind
    assert (await client.post(URL,json={"value":[item,item]})).status_code == 202
    await run(db_session)
    event, = await rows(db_session,sub)
    assert event.status == "PROCESSED" and event.payload["mapping"] == mapping.id
