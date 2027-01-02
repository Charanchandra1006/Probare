"""Run reviewed current sources inside the guarded disposable Windows lab."""
import contextlib
import traceback
import argparse
import asyncio
import json
import os
import subprocess
import tempfile
import time
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import phase1a as harness

harness.BASE = "1b5e93af5ea7190b745ac9c3c14aef6d88a8d83a"
harness.require(harness.git("rev-parse", "--verify", harness.BASE + "^{commit}").decode().strip() == harness.BASE,
                "verified Phase 1A checkpoint required")
harness.TEST = "backend/tests/api/test_scoped_policy.py"
harness.SELECT["bootstrap"] = "test_create_scope or test_bootstrap or test_roster_grant"
harness.SELECT["regression"] = "test_scoped_policy or test_admin_roles"
original = harness.snapshot


def configure_identity(base):
    harness.BASE = "cd6a2a694ca04b0f789d6b2baaf49219abc30582"
    harness.require(harness.git("rev-parse", "--verify", harness.BASE + "^{commit}").decode().strip() == harness.BASE,
                    "verified Phase 1B.1 checkpoint required")
    harness.TEST = "backend/tests/api/test_identity.py"
    harness.SELECT["identity"] = "test_identity"
    harness.SELECT["regression"] += " or test_identity or test_jwt_security"
    if not base:
        lab = harness.lab
        lab.HEAD, lab.PRIOR = "k1f2a3b4c5d6", "j0e1f2a3b4c5"
        previous = lab.verify

        async def verify(private, name, expected=None, marker=False):
            await previous(private, name, expected, marker)
            if not expected:
                return
            conn = await lab.connect(private, name)
            try:
                if expected == lab.PRIOR:
                    await conn.execute("""
                        insert into tenants(id,name,entra_tenant_id) values ('other','other','directory');
                        insert into users(id,tenant_id,email,name,entra_id_sub) values
                          ('a','p0-prior','a@example.invalid','A',null),
                          ('b','other','b@example.invalid','B','legacy');
                        insert into user_identities(id,user_id,provider,provider_subject) values
                          ('1','a','clerk','same'),('2','b','clerk','same'),('3','a','clerk','distinct');
                    """)
                else:
                    harness.require(await conn.fetchval("select count(*) from identity_bindings") == 0,
                                    "unreviewed binding")
                    if marker:
                        harness.require(await conn.fetchval("""
                            select count(*) from user_identities i join users u on i.user_id=u.id
                            join tenants t on u.tenant_id=t.id where not u.disabled and
                            ((u.id='a' and t.id='p0-prior' and i.provider_subject in ('same','distinct'))
                            or (u.id='b' and t.entra_tenant_id='directory' and u.entra_id_sub='legacy'
                                and i.provider_subject='same'))""") == 3, "legacy mapping changed")
            finally:
                await conn.close()
        lab.verify = verify


def configure_derived(base):
    harness.BASE = "3b8cc1f35dac6164fd66d37c9ba8208b7cbf8239"
    harness.require(harness.git("rev-parse", "--verify", harness.BASE + "^{commit}").decode().strip() == harness.BASE,
                    "verified Phase 1B.2 checkpoint required")
    harness.TEST = "backend/tests/api/test_derived_data.py"
    harness.SELECT["derived"] = "test_derived_data"
    harness.SELECT["regression"] += " or test_identity or test_jwt_security or test_derived_data"
    lab = harness.lab
    lab.HEAD, lab.PRIOR = "k1f2a3b4c5d6", "j0e1f2a3b4c5"
    if base:
        return
    lab.HEAD, lab.PRIOR = "l2a3b4c5d6e7", lab.HEAD
    previous = lab.verify

    async def verify(private, name, expected=None, marker=False):
        await previous(private, name, expected, marker)
        if not expected:
            return
        conn = await lab.connect(private, name)
        try:
            if expected == lab.PRIOR:
                await conn.execute("""
                    insert into projects(id,tenant_id,name) values ('p','p0-prior','Synthetic');
                    insert into calibration_sessions(id,tenant_id,project_id,title,scheduled_date,process_id,status)
                        values ('c','p0-prior','p','Held',now(),'general','Completed');
                    insert into report_templates(id,tenant_id,project_id,name,report_type,columns,cron_schedule)
                        values ('t','p0-prior','p','Test','Register',array['title'],'0 0 * * *');
                    insert into report_runs(id,tenant_id,template_id,status,storage_key)
                        values ('r','p0-prior','t','completed','legacy');
                """)
            elif marker:
                harness.require(await conn.fetchval("""
                    select count(*) from calibration_sessions c, report_runs r, report_templates t
                    where c.id='c' and c.status='Completed' and c.facilitator_id is null
                      and c.revealed_at is null and t.id='t' and t.cron_schedule='0 0 * * *'
                      and t.schedule_scope is null and r.id='r' and r.storage_key='legacy'
                      and r.scope is null""") == 1, "legacy provenance changed")
        finally:
            await conn.close()
    lab.verify = verify


