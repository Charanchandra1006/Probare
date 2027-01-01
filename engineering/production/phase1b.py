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


def migration():
    try:
        with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            output = harness.lab.child(*json.load(sys.stdin))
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
        if harness.TEST.endswith(("test_identity.py", "test_derived_data.py", "test_graph_inbox.py", "test_client_scope.py")):
            harness.require(selection == "suite", "use --base only for the pinned suite")
            (work / matrix).write_bytes(harness.git("show", harness.BASE + ":" + matrix.as_posix()))
        return original(work, base, selection)
    extras = set(harness.git("ls-files", "-o", "--exclude-standard", "--", *harness.PATHS).decode().splitlines())
    harness.require(extras <= {harness.TEST, "backend/app/services/graph_inbox.py", "backend/alembic/versions/m3a4b5c6d7e8_graph.py", "backend/app/services/access_policy.py",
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
    parser = argparse.ArgumentParser()
    parser.add_argument("selection", choices=[*harness.SELECT, "fresh", "prior"])
    parser.add_argument("--base", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--identity", action="store_true")
    mode.add_argument("--derived", action="store_true")
    mode.add_argument("--graph", action="store_true")
    mode.add_argument("--client", action="store_true")
    args = parser.parse_args()
    lab = harness.lab
    venv = ".venv/phase1b-identity" if args.identity else ".venv/phase1b"
    if args.graph or args.client:
        venv = ".venv/phase1b-graph"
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
            if args.identity or args.derived or args.graph or args.client:
                worker = [__file__, "--worker" if job == "suite" else "--migration",
                          "--client" if args.client else "--graph" if args.graph else "--derived" if args.derived else "--identity"]
                if args.base:
                    worker.append("--base")
            result = subprocess.run([sys.executable, "-I", *worker],
                                    cwd=work / "backend", env=lab.isolated_environment(work),
                                    input=json.dumps(payload), text=True, capture_output=True, timeout=900)
            print(f"worker {time.perf_counter() - start:.3f}s", result.stdout.strip(), flush=True)
            return result.returncode


if __name__ == "__main__":
    if sys.argv[1:2] in (["--worker"], ["--migration"]):
        if "--identity" in sys.argv:
            configure_identity("--base" in sys.argv)
        if "--client" in sys.argv:
            configure_client()
        if "--graph" in sys.argv:
            configure_graph("--base" in sys.argv)
        if "--derived" in sys.argv:
            configure_derived("--base" in sys.argv)
        sys.exit(harness.worker() if sys.argv[1] == "--worker" else migration())
    sys.exit(main())
