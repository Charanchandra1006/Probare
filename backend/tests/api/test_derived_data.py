"""Run through the guarded Phase 1B.3 PostgreSQL fixture only."""
import asyncio
import csv
import io
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select, text, update, delete

from app.models.core import ProjectMember
from app.models.quality import QualityEvent
from app.models.integration import AuditEvent, ReportRun, ReportTemplate
from app.services.reporting_service import ReportingService
from test_admin_roles import GRANTS, headers, scope
from test_security_matrix import security_data

pytestmark = pytest.mark.asyncio
ROOT = "/api/v1/projects/"


@pytest.fixture
async def blind(client, scope):
    project, sibling, _, users = scope
    url = ROOT + project.id + "/calibrations"
    lead, first, second = users[GRANTS[2]], users["member"], users[GRANTS[1]]
    body = {"title": "Review", "participantIds": [first.id, second.id]}
    res = await client.post(url, headers=headers(lead), json=body)
    assert res.status_code == 201
    return url, url+"/"+res.json()["id"], lead, first, second


async def score(client, url, actor, target, value, notes):
    return await client.post(f"{url}/participants/{target.id}/score", headers=headers(actor),
                             json={"score": value, "notes": notes})


async def test_blind(client, blind):
    url, detail, lead, first, second = blind
    result = await score(client, detail, first, first, 0, "private")
    assert result.status_code == 200
    assert result.json()["finalCalibratedScore"] is None and result.json()["scoreVariance"] is None
    before = (await client.get(url, headers=headers(second))).json()
    assert len(before) == 1 and "private" not in str(before)
    assert (await score(client, detail, first, first, 92, "changed")).status_code == 200
    assert before == (await client.get(url, headers=headers(second))).json()
    response = await score(client, detail, second, second, 0, "own")
    assert response.status_code == 200
    before = (await client.get(url, headers=headers(second))).json()
    assert before[0]["readyToReveal"] and "changed" not in str(before)
    assert (await score(client, detail, first, first, 17, "another")).status_code == 200
    assert before == (await client.get(url, headers=headers(second))).json()
    assert response.json() == (await score(client, detail, second, second, 0, "own")).json()


async def test_impersonation(client, blind, scope):
    url, detail, lead, first, second = blind
    outsider = scope[-1]["admin"]
    for actor in (lead, first, outsider):
        assert (await score(client, detail, actor, second, 55, "spoof")).status_code == 403
    assert (await score(client, detail, outsider, outsider, 55, "extra")).status_code == 403
    assert (await client.get(url, headers=headers(outsider))).json() == []


async def test_audit_redaction(client, security_data, db_session):
    event, actor = security_data["e1"], security_data["u_qa"]
    db_session.add(AuditEvent(tenant_id=actor.tenant_id, project_id=event.project_id,
                              actor_id=actor.id, action="STATUS_CHANGED", entity_type="QualityEvent",
                              entity_id=event.id, old_value={"status": "Logged", "name": "private"},
                              new_value={"status": {"secret": "private"}}, reason="private"))
    await db_session.commit()
    url = ROOT + event.project_id
    response = await client.get(url+"/audit-trail", headers=headers(actor))
    assert response.status_code == 200 and len(response.json()) == 1
    assert all(s not in response.text for s in ("private", actor.email, actor.id))
    assert response.json()[0]["old_value"] == {"status": "Logged"}
    for who in [actor, security_data["u_emp1"]]:
        history = await client.get(url+"/quality-events", headers=headers(who))
        assert history.status_code == 200 and "private" not in history.text
    assert (await client.get(url+"/audit-trail", headers=headers(security_data["u_emp1"]))).status_code == 403


def extra_event(source, suffix, **overrides):
    fields = {name: getattr(source, name) for name in (
        "tenant_id", "project_id", "title", "description", "employee_id", "team_id", "process_id",
        "sub_process_id", "error_type_id", "sop_id", "severity", "status", "owner_id", "created_by_id",
        "customer_impact", "sla_status")}
    return QualityEvent(event_number=source.event_number + suffix, **{**fields, **overrides})


