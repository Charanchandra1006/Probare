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
        if harness.TEST.endswith("test_identity.py"):
            harness.require(selection == "suite", "use --identity --base only for the pinned suite")
            (work / matrix).write_bytes(harness.git("show", harness.BASE + ":" + matrix.as_posix()))
        return original(work, base, selection)
    extras = set(harness.git("ls-files", "-o", "--exclude-standard", "--", *harness.PATHS).decode().splitlines())
    harness.require(extras <= {harness.TEST, "backend/app/services/access_policy.py",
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
    parser = argparse.ArgumentParser()
    parser.add_argument("selection", choices=[*harness.SELECT, "fresh", "prior"])
    parser.add_argument("--base", action="store_true")
    parser.add_argument("--identity", action="store_true")
    args = parser.parse_args()
    lab = harness.lab
    venv = ".venv/phase1b-identity" if args.identity else ".venv/phase1b"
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
            if args.identity:
                worker = [__file__, "--worker" if job == "suite" else "--migration", "--identity"]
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
        sys.exit(harness.worker() if sys.argv[1] == "--worker" else migration())
    sys.exit(main())