def configure_graph(base):
    harness.BASE = "f6000417273b93832e6eb55a80eb99efb5de195d"
    harness.require(harness.git("rev-parse", "--verify", harness.BASE + "^{commit}").decode().strip() == harness.BASE,
                    "verified Phase 1B.3 checkpoint required")
    harness.TEST = "backend/tests/api/test_graph_inbox.py"
    harness.SELECT["graph"] = "test_graph_inbox or test_ms_webhooks or test_inbox_worker_processes_ms_graph_event"
    harness.SELECT["regression"] += " or test_identity or test_jwt_security or test_derived_data or " + harness.SELECT["graph"]
    lab = harness.lab
    lab.HEAD, lab.PRIOR = "l2a3b4c5d6e7", "k1f2a3b4c5d6"
    if base:
        return
    lab.HEAD, lab.PRIOR = "m3a4b5c6d7e8", lab.HEAD
    previous = lab.verify

    async def verify(private, name, expected=None, marker=False):
        await previous(private, name, expected, marker)
        if not expected:
            return
        conn = await lab.connect(private, name)
        try:
            if expected == lab.PRIOR:
                await conn.execute("""
                    insert into microsoft_subscriptions(id,tenant_id,subscription_id,resource,expiration_date)
                        values ('s','p0-prior','old','held',now());
                    insert into microsoft_resource_mappings(id,tenant_id,internal_entity_type,internal_entity_id,
                        microsoft_resource_id,microsoft_resource_type) values ('m','p0-prior','old','x','external','held');
                    insert into integration_events(id,source,payload,status,retry_count)
                        values ('e','MICROSOFT_GRAPH','{}','PENDING',0);
                """)
            elif marker:
                harness.require(await conn.fetchval("""
                    select count(*) from microsoft_subscriptions s, microsoft_resource_mappings m, integration_events e
                    where s.id='s' and s.resource='held' and s.project_id is null and s.audit_actor_id is null
                    and s.lifecycle_status is null and m.id='m' and m.subscription_ref is null
                    and m.microsoft_resource_id='external' and e.id='e' and e.status='PENDING'
                    and e.payload='{}'::jsonb""") == 1, "legacy Graph records changed")
        finally:
            await conn.close()
    lab.verify = verify


def configure_client():
    configure_graph(False)
    harness.BASE = "f4494ffe791bd15b428d9f191ac00e2cbd633b2d"
    harness.require(harness.git("rev-parse", "--verify", harness.BASE + "^{commit}").decode().strip() == harness.BASE,
                    "verified Phase 1B.4 checkpoint required")
    harness.TEST = "backend/tests/api/test_client_scope.py"
    harness.SELECT["regression"] += " or test_client_scope"
    harness.SELECT["client"] = "test_client_scope"