async def test_own_register(client, security_data, db_session):
    actor, project = security_data["u_emp1"], security_data["p_a"]
    db_session.add_all([extra_event(security_data["e2"], str(i), **{field: actor.id})
                        for i, field in enumerate(["employee_id", "owner_id", "created_by_id"])])
    await db_session.commit()
    url = ROOT + project.id + "/reports/templates"
    result = await client.get(url, headers=headers(actor))
    assert result.status_code == 200 and len(result.json()) == 1
    tpl = result.json()[0]["id"]
    result = await client.get(f"{url}/{tpl}/download", headers=headers(actor))
    assert result.status_code == 200
    rows = list(csv.reader(io.StringIO(result.text)))
    expected = (await db_session.execute(text("""
        select event_number,title,severity,status,process_id,coalesce(sla_status,''),
        to_char(created_at at time zone 'UTC','YYYY-MM-DD HH24:MI "UTC"')
        from quality_events where project_id=:p and tenant_id=:t
        and :u in (employee_id, owner_id, created_by_id) order by created_at desc,id
    """), dict(p=project.id, t=actor.tenant_id, u=actor.id))).all()
    assert rows[0] == ["Error ID","Title","Severity","Status","Process Area","SLA Status","Created At"]
    assert rows[1:] == [list(r) for r in expected] and len(rows) == 5
    assert (await client.post(f"{url}/{tpl}/run", headers=headers(actor), json={})).status_code == 403


async def test_reveal_and_consensus(client, blind, scope, db_session):
    url, detail, lead, first, second = blind
    reveal = detail + "/reveal"
    consensus = detail + "/consensus"
    rationale = {"decisionRationale": "Aligned", "finalCalibratedScore": 99}
    assert (await client.post(reveal, headers=headers(lead))).status_code == 409
    assert (await client.patch(consensus, headers=headers(lead), json=rationale)).status_code == 409
    results = await asyncio.gather(score(client, detail, first, first, 0, "zero"),
                                   score(client, detail, second, second, 82.5, "peer"))
    assert all(r.status_code == 200 and r.json()["finalCalibratedScore"] is None for r in results)
    for actor in [lead, first, second]:
        view = (await client.get(url, headers=headers(actor))).json()[0]
        assert view["readyToReveal"] and not view["revealed"]
        assert view["scoreVariance"] is view["finalCalibratedScore"] is view["decisionRationale"] is None
        for p in view["participants"]:
            assert p["submitted"]
            if p["id"] != actor.id:
                assert p["score"] is None and p["notes"] == ""
            elif actor == first:
                assert p["score"] == 0 and p["notes"] == "zero"
    for actor in [first, second, scope[-1]["admin"]]:
        assert (await client.post(reveal, headers=headers(actor))).status_code == 403
    assert (await client.patch(consensus, headers=headers(lead), json=rationale)).status_code == 409
    assert (await client.delete(detail, headers=headers(lead))).status_code == 409
    responses = await asyncio.gather(*[client.post(reveal, headers=headers(lead)) for _ in range(2)])
    assert sorted(r.status_code for r in responses) == [200, 409]
    assert (await score(client, detail, first, first, 100, "rewrite")).status_code == 409
    assert (await client.patch(consensus, headers=headers(first), json=rationale)).status_code == 403
    assert (await client.patch(consensus, headers=headers(lead), json=rationale)).status_code == 200
    view = (await client.get(url, headers=headers(first))).json()[0]
    assert (view["status"], view["decisionRationale"], view["finalCalibratedScore"],
            view["scoreVariance"]) == ("Completed", "Aligned", 41.2, 82.5)
    assert {(p["score"], p["notes"]) for p in view["participants"]} == {(0, "zero"), (82.5, "peer")}
    audits = (await db_session.scalars(select(AuditEvent).filter_by(entity_id=view["id"]))).all()
    assert {(a.action, a.actor_id) for a in audits} == {
        ("CREATE_CALIBRATION", lead.id), ("REVEAL_CALIBRATION", lead.id),
        ("SUBMIT_SCORE", first.id), ("SUBMIT_SCORE", second.id), ("CALIBRATION_CONSENSUS", lead.id)}
    assert len(audits) == 5 and all(not a.new_value and not a.old_value for a in audits)
    trail = await client.get(url.removesuffix("/calibrations")+"/audit-trail", headers=headers(lead))
    assert trail.json() == []


