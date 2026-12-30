"""Synthetic data and single-user observations, invoked only by baseline.py."""
import hashlib
import time
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import httpx
import psutil
from sqlalchemy import event, insert, text

from app.core.database import AsyncSessionLocal
from app.core.roles import ALLOWED_ROLES
from app.main import app
from app.integrations.ai.mock_provider import MockAIProvider
from app.models import calibration as cal, core, integration as jobs, quality as q, rag
from app.services.rag_service import _local_hash_embedding
from app.workers.outbox_worker import OutboxWorker

SEED = 2204932
CLOCK = datetime(2026, 1, 1, tzinfo=UTC)
QUESTION = "amber interlock reset approval"
UPLOAD = b"Phase zero synthetic evidence\n"
CSV = b"event_number,title\nQE-a0-000000,Amber interlock\n"


def key(label):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"phase0/{SEED}/{label}"))


def row(label, **values):
    return dict(id=key(label), created_at=CLOCK, updated_at=CLOCK, **values)


async def seed(conn, size, chunks):
    async def put(model, *records):
        await conn.execute(insert(model.__table__), list(records))

    for tenant in ("a", "b"):
        tid = key(tenant)
        await put(core.Tenant, row(tenant, name="Synthetic " + tenant))
        users = [key(f"{tenant}/u{i}") for i in range(8)]
        teams = [key(f"{tenant}/team{i}") for i in range(2)]
        await put(core.User, *[row(f"{tenant}/u{i}", tenant_id=tid, name=f"Actor {i}",
                                   email=f"{tenant}{i}@example.invalid") for i in range(8)])
        await put(core.Team, *[row(f"{tenant}/team{i}", tenant_id=tid,
                                   name=f"Team {i}") for i in range(2)])
        await put(core.DataScopeRule, row(tenant + "/scope", tenant_id=tid, user_id=users[0],
                                          entity_type="team", entity_id=teams[0], access_level="read"))
        # u7 has had its final membership revoked. There is no local disabled flag.
        for number in (0, 1):
            label = tenant + str(number)
            pid = key(label)
            scope = dict(tenant_id=tid, project_id=pid)
            await put(core.Project, row(label, tenant_id=tid, name=label, project_code="PRJ-" + label))
            roles = [0, 1, 1, 2, 3, 4, 2 if number == 0 else 0]
            await put(core.ProjectMember, *[
                row(f"{label}/member{i}", project_id=pid, user_id=users[i], role=ALLOWED_ROLES[role])
                for i, role in enumerate(roles) if i != 2 or number == 0])
            count = size if label == "a0" else 3
            for start in range(0, count, 500):
                events, history = [], []
                for i in range(start, min(start + 500, count)):
                    ref = f"{label}/e{i}"
                    when = CLOCK - timedelta(minutes=i // 3)
                    status = ("Under Review", "Logged", "Rebuttal Pending", "CAPA In Progress", "Closed")[i % 5]
                    item = row(ref, **scope, event_number=f"QE-{label}-{i:06d}",
                               title="Amber interlock" if i == 0 else f"Fixture {i}",
                               description="Synthetic check", employee_id=users[0 if i % 2 == 0 else 1],
                               team_id=teams[i % 2], process_id="assembly", sub_process_id="inspection",
                               error_type_id="interlock", sop_id="AMBER", severity="High" if i % 4 == 0 else "Low",
                               status=status, owner_id=users[3], created_by_id=users[1], customer_impact="None",
                               sla_due_at=when + timedelta(hours=24) if i % 5 != 1 else None,
                               sla_status=("ON_TRACK", "ON_TRACK", "PAUSED", "BREACHED", "COMPLETED")[i % 5],
                               closed_at=when + timedelta(hours=1) if i % 5 == 4 else None)
                    item.update(created_at=when, updated_at=when)
                    events.append(item)
                    history.append(row(ref + "/history", **scope, entity_type="QualityEvent",
                                       entity_id=item["id"], actor_id=users[1], action="CREATE",
                                       new_value={"status": status}))
                await put(q.QualityEvent, *events)
                await put(jobs.AuditEvent, *history)
            # One labeled result per project. Identical decoys outside a0 detect scope drift.
            n = chunks if label == "a0" else 1
            doc = key(label + "/doc")
            await put(rag.RagDocument, row(label + "/doc", **scope, title="Assembly", sop_code="AMBER",
                      file_name="synthetic.txt", mime_type="text/plain", uploaded_by_id=users[3],
                      checksum=hashlib.sha256(label.encode()).hexdigest(), chunk_count=n,
                      embedding_model="local-hash", status="indexed"))
            for start in range(0, n, 200):
                batch = []
                for i in range(start, min(n, start + 200)):
                    content = (QUESTION + " requires two reviewers" if i == 0
                               else f"Routine blue packaging instruction {i}")
                    batch.append(row(f"{label}/chunk{i}", **scope, document_id=doc, chunk_index=i,
                                     page_number=i + 1, content=content, token_estimate=len(content.split()),
                                     embedding=_local_hash_embedding(content)))
                await put(rag.RagChunk, *batch)
            if label != "a0":
                continue
            await put(q.Rebuttal, row("dispute", **scope, quality_event_id=key("a0/e2"),
                      category="Process", explanation="Synthetic review", submitted_by_id=users[0],
                      status="Pending QA"))
            await put(q.RootCause, row("rca", **scope, quality_event_id=key("a0/e3"),
                      primary_category="Process", completed_by_id=users[3]))
            await put(q.CorrectiveAction, row("capa", **scope, quality_event_id=key("a0/e3"),
                      title="Review", description="Synthetic", owner_id=users[3], priority="High",
                      due_date=CLOCK + timedelta(days=3), status="Open"))
            await put(q.SLAClock, *[
                row(f"clock{i}", **scope, quality_event_id=key(f"a0/e{i}"), stage="Review",
                    started_at=CLOCK, status=state, breached_at=CLOCK if i == 3 else None)
                for i, state in ((0, "running"), (2, "paused"), (3, "breached"), (4, "completed"))])
            await put(q.Evidence, row("file", **scope, quality_event_id=key("a0/e0"),
                      title="Synthetic", file_name="synthetic.txt", file_size=len(UPLOAD),
                      mime_type="text/plain", storage_key="fixture.txt", uploaded_by_id=users[1],
                      checksum=hashlib.sha256(UPLOAD).hexdigest()))
            await put(jobs.ReportTemplate, row("template", **scope, name="Fixture", report_type="event_summary",
                      columns=["event_number", "title"], created_by=users[3]))
            await put(jobs.ReportRun, row("export", tenant_id=tid, template_id=key("template"), row_count=1,
                      storage_key="fixture.csv", triggered_by=users[3], status="completed"))
            await put(cal.CalibrationSession, row("session", **scope, session_code="CAL-01",
                      title="Fixture", scheduled_date=CLOCK, process_id="assembly", status="In Progress"))
            await put(cal.CalibrationCase, row("case", **scope, session_id=key("session"),
                      quality_event_id=key("a0/e0")))
            for i in (1, 2, 3):  # u1/u2 reviewers, u3 facilitator scenario only
                await put(cal.CalibrationParticipant, row(f"participant{i}", **scope,
                          session_id=key("session"), user_id=users[i]))
                if i < 3:
                    await put(cal.CalibrationEvaluation, row(f"evaluation{i}", **scope, case_id=key("case"),
                              participant_id=key(f"participant{i}"), score=80.0 + i,
                              notes="Synthetic", submitted=i == 1))


async def measure(engine, size, chunks):
    # A write here must remain a child of the guarded local runner.
    from baseline import require
    require(engine.url.host == "127.0.0.1" and engine.url.database.startswith("p0_sample_")
            and engine.url.username == "p0", "unexpected fixture target")
    started = time.perf_counter()
    async with engine.begin() as conn:
        await seed(conn, size, chunks)
        result = await conn.execute(text("""
            SELECT count(*), count(*) FILTER (WHERE team_id=:team),
                   count(*) FILTER (WHERE severity='High')
              FROM quality_events WHERE tenant_id=:tenant AND project_id=:project
        """), {"team": key("a/team0"), "tenant": key("a"), "project": key("a0")})
        counts = list(result.one())
        require(counts == [size, (size + 1)//2, (size + 3)//4], "fixture counts changed")
        tables = ("tenants", "projects", "users", "project_members", "teams", "data_scope_rules",
                  "quality_events", "audit_events", "sla_clocks", "rebuttals", "root_causes",
                  "corrective_actions", "evidence", "report_runs", "calibration_participants",
                  "calibration_evaluations", "rag_documents", "rag_chunks")
        manifest = {t: await conn.scalar(text(f"select count(*) from {t}")) for t in tables}
    # Provider-only scenarios. User has no disabled column, so model the
    # disabled account as an inert identity record outside application tables.
    identities = [{"subject": key(t + "/u7"), "enabled": False, "memberships": []} for t in ("a", "b")]
    artifacts = {"fixture.txt": UPLOAD, "fixture.csv": CSV}
    report = dict(seed=SEED, disabled=len(identities), artifacts={p: len(b) for p, b in artifacts.items()},
                  seed_seconds=round(time.perf_counter()-started, 3), counts=manifest,
                  project_all_team_high=counts, requests={}, errors=[])
    sql = []
    waits = []
    pool = engine.sync_engine.pool
    acquire = pool.connect

    def timed_acquire():
        start = time.perf_counter()
        try:
            return acquire()
        finally:
            waits.append((time.perf_counter() - start) * 1000)

    @event.listens_for(engine.sync_engine, "before_cursor_execute")
    def before(conn, cursor, stmt, params, context, many):
        context.p0_started = time.perf_counter()

    @event.listens_for(engine.sync_engine, "after_cursor_execute")
    def after(conn, cursor, stmt, params, context, many):
        sql.append((time.perf_counter() - context.p0_started) * 1000)

    process = psutil.Process()
    api = "/api/v1/projects/" + key("a0")
    events = api + "/quality-events"
    endpoint = events + "/" + key("a0/e0")
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)

    async def request(label, method, path, actor=3, expected=200, **kwargs):
        headers = {"Authorization": "Bearer dev_" + key(f"a/u{actor}"), "Accept-Encoding": "identity"}
        if method != "GET":
            headers["Idempotency-Key"] = key(label)
        waits.clear()
        sql.clear()
        cpu = time.process_time()
        start = time.perf_counter()
        response = await client.request(method, path, headers=headers, **kwargs)
        report["requests"][label] = [response.status_code, len(response.content), len(sql),
                                     round((time.perf_counter() - start)*1000, 2), round(sum(sql), 2),
                                     round(sum(waits), 2), round((time.process_time() - cpu)*1000, 2),
                                     round(process.memory_info().rss / 1048576, 1)]
        if response.status_code != expected:
            report["errors"].append(label)
            return {}
        return response.json()

    with patch.object(pool, "connect", timed_acquire):
        async with app.router.lifespan_context(app), httpx.AsyncClient(transport=transport,
                                                                      base_url="http://test") as client:
            await request("live", "GET", "/health/live")
            ready = await request("ready", "GET", "/health/ready")
            report["dependencies"] = ready.get("checks")
            page = await request("list", "GET", events, params={"limit": 100})
            seen = {item["id"] for item in page.get("items", [])}
            report["first_page"] = [len(seen), page.get("total")]
            # Cap repeated page reads on large profiles. Exact SQL counts remain the oracle.
            for i in range(10):
                if not page.get("next_cursor"):
                    break
                page = await request(f"cursor{i}", "GET", events,
                                     params={"limit": 100, "cursor": page["next_cursor"]})
                seen.update(item["id"] for item in page.get("items", []))
            report["cursor_distinct"] = len(seen)
            if size <= 1000 and len(seen) != size:
                report["errors"].append("cursor omitted rows")
            scoped = await request("scoped", "GET", events, actor=0)
            report["scoped_total"] = scoped.get("total")
            if scoped.get("total") != counts[1]:
                report["errors"].append("scoped total")
            await request("detail", "GET", endpoint)
            matches = await request("search", "POST", events + "/nl-search", json={"query": "high severity"})
            report["search"] = [matches.get("total_matches"), matches.get("used_ai")]
            if matches.get("total_matches") != counts[2]:
                report["errors"].append("search count")
            result = await request("rag", "POST", api + "/rag/advise",
                                   json={"event_id": key("a0/e0"), "custom_question": QUESTION})
            cites = result.get("citations", [])
            report["retrieval"] = [len(cites), next((i + 1 for i, c in enumerate(cites)
                                     if c["page_number"] == 1 and c["document_id"] == key("a0/doc")), None),
                                     sum(c["document_id"] != key("a0/doc") for c in cites),
                                     result.get("used_ai")]
            if report["retrieval"][1] is None or report["retrieval"][2]:
                report["errors"].append("retrieval scope or relevance")
            provider = MockAIProvider()
            with patch("app.api.v1.routers.ai._get_provider", return_value=provider), \
                    patch.object(provider, "analyze", wraps=provider.analyze) as analyze:
                await request("categorize", "POST", "/api/v1/ai/categorize",
                              json={"event_id": key("a0/e0"), "description": "Amber interlock"})
                report["mock_ai_calls"] = analyze.await_count
                if analyze.await_count != 1:
                    report["errors"].append("mock AI call count")
            await request("patch", "PATCH", events + "/" + key("a0/e1"),
                          json={"title": "Updated synthetic case", "expected_version": 1})
            await request("dispute", "POST", endpoint + "/rebuttal", actor=0, expected=201,
                          json={"category": "Process", "explanation": "Synthetic inspection review requested."})

    async with AsyncSessionLocal() as db:
        queued = time.perf_counter()
        db.add(jobs.OutboxEvent(id=key("job"), event_type="SEND_TEAMS_MESSAGE", aggregate_type="fixture",
                                aggregate_id=key("a0/e0"), payload={"title": "Fixture", "body": "Check"}))
        await db.commit()
        worker = OutboxWorker()
        with patch.object(worker.ms_graph_adapter, "send_teams_message", new=AsyncMock(return_value=True)) as send:
            claimed = time.perf_counter()
            await worker.process_outbox_queue(db, worker_id="fixture")
            await db.commit()
            end = time.perf_counter()
            status = await db.scalar(text("select status from outbox_events where id=:id"), {"id": key("job")})
            report["outbox"] = [status, send.await_count, round((claimed-queued)*1000, 2),
                                round((end-claimed)*1000, 2)]
            if status != "PROCESSED" or send.await_count != 1:
                report["errors"].append("outbox mock")
    await engine.dispose()
    return report