def configure_atomic():
    harness.BASE = "9c30178e329aed7052621d1e96dd3518c6b79d96"
    harness.TEST = "backend/tests/services/test_atomic.py"
    lab = harness.lab
    if "--base" not in sys.argv:
        lab.HEAD, lab.PRIOR = "n4b5c6d7e8f9", lab.HEAD
        previous = lab.verify

        async def verify(private, name, expected=None, marker=False):
            await previous(private, name, expected, marker)
            if not expected:
                return
            conn = await lab.connect(private, name)
            try:
                if expected == lab.PRIOR:
                    await conn.execute("""
                        INSERT INTO projects(id,tenant_id,name,project_code) VALUES
                        ('one','p0-prior','Synthetic',' prj-12221 '), ('two','p0-prior','Null',null),
                        ('three','p0-prior','Old','legacy');
                        INSERT INTO calibration_sessions(id,tenant_id,project_id,title,scheduled_date,
                            process_id,status,session_code) VALUES
                        ('one','p0-prior','one','Held',now(),'general','Completed',' cal-45678 '),
                        ('two','p0-prior','one','Held',now(),'general','Completed',null);
                        INSERT INTO users(id,name,email,tenant_id) VALUES ('u','Test','u@example.invalid','p0-prior');
                        INSERT INTO teams(id,name,tenant_id) VALUES ('team','Synthetic','p0-prior');
                        INSERT INTO quality_events(id,tenant_id,project_id,event_number,title,description,
                            employee_id,team_id,process_id,sub_process_id,error_type_id,sop_id,severity,status,
                            owner_id,created_by_id,customer_impact,version,sla_status)
                        VALUES ('event','p0-prior','one',' qe-32100 ','Title','Body','u','team','p','s','t','sop',
                            'Medium','Draft','u','u','None',1,'ON_TRACK')
                    """)
                elif marker:
                    harness.require(await conn.fetchval("""
                        SELECT count(*) FROM projects p JOIN calibration_sessions c ON c.id=p.id
                        WHERE (p.project_code=' prj-12221 ' AND c.session_code=' cal-45678 ')
                           OR (p.project_code IS NULL AND c.session_code IS NULL)
                    """) == 2, "legacy labels changed")
                    harness.require(await conn.fetchval("SELECT event_number FROM quality_events WHERE id='event'")
                                    == " qe-32100 ", "legacy event changed")
                    for prefix, number in (("QE", 32101), ("CAL", 45679), ("PRJ", 12222)):
                        harness.require(await conn.fetchval("SELECT allocate_readable_code($1)", prefix)
                                        == number, "incorrect seed")
            finally:
                await conn.close()

        lab.verify = verify
    durable = "--durable" in sys.argv
    if durable:
        harness.BASE = "6f334feb6a0bfbc6c4ecafa083e38ea9e67e5869"
        harness.require(harness.git("rev-parse", "--verify", harness.BASE + "^{commit}").decode().strip()
                        == harness.BASE, "missing Phase 4 base")
        harness.TEST = "backend/tests/services/test_durable.py"
        harness.SELECT["durable"] = "test_durable.py"
        lab.HEAD, lab.PRIOR = "n4b5c6d7e8f9", "m3a4b5c6d7e8"
        if "--base" not in sys.argv:
            lab.HEAD, lab.PRIOR = "o5c6d7e8f9a0", lab.HEAD

            async def verify_jobs(private, name, expected=None, marker=False):
                await previous(private, name, expected, marker)
                if expected != lab.PRIOR and not marker:
                    return
                conn = await lab.connect(private, name)
                try:
                    if expected == lab.PRIOR:
                        await conn.execute("""
                            INSERT INTO users(id,name,email,tenant_id)
                            VALUES ('legacy-user','Synthetic','held@example.invalid','p0-prior');
                            INSERT INTO bulk_operation_jobs(id,tenant_id,operation_type,submitted_by,
                                filter_criteria,operation_payload,total_count,processed_count,success_count,failure_count,status)
                            VALUES ('held','p0-prior','export','legacy-user','{}','{}',2,1,1,0,'running');
                        """)
                    else:
                        harness.require(await conn.fetchval("""
                            SELECT count(*) FROM bulk_operation_jobs WHERE id='held' AND attempts IS NULL
                            AND claim_token IS NULL AND claim_after IS NULL AND processed_count=1 AND status='running'
                        """) == 1, "legacy job changed")
                finally:
                    await conn.close()

            lab.verify = verify_jobs
    harness.SELECT["atomic"] = "test_atomic.py"

    class Comparison(harness.Results):
        def pytest_runtest_logreport(self, report):
            super().pytest_runtest_logreport(report)
            if durable and report.when == "call":
                for label, value in report.user_properties:
                    if label in ("pool_wait_ms", "max_connections", "probe_ms", "job_ms", "direct_ms", "durable_ms", "exhausted_seconds", "slow_seconds", "recovered_seconds") and type(value) in (float, int):
                        self.counts[label] = value

        def pytest_sessionfinish(self, session, exitstatus):
            import hashlib
            super().pytest_sessionfinish(session, exitstatus)
            prior = [item.nodeid for item in session.items
                     if not durable or not item.nodeid.startswith("tests/services/test_durable.py::")]
            if durable:
                self.counts["prior_ids"] = hashlib.sha256(json.dumps(sorted(prior)).encode()).hexdigest()
                expected = sorted((node, phase, "passed") for node in prior for phase in ("setup", "call", "teardown"))
                if not session.config.option.keyword and (
                    len(prior) != 333 or sorted(self.original) != expected
                    or self.counts["prior_ids"] != "357115cfb05bde142aaa78ac335fb6abe2d5460a95b282601cfb0a8cfe040d4c"
                ):
                    session.exitstatus = 1
                self.counts["prior_outcomes"] = self.counts["original_cases_sha256"]
                self.original = [r for r in self.original if not r[0].startswith("tests/services/test_atomic.py::")]
                super().pytest_sessionfinish(session, exitstatus)
            ids = [node for node in prior if not node.startswith("tests/services/test_atomic.py::")]
            digest = hashlib.sha256(json.dumps(sorted(ids)).encode()).hexdigest()
            self.counts["base_ids"] = digest
            if not session.config.option.keyword and (
                len(ids) != 315
                or digest != "2cb4777c510d1217d8f67a4f8cf6223f7888ee140aef01d3a597f1f381e9c168"
                or self.counts["original_cases_sha256"] != "11f0adb436958e63c1540fb6236077f71391fcaf132cf86ccfb906ec7fe8b6d1"
                or self.failures
            ):
                session.exitstatus = 1

    harness.Results = Comparison