async def test_invalid_roster_and_revocation(client, blind, scope, db_session):
    url, detail, lead, first, second = blind
    project, sibling, _, users = scope
    for name in ["foreign", "duplicate", "none", "mixed", "sibling", GRANTS[0]]:
        res = await client.post(url, headers=headers(lead),
                                json=dict(title="Invalid", participantIds=[first.id, users[name].id]))
        assert res.status_code == 422
    assert (await client.post(url, headers=headers(first), json={"title":"No"})).status_code == 403
    assert (await score(client, detail.replace(project.id, sibling.id), first, first, 1, "")).status_code == 404
    for actor in (first, second):
        assert (await score(client, detail, actor, actor, 50, "hidden")).status_code == 200
    await db_session.execute(delete(ProjectMember).filter_by(project_id=project.id, user_id=second.id))
    await db_session.commit()
    assert (await client.post(detail+"/reveal", headers=headers(lead))).status_code == 409
    assert (await client.get(url, headers=headers(second))).status_code == 403
    assert (await client.get(url, headers=headers(first))).json() == []


@pytest.fixture
async def store(monkeypatch):
    from app.services import reporting_service
    captured = {}
    async def upload(content, object_name, **kwargs):
        captured[object_name] = content.read()
        return object_name
    adapter = AsyncMock()
    adapter.destination = "inert"
    adapter.upload_file.side_effect = upload
    adapter.generate_presigned_url.return_value = "https://storage.invalid/temporary"
    monkeypatch.setattr(reporting_service, "report_storage", lambda: adapter)
    return captured, adapter


async def test_export_oracle(TestingSessionLocal, client, security_data, db_session, store):
    actor, project = security_data["u_qa"], security_data["p_a"]
    await db_session.execute(update(ProjectMember).filter_by(project_id=project.id, user_id=actor.id)
                             .values(role="Quality Governance"))
    db_session.add_all([extra_event(security_data["e1"], "s", severity="LOW"),
                        extra_event(security_data["e1"], "l", sla_status="BREACHED")])
    security_data["e1"].title = '  =inert, "quoted"\nnext'
    security_data["e1"].event_number = "000123"
    security_data["e2"].status = "Closed"
    await db_session.commit()
    url = ROOT+project.id+"/reports"
    auth = headers(actor)
    data = dict(name="Compound & QA", report_type="Register",
                columns=["title","event_number","team_name","employee_name","owner_name","status",
                         "severity","sla_status","created_at","root_cause"],
                filters=dict(status=["Logged","Draft"], severity=["HIGH"], sla_status=["ON_TRACK"]))
    result = await client.post(url+"/templates", headers=auth, json=data)
    assert result.status_code == 201
    template = url+"/templates/"+result.json()["id"]
    expected = (await db_session.execute(text("""
        select e.title,e.event_number,t.name,employee.name,owner.name,e.status,e.severity,e.sla_status,
          to_char(e.created_at at time zone 'UTC','YYYY-MM-DD HH24:MI "UTC"'),coalesce(rc.primary_category,'')
        from quality_events e join users employee on employee.id=e.employee_id and employee.tenant_id=e.tenant_id
        join users owner on owner.id=e.owner_id and owner.tenant_id=e.tenant_id
        join teams t on t.id=e.team_id and t.tenant_id=e.tenant_id
        left join root_causes rc on rc.quality_event_id=e.id and rc.project_id=e.project_id and rc.tenant_id=e.tenant_id
        where e.tenant_id=:t and e.project_id=:p and e.status in ('Logged','Draft')
          and e.severity='HIGH' and e.sla_status='ON_TRACK' order by e.created_at desc,e.id
    """), dict(t=actor.tenant_id,p=project.id))).all()
    assert len(expected) == 1
    oracle = [["Title","Error ID","Team","Employee","Owner","Status","Severity","SLA Status","Created At","Root Cause"],
              list(expected[0])]
    live = await client.get(template+"/download",headers=auth)
    assert live.status_code == 200 and list(csv.reader(io.StringIO(live.text))) == oracle
    assert (await client.get(template+"/download",headers=headers(security_data["u_emp1"]))).status_code == 404
    assert 'filename="compound---qa-' in live.headers["content-disposition"]
    assert oracle[1][1] == "000123"
    for fmt in ["csv", "json"]:
        result = await client.post(template+"/run", headers=auth,json={"export_format":fmt})
        assert result.status_code == 202
        rid = result.json()["id"]
        from app.workers.jobs import run_one
        assert result.json()["status"] == "pending"
        assert await run_one(TestingSessionLocal, ReportRun, rid)
        status = await client.get(url+"/runs/"+rid,headers=auth)
        assert status.json()["status"] == "completed" and status.json()["storage_key"] is None
        run = await db_session.get(ReportRun, rid)
        content = store[0][run.storage_key].decode()
        assert run.row_count == 1
        if fmt == "csv":
            assert list(csv.reader(io.StringIO(content))) == oracle
        else:
            import json
            assert json.loads(content)["rows"] == [dict(zip(data["columns"], expected[0]))]
        download = url+"/runs/"+rid+"/download"
        response = await client.get(download, headers=auth)
        assert response.status_code == 200 and response.json()["expires_in"] == 60
        store[1].generate_presigned_url.assert_awaited_with(run.storage_key, expiration_seconds=60)
    security_data["e1"].title = "Changed"
    await db_session.commit()
    assert (await client.get(download,headers=auth)).status_code == 404
    assert store[1].generate_presigned_url.await_count == 2