def configure_platform():
    if "--atomic" in sys.argv:
        configure_client()
        configure_atomic()
        return
    configure_client()
    harness.BASE = "0ce92515d55b29ecb2c0286cbec5a2b65d50a81f"
    harness.TEST = "backend/tests/unit/test_platform.py"
    harness.SELECT["platform"] = "test_platform"
    if "--quality" in sys.argv:
        harness.BASE = "ad8c31c61ebe48e82f742e560dacf479e0111cfc"
        harness.TEST = ""  # Include every module in the original case digest.
        harness.SELECT["quality"] = (
            "test_sla_service or test_sync_engine or test_health or "
            "test_evidence_audit_history_preserved or test_evidence_magic_byte_mismatch "
            "or test_idor_unrelated_employee_access"
        )


async def runtime_role(private, name, dsn):
    import secrets
    from sqlalchemy.engine import make_url
    password = secrets.token_hex(24)
    owner = await harness.lab.connect(private, name, owner=True)
    try:
        await owner.execute("CREATE ROLE probe_runtime LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD '"
                            + password + "'")
        await owner.execute("GRANT SELECT ON alembic_version TO probe_runtime")
        if "--atomic" in sys.argv:
            await owner.execute("""
                INSERT INTO tenants(id,name) VALUES ('probe','synthetic');
                INSERT INTO users(id,name,email,tenant_id)
                VALUES ('probe','synthetic','probe@example.invalid','probe');
                GRANT SELECT, INSERT ON audit_events TO probe_runtime;
            """)
            import asyncpg
            runtime = await asyncpg.connect(make_url(dsn).set(
                drivername="postgresql", username="probe_runtime", password=password
            ).render_as_string(hide_password=False), ssl=False)
            try:
                statement = """INSERT INTO audit_events(id,tenant_id,entity_type,entity_id,actor_id,action)
                    VALUES ($1,'probe','Tenant','probe','probe','CREATE')"""
                await runtime.execute(statement, "kept")
                tx = runtime.transaction()
                await tx.start()
                await runtime.execute(statement, "discarded")
                await tx.rollback()
                for sql in ("UPDATE audit_events SET action='changed' WHERE id='kept'",
                            "DELETE FROM audit_events WHERE id='kept'", "TRUNCATE audit_events"):
                    try:
                        await runtime.execute(sql)
                    except asyncpg.InsufficientPrivilegeError:
                        continue
                    raise RuntimeError("runtime modified audit history")
                harness.require(await runtime.fetchval("""
                    SELECT count(*) FROM audit_events WHERE tenant_id='probe'
                    AND transaction_id IS NOT NULL AND action='CREATE'""") == 1, "audit rollback")
            finally:
                await runtime.close()
    finally:
        await owner.close()
    return make_url(dsn).set(username="probe_runtime", password=password).render_as_string(hide_password=False)


async def production_probe():
    """Fresh app import with the same production configuration as the migration harness."""
    from unittest.mock import AsyncMock, patch
    import httpx
    from sqlalchemy import text
    from sqlalchemy.engine import make_url
    from urllib.parse import urlsplit

    db = make_url(os.environ["DATABASE_URL"])
    cache = urlsplit(os.environ["REDIS_URL"])
    require = harness.require
    require(db.host == cache.hostname == harness.lab.HOST and db.username == "probe_runtime"
            and db.database.startswith("p0_") and os.environ["APPLICATION_ENV"] == "production"
            and "MIGRATION_DATABASE_URL" not in os.environ, "unexpected runtime")
    harness.lab.network_guard({db.port, cache.port})
    sys.path.insert(0, str(Path.cwd()))
    from app.main import app, lifespan
    from app.core.database import engine
    from app.core.config import settings
    require(engine.url == db and settings.is_production, "runtime mismatch")
    async with engine.connect() as connection:
        require(await connection.scalar(text(
            "SELECT current_user = 'probe_runtime' AND NOT has_schema_privilege('public','CREATE') "
            "AND NOT has_table_privilege('alembic_version','UPDATE')")), "privileged runtime")
    origin = "https://client.invalid"
    headers = {"Origin": origin, "Access-Control-Request-Method": "POST",
               "Access-Control-Request-Headers": "Authorization, Idempotency-Key"}
    with patch("app.main.setup_scheduler"), patch("app.main.shutdown_scheduler"):
        async with lifespan(app), httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                                    base_url="http://test") as client:
            good = await client.options("/api/v1/auth/me", headers=headers)
            require(good.status_code == 200 and good.headers.get("access-control-allow-origin") == origin, "cors")
            for denied in ("http://localhost:5173", "http://127.0.0.1:54321", "https://other.invalid"):
                bad = await client.options("/api/v1/auth/me", headers=dict(headers, Origin=denied))
                require(bad.status_code == 400 and "access-control-allow-origin" not in bad.headers, "cors denied")
            storage = httpx.Response(200, request=httpx.Request("GET", "https://bucket.invalid"),
                                     json={"public": False})
            with patch.object(httpx.AsyncClient, "get", AsyncMock(return_value=storage)):
                ready = await client.request("GET", "/health/ready", headers={"Origin": origin})
                require(ready.status_code == 200 and ready.json()["checks"] ==
                        dict(database="ok", redis="ok", storage="ok"), "readiness")
    await engine.dispose()