async def test_artifact_scope(client, scope, db_session, store):
    project, sibling, foreign, users = scope
    actor = users["member"]
    url = ROOT + project.id + "/reports"
    service = ReportingService(db_session)
    tpl = (await service.get_templates(project.tenant_id, project.id, actor.id))[0]
    run = await service.trigger_run(tpl.id, project.tenant_id, actor.id, project.id)
    await service.process_report_run(run.id)
    status = url+"/runs/"+run.id
    for path, who in [(status,users["admin"]), (status.replace(project.id,sibling.id),actor),
                      (status.replace(project.id,foreign.id),users["foreign"])]:
        for suffix in ("","/download"):
            assert (await client.get(path+suffix,headers=headers(who))).status_code == 404
    store[1].destination = "different"
    assert (await client.get(status+"/download",headers=headers(actor))).status_code == 404
    store[1].destination = "inert"
    run.error_detail = "private"
    run.storage_key = "reports/other"
    await db_session.commit()
    assert (await client.get(status,headers=headers(actor))).status_code == 404
    assert (await client.get(status+"/download",headers=headers(actor))).status_code == 404
    run.storage_key = next(iter(store[0]))
    run.completed_at = datetime.now(timezone.utc)-timedelta(days=2)
    await db_session.commit()
    assert (await client.get(status+"/download",headers=headers(actor))).status_code == 404
    run.scope = None
    await db_session.commit()
    assert (await client.get(status,headers=headers(actor))).status_code == 404
    store[1].generate_presigned_url.assert_not_awaited()


@pytest.mark.parametrize("revoke", [False, True])
async def test_schedule(client, scope, db_session, store, revoke):
    project, sibling, _, users = scope
    creator, viewer = users[GRANTS[2]], users["member"]
    url = ROOT+project.id+"/reports"
    body = dict(name="Scheduled", report_type="Register", columns=["event_number"],
                cron_schedule="0 0 * * *", recipients=[viewer.id])
    assert (await client.post(url+"/templates",headers=headers(viewer),json=body)).status_code == 403
    for name in ("foreign","mixed","sibling"):
        rejected = await client.post(url+"/templates",headers=headers(creator),
                                     json={**body,"recipients":[users[name].id]})
        assert rejected.status_code == 403
    res = await client.post(url+"/templates",headers=headers(creator),json=body)
    assert res.status_code == 201
    service = ReportingService(db_session)
    run = await service.trigger_run(res.json()["id"],project.tenant_id,creator.id,project.id,"scheduled")
    path = url+"/runs/"+run.id+"/download"
    async def demote():
        await db_session.execute(update(ProjectMember).filter_by(project_id=project.id,user_id=viewer.id)
                                 .values(role=GRANTS[0]))
        await db_session.commit()
    if revoke:
        await demote()
    await service.process_report_run(run.id)
    assert run.status == ("failed" if revoke else "completed")
    assert len(store[0]) == int(not revoke)
    if not revoke:
        assert (await client.get(path,headers=headers(viewer))).status_code == 200
        await demote()
    assert (await client.get(path,headers=headers(viewer))).status_code == 403
    assert (await client.get(path,headers=headers(creator))).status_code == 403