def release_job(dsn, private, name):
    """Use only the DSN verified by baseline.child in its disposable lab."""
    env = dict(os.environ)
    harness.require(env.pop("DATABASE_URL") == dsn == env.pop("TEST_DATABASE_URL"), "unexpected release target")
    env.update(APPLICATION_ENV="production", MIGRATION_DATABASE_URL=dsn, AI_PROVIDER="gemini",
               AI_API_KEY="fixture", AUTH_PROVIDER="clerk", MS_GRAPH_PROVIDER="graph",
               MICROSOFT_CLIENT_ID="11111111-1111-4111-8111-111111111111",
               MICROSOFT_TENANT_ID="22222222-2222-4222-8222-222222222222",
               MICROSOFT_CLIENT_SECRET="fixture", STORAGE_PROVIDER="supabase",
               SUPABASE_URL="https://bucket.invalid", SUPABASE_SERVICE_ROLE_KEY="fixture",
               CLERK_ISSUER_URL="https://issuer.invalid", FRONTEND_APP_URL="https://client.invalid",
               CORS_ORIGINS='["https://client.invalid"]', CLERK_AUTHORIZED_PARTIES='["https://client.invalid"]')
    subprocess.run([sys.executable, "-m", "app.release"], env=env, capture_output=True, check=True, timeout=90)
    del env["MIGRATION_DATABASE_URL"]
    env["DATABASE_URL"] = asyncio.run(runtime_role(private, name, dsn))
    subprocess.run([sys.executable, "-I", __file__, "--production-probe"], env=env,
                   capture_output=True, check=True, timeout=60)


def migration():
    try:
        with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            args = json.load(sys.stdin)
            def release(dsn):
                release_job(dsn, args[0], args[2])
            platform = "--platform" in sys.argv
            output = harness.lab.child(*args, release_job=release if platform else None)
            if platform:
                output["restricted_production_boot"] = True
                if "--atomic" in sys.argv:
                    output["runtime_append_only"] = True
        print(json.dumps(output))
        return 0
    except Exception as exc:
        print(type(exc).__name__, [(Path(f.filename).name, f.lineno)
                                   for f in traceback.extract_tb(exc.__traceback__)[-8:]])
        return 2


def snapshot(work, base, selection):
    matrix = Path("engineering/production/M02_ROUTES.md")
    (work / matrix).parent.mkdir(parents=True, exist_ok=True)
    (work / matrix).write_bytes((harness.ROOT / matrix).read_bytes())
    if base:
        if not harness.TEST or harness.TEST.endswith(("test_identity.py", "test_derived_data.py", "test_graph_inbox.py", "test_client_scope.py", "test_platform.py")):
            harness.require(selection == "suite", "use --base only for the pinned suite")
            (work / matrix).write_bytes(harness.git("show", harness.BASE + ":" + matrix.as_posix()))
        return original(work, base, selection)
    extras = set(harness.git("ls-files", "-o", "--exclude-standard", "--", *harness.PATHS).decode().splitlines())
    harness.require(extras <= {harness.TEST, *({"backend/alembic/versions/o5c6d7e8f9a0_jobs.py", "backend/app/workers/jobs.py"} if "--durable" in sys.argv else set()), *({"backend/alembic/versions/n4b5c6d7e8f9_atomic.py", "backend/app/services/idempotency.py"} if "--atomic" in sys.argv else set()), *({"backend/app/release.py"} if harness.TEST.endswith("test_platform.py") else set()), "backend/app/services/graph_inbox.py", "backend/alembic/versions/m3a4b5c6d7e8_graph.py", "backend/app/services/access_policy.py",
                               "backend/alembic/versions/l2a3b4c5d6e7_derived.py",
                               "backend/app/services/identity.py", "backend/app/services/tokens.py",
                               "backend/alembic/versions/k1f2a3b4c5d6_identity.py"}, "review extra sources")
    paths = harness.git("ls-files", "-c", "-o", "--exclude-standard", "--", *harness.PATHS)
    count = 0
    for rel in paths.decode().splitlines():
        source = harness.ROOT / rel
        harness.require(source.resolve() == source and source.is_file()
                        and source.suffix in {".py", ".ini", ".mako", ".md", ".txt", ".json"}
                        and not source.name.startswith(".env"), "review snapshot file " + rel)
        data = source.read_bytes()
        if source.suffix == ".py":
            compile(data, rel, "exec")
            count += 1
        dest = work / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    if "--durable" in sys.argv:
        import hashlib
        manifest = {rel: hashlib.sha256((work / rel).read_bytes()).hexdigest()
                    for rel in paths.decode().splitlines()}
        target = harness.ROOT / ".venv" / ("p4-" + selection + "-manifest.json")
        target.write_text(json.dumps(manifest, sort_keys=True), encoding="utf8")
    print("Compiled", count, "Python files", flush=True)


def main():
    if "--identity" in sys.argv:
        configure_identity("--base" in sys.argv)
    if "--client" in sys.argv:
        configure_client()
    if "--graph" in sys.argv:
        configure_graph("--base" in sys.argv)
    if "--derived" in sys.argv:
        configure_derived("--base" in sys.argv)
    if "--platform" in sys.argv:
        configure_platform()
    parser = argparse.ArgumentParser()
    parser.add_argument("selection", choices=[*harness.SELECT, "fresh", "prior"])
    parser.add_argument("--base", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--identity", action="store_true")
    mode.add_argument("--derived", action="store_true")
    mode.add_argument("--graph", action="store_true")
    mode.add_argument("--platform", action="store_true")
    mode.add_argument("--client", action="store_true")
    parser.add_argument("--quality", action="store_true")
    parser.add_argument("--atomic", action="store_true")
    parser.add_argument("--durable", action="store_true")
    args = parser.parse_args()
    if args.durable and not (args.atomic and args.platform):
        parser.error("--durable requires --platform --atomic")
    if args.quality and not args.platform:
        parser.error("--quality requires --platform")
    lab = harness.lab
    venv = ".venv/phase1b-identity" if args.identity else ".venv/phase1b"
    if args.graph or args.client or args.platform:
        venv = ".venv/phase1b-graph"
    if args.platform and Path(sys.prefix) == lab.ROOT / ".venv/phase2a-clean":
        venv = ".venv/phase2a-clean"
    if args.atomic and Path(sys.prefix) == lab.ROOT / ".venv/phase3-clean":
        venv = ".venv/phase3-clean"
    if args.durable and Path(sys.prefix) == lab.ROOT / ".venv/phase4-clean":
        venv = ".venv/phase4-clean"
    if args.derived:
        venv = ".venv/phase1b-derived"
    harness.require(os.name == "nt" and Path(sys.prefix) == lab.ROOT / venv
                    and lab.LAB.resolve() == lab.LAB, "use Windows Phase 1B venv")
    with tempfile.TemporaryDirectory(prefix="run-", dir=lab.LAB) as folder:
        work = Path(folder)
        snapshot(work, args.base, args.selection)
        with lab.services(work) as private:
            job = args.selection if args.selection in ("fresh", "prior") else "suite"
            db = "p0_" + job + "_" + work.name[4:].replace("-", "_")
            asyncio.run(lab.provision(private, [db]))
            if job == "suite":
                script, payload = __file__, [private, db, args.selection]
            else:
                script, payload = lab.__file__, [private, job, db, 0, 0]
            start = time.perf_counter()
            worker = [script, "--worker"]
            if args.identity or args.derived or args.graph or args.client or args.platform:
                worker = [__file__, "--worker" if job == "suite" else "--migration",
                          "--platform" if args.platform else "--client" if args.client else "--graph" if args.graph else "--derived" if args.derived else "--identity"]
                if args.base:
                    worker.append("--base")
            if args.atomic:
                worker.append("--atomic")
            if args.durable:
                worker.append("--durable")
            if args.quality:
                worker.append("--quality")
            result = subprocess.run([sys.executable, "-I", *worker],
                                    cwd=work / "backend", env=lab.isolated_environment(work),
                                    input=json.dumps(payload), text=True, capture_output=True, timeout=900)
            print(f"worker {time.perf_counter() - start:.3f}s", result.stdout.strip(), flush=True)
            return result.returncode


if __name__ == "__main__":
    if sys.argv[1:] == ["--production-probe"]:
        asyncio.run(production_probe())
        sys.exit(0)
    if sys.argv[1:2] in (["--worker"], ["--migration"]):
        if "--identity" in sys.argv:
            configure_identity("--base" in sys.argv)
        if "--client" in sys.argv:
            configure_client()
        if "--graph" in sys.argv:
            configure_graph("--base" in sys.argv)
        if "--derived" in sys.argv:
            configure_derived("--base" in sys.argv)
        if "--platform" in sys.argv:
            configure_platform()
        sys.exit(harness.worker() if sys.argv[1] == "--worker" else migration())
    sys.exit(main())