async def test_bulk_id_export(TestingSessionLocal, client, security_data, db_session):
    from app.models.integration import BulkOperationItem
    from app.api.v1.routers.bulk import get_bulk_service
    event, qa, employee = (security_data[k] for k in ("e1", "u_qa", "u_emp1"))
    url = ROOT+event.project_id+"/bulk/"
    payload = dict(operation_type="export", filter_criteria={"ids":[event.id,"unrelated"]}, operation_payload={})
    assert (await client.post(url, headers=headers(employee), json=payload)).status_code == 403
    res = await client.post(url, headers=headers(qa), json=payload)
    assert res.status_code == 202 and res.json()["total_count"] == 1
    from app.workers.jobs import run_one, BulkOperationJob
    assert res.json()["status"] == "pending"
    assert await run_one(TestingSessionLocal, BulkOperationJob, res.json()["id"])
    path = url+res.json()["id"]
    assert (await client.get(path,headers=headers(qa))).json()["status"] == "completed"
    assert (await client.get(path+"/items",headers=headers(qa))).json() == [
        dict(entity_id=event.id,success=True,error_detail=None,old_value=None,new_value=None)]
    await db_session.execute(update(BulkOperationItem).filter_by(job_id=res.json()["id"]).values(entity_id="foreign"))
    await db_session.commit()
    assert (await client.get(path,headers=headers(qa))).status_code == 404
    service = get_bulk_service(db_session)
    job = await service.create_job(qa.tenant_id, event.project_id, "export", qa.id, {"ids":[event.id]}, {})
    await db_session.execute(delete(ProjectMember).filter_by(project_id=event.project_id, user_id=qa.id))
    await db_session.commit()
    await service.process_job(job.id)
    assert job.status == "failed"
    assert (await client.get(url+job.id+"/items",headers=headers(qa))).status_code == 403


async def test_template_validation_and_rebinding(client, scope, db_session, store):
    project, sibling, _, users = scope
    actor = users["member"]
    url = ROOT+project.id+"/reports/templates"
    for spec in [dict(columns=["__dict__"]), dict(columns=["status"], filters={"other":["hidden"]})]:
        res = await client.post(url, headers=headers(users["admin"]), json=dict(name="Bad",report_type="X",**spec))
        assert res.status_code == 422
    service = ReportingService(db_session)
    tpl = (await service.get_templates(project.tenant_id,project.id,actor.id))[0]
    run = await service.trigger_run(tpl.id,project.tenant_id,actor.id,project.id)
    tpl.project_id = sibling.id
    await db_session.commit()
    await service.process_report_run(run.id)
    assert run.status == "failed" and store[0] == {}
    for pid in (project.id, sibling.id):
        assert (await client.get(ROOT+pid+"/reports/runs/"+run.id,headers=headers(actor))).status_code == 404


async def test_legacy_held(client, scope, db_session):
    from app.models.calibration import CalibrationSession
    project, _, _, users = scope
    actor = users["admin"]
    url = ROOT+project.id
    tpl = ReportTemplate(tenant_id=project.tenant_id,project_id=project.id,created_by=actor.id,
                         name="Private",report_type="X",columns=["status"],filters={},
                         recipients=[actor.id],cron_schedule="0 0 * * *")
    session = CalibrationSession(tenant_id=project.tenant_id,project_id=project.id,title="Legacy",
                                 scheduled_date=datetime.now(timezone.utc),status="Completed",process_id="Review")
    db_session.add_all([tpl,session])
    await db_session.commit()
    auth = headers(actor)
    assert (await client.get(url+"/calibrations",headers=auth)).json() == []
    assert (await client.post(url+"/calibrations/"+session.id+"/reveal",headers=auth)).status_code == 404
    assert (await client.get(url+"/reports/templates",headers=auth)).json() == []
    assert (await client.get(url+"/reports/templates/"+tpl.id+"/download",headers=auth)).status_code == 404


async def test_snapshot_and_recipient_failure(client, scope, db_session, store):
    project, _, _, users = scope
    actor = users["member"]
    auth = headers(actor)
    url = ROOT+project.id+"/reports"
    service = ReportingService(db_session)
    tpl = (await service.get_templates(project.tenant_id,project.id,actor.id))[0]
    run = await service.trigger_run(tpl.id,project.tenant_id,actor.id,project.id)
    store[1].upload_file.side_effect = RuntimeError("private")
    await service.process_report_run(run.id)
    assert run.status == "failed" and run.storage_key is None
    res = await client.get(url+"/runs/"+run.id, headers=auth)
    assert res.json()["error_detail"] == "Report unavailable" and "private" not in res.text
    assert (await client.get(url+"/runs/"+run.id+"/download",headers=auth)).status_code == 404
    store[1].generate_presigned_url.assert_not_awaited()


async def test_raw_projection():
    from app.services.reporting_service import csv_text
    for value in (None, "000123", "-2", "+1", "@ref", "\ttext", 'a,"b"\nc'):
        body = csv_text(["root_cause"], [{"root_cause": value}])
        assert list(csv.reader(io.StringIO(body))) == [["Root Cause"], [value or ""]]


async def test_report_storage_contract(monkeypatch):
    import httpx
    from app.integrations.storage import supabase_adapter as provider
    from app.core.config import settings

    origin = "https://synthetic.supabase.co"
    key = "reports/t/p/run/" + "0"*64 + ".csv"
    bucket = "isolated"
    canonical = f"/object/sign/{bucket}/{key}?token=inert"
    details = dict(id=bucket, name=bucket, public=False)
    signed = canonical
    stored = {}
    posts = []
    def handle(req):
        path = req.url.path
        if req.method == "GET":
            assert path == "/storage/v1/bucket/isolated"
            return httpx.Response(200, json=details)
        posts.append(path)
        if path == f"/storage/v1/object/{bucket}/{key}":
            assert req.headers.get("x-upsert", "false") == "false"
            if key in stored:
                return httpx.Response(409)
            stored[key] = req.content
            return httpx.Response(200, json={"Key": bucket+"/"+key})
        assert path == "/storage/v1"+canonical.split("?")[0]
        import json
        assert json.loads(req.content) == {"expiresIn":60}
        return httpx.Response(200, json={"signedURL":signed})

    client_class = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: client_class(transport=httpx.MockTransport(handle), **kw))
    for name, value in dict(STORAGE_PROVIDER="supabase", SUPABASE_URL=origin,
                            SUPABASE_SERVICE_ROLE_KEY="inert", SUPABASE_STORAGE_BUCKET=bucket).items():
        monkeypatch.setattr(settings, name, value)
    adapter = provider.report_storage()
    async def upload():
        return await adapter.upload_file(io.BytesIO(b"first"), object_name=key, content_type="text/csv")
    async def sign():
        return await adapter.generate_presigned_url(key, expiration_seconds=60)
    with pytest.raises(RuntimeError):
        await adapter.generate_presigned_url(key.replace("/run/", "/../"), expiration_seconds=60)
    with pytest.raises(RuntimeError):
        await adapter.generate_presigned_url(key, expiration_seconds=3600)
    assert not posts
    assert await upload() == key
    with pytest.raises(RuntimeError):
        await upload()
    assert stored == {key:b"first"}
    assert await sign() == origin+"/storage/v1"+canonical
    for signed in ("https://other.invalid/storage/v1"+canonical, canonical.replace("isolated","other"),
                   canonical.replace("/run/", "/other/"), canonical+"&token=second", canonical.split("?")[0]):
        with pytest.raises(RuntimeError):
            await sign()
    posts.clear()
    for details in ({"id":bucket,"name":bucket,"public":True}, {}, {"id":"other","name":bucket,"public":False}):
        for operation in (upload, sign):
            with pytest.raises(RuntimeError):
                await operation()
    assert not posts
    for bad in ("http://synthetic.supabase.co", origin+"@other.invalid", origin+"/path"):
        monkeypatch.setattr(settings, "SUPABASE_URL", bad)
        with pytest.raises(RuntimeError):
            provider.report_storage()
    monkeypatch.setattr(settings, "STORAGE_PROVIDER", "minio")
    with pytest.raises(RuntimeError):
        provider.report_storage()
