"""Windows-only Prompt 0 reproduction. Creates its own services. Accepts no DSNs."""
import argparse
import asyncio
import ast
import contextlib
import io
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import asyncpg
import psutil
import pytest
import redis

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
LAB = ROOT / ".venv" / "phase0"
PG = LAB / "pg16/node_modules/@embedded-postgres/windows-x64/native/bin"
REDIS = LAB / "redis7/Redis-7.4.11-Windows-x64-cygwin/redis-server.exe"
SHA = "22fc4932fe7c724f2dafa2fd0424bc4060f25c0e"
HOST = "127.0.0.1"
HEAD, PRIOR = "j0e1f2a3b4c5", "i9d0e1f2a3b4"


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def isolated_environment(work):
    keep = ("PATH", "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC", "PATHEXT",
            "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS", "OS", "PROGRAMFILES")
    env = {key: os.environ[key] for key in keep if key in os.environ}
    env.update(dict.fromkeys(("TEMP", "TMP", "USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA"), str(work)))
    return env


def free_port():
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        return sock.getsockname()[1]


def owns(pid, exe, port):
    process = psutil.Process(pid)
    return (Path(process.exe()).samefile(exe) and
            [(c.laddr.ip, c.laddr.port) for c in process.net_connections("tcp")
             if c.status == "LISTEN"] == [(HOST, port)])


class LocalStorage(BaseHTTPRequestHandler):
    """Inert health response for the storage client, with request logging disabled."""
    def log_message(self, *args):
        pass

    def do_HEAD(self):
        self.send_response(200 if self.path.rstrip("/") == "/qems-evidence" else 404)
        self.end_headers()

    def do_GET(self):
        self.send_response(200 if self.path == "/minio/health/live" else 404)
        self.end_headers()


def install_storage_stub():
    """Stub only external object writes. Keep signing, validation, DB and test mocks intact."""
    from app.integrations.storage.minio_adapter import MinIOStorageAdapter
    objects = {}

    async def upload(self, file_obj, object_name, content_type, metadata=None):
        objects[object_name] = file_obj.read()
        return object_name

    async def delete(self, object_name):
        objects.pop(object_name, None)
        return True

    MinIOStorageAdapter.upload_file = upload
    MinIOStorageAdapter.delete_file = delete


@contextlib.contextmanager
def services(work):
    env = isolated_environment(work)
    data = work / "pg"
    pgport, rport = free_port(), free_port()
    require(pgport != rport and not data.exists(), "fresh cluster required")
    password = secrets.token_hex(24)
    options = dict(cwd=work, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   creationflags=subprocess.CREATE_NO_WINDOW)

    def pg(exe, *args):
        result = subprocess.run([PG / (exe + ".exe"), "-D", data, *args],
                                timeout=90, **options)
        require(result.returncode == 0, exe + " failed")

    # Windows initdb expects a path even for --pwfile=-.
    with tempfile.NamedTemporaryFile(dir=work, mode="w", delete_on_close=False) as pw:
        pw.write(password + "\n")
        pw.close()
        pg("initdb", "-U", "lab_owner", "-A", "scram-sha-256", "--pwfile=" + pw.name,
           "-E", "UTF8", "--locale=C")
    pg("pg_ctl", "start", "-w", "-l", work / "pg.log", "-o",
       f"-h {HOST} -p {pgport} -c log_min_error_statement=panic -c log_min_messages=panic")
    try:
        pid = int((data / "postmaster.pid").read_text().splitlines()[0])
        require(owns(pid, PG / "postgres.exe", pgport), "PostgreSQL listener mismatch")
        redis_pw = secrets.token_hex(24)
        proc = subprocess.Popen([REDIS, "-"], stdin=subprocess.PIPE, **options)
        try:
            with proc.stdin as stream:
                stream.write((f'bind {HOST}\nport {rport}\nrequirepass {redis_pw}\n'
                              'save ""\nappendonly no\nprotected-mode yes\n').encode())
            for _ in range(100):
                require(proc.poll() is None, "Redis startup failed")
                if owns(proc.pid, REDIS, rport):
                    break
                time.sleep(.1)
            else:
                raise RuntimeError("Redis listener mismatch")
            with redis.Redis(host=HOST, port=rport, password=redis_pw, socket_timeout=3) as client:
                require(client.ping() and client.dbsize() == 0, "Redis is not fresh")
                print("Redis", client.info("server")["redis_version"], "private listener verified")
            with ThreadingHTTPServer((HOST, 0), LocalStorage) as storage:
                threading.Thread(target=storage.serve_forever, daemon=True).start()
                try:
                    yield dict(work=str(work), port=pgport, pid=pid, rport=rport,
                               rpid=proc.pid, rpw=redis_pw, storage=storage.server_port,
                               password=password)
                finally:
                    storage.shutdown()
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=10)
    finally:
        pg("pg_ctl", "stop", "-w", "-m", "fast")


def network_guard(ports):
    def check(host, port):
        if isinstance(host, bytes):
            host = host.decode("ascii")
        if isinstance(port, str) and port.isdigit():
            port = int(port)
        if host != HOST or port not in ports:
            raise PermissionError("outside disposable services")

    def audit(event, args):
        if event == "socket.connect":
            # Windows asyncio creates a TCP self-pipe. Only accept the exact socket
            # just bound by the standard library in this process.
            caller = sys._getframe(1)
            if (caller.f_code is socket.socketpair.__code__
                    and caller.f_locals["lsock"].getsockname()[:2] == args[1][:2]):
                return
            check(*args[1][:2])
        elif event == "socket.getaddrinfo":
            check(*args[:2])

    original = asyncio.BaseEventLoop.create_connection

    async def guarded(loop, factory, host=None, port=None, **kwargs):
        if kwargs.get("sock") is not None:
            check(*kwargs["sock"].getpeername()[:2])
        else:
            check(host, port)
        return await original(loop, factory, host, port, **kwargs)

    asyncio.BaseEventLoop.create_connection = guarded
    sys.addaudithook(audit)


async def connect(lab, db, owner=False):
    require(owns(lab["pid"], PG / "postgres.exe", lab["port"]), "unowned database listener")
    connection = await asyncpg.connect(host=HOST, port=lab["port"], user="lab_owner" if owner else "p0",
                                       password=lab["password"], database=db, ssl=False, timeout=5)
    require(await connection.fetchval("select current_database()") == db, "wrong database")
    if owner:
        actual = Path(await connection.fetchval("show data_directory"))
        require(actual.samefile(Path(lab["work"]) / "pg"), "wrong cluster")
    return connection


async def provision(lab, databases):
    db = await connect(lab, "postgres", owner=True)
    try:
        print("PostgreSQL", await db.fetchval("show server_version"), "data directory and PID verified")
        await db.execute("create role p0 login nosuperuser nocreatedb nocreaterole password '"
                         + lab["password"] + "'")
        for name in databases:
            await db.execute(f'create database "{name}" owner p0')
    finally:
        await db.close()


async def verify(lab, name, expected=None, marker=False):
    db = await connect(lab, name)
    try:
        require(not await db.fetchval("select current_setting('is_superuser')='on'"), "privileged user")
        if not expected:
            require(await db.fetchval("select count(*) from pg_tables where schemaname='public'") == 0,
                    "nonempty destination")
            return
        require(await db.fetchval("select version_num from alembic_version") == expected, "revision mismatch")
        if expected == PRIOR:
            await db.execute("insert into tenants (id,name) values ('p0-prior','synthetic')")
        if marker:
            require(await db.fetchval("select name from tenants where id='p0-prior'") == "synthetic",
                    "synthetic marker lost")
        if expected == HEAD:
            require(await db.fetchval("select to_regclass('public.rag_chunks') is not null"), "missing table")
    finally:
        await db.close()


class Results:
    def __init__(self):
        self.counts = {}
        self.failures = []
        self.diagnostics = {}

    @pytest.hookimpl(tryfirst=True)
    def pytest_runtest_makereport(self, item, call):
        if call.excinfo:
            import httpx
            for frame in reversed(call.excinfo.traceback):
                if Path(str(frame.path)).name.startswith("test_"):
                    responses = [r for r in frame.frame.f_locals.values() if type(r) is httpx.Response]
                    self.diagnostics[item.nodeid] = [type(call.excinfo.value).__name__, frame.lineno + 1,
                                                     [r.status_code for r in responses]]
                    break

    def pytest_runtest_logreport(self, report):
        group = report.nodeid.split("/")[1]
        group = group if group in ("api", "unit", "services") else "integration"
        if report.when == "call" or report.failed or report.skipped:
            key = "error" if report.failed and report.when != "call" else report.outcome
            totals = self.counts.setdefault(group, {})
            totals[key] = totals.get(key, 0) + 1
            if report.failed or report.skipped:
                self.failures.append((report.nodeid.split("[")[0], report.when, key, self.diagnostics.get(report.nodeid)))

    def pytest_collectreport(self, report):
        if report.failed:
            self.failures.append((report.nodeid, "collection", "error"))


def child(lab, job, name, size, chunks, *, release_job=None):
    work = Path(lab["work"]).resolve()
    require(work.parent == LAB.resolve() and work.name.startswith("run-") and
            Path.cwd().samefile(work / "backend") and not Path(".env").exists(), "unsafe directory")
    require(name == "p0_" + job + "_" + work.name[4:].replace("-", "_"), "wrong destination")
    require(owns(lab["rpid"], REDIS, lab["rport"]), "unowned Redis")
    network_guard({lab["port"], lab["rport"], lab["storage"]})
    asyncio.run(verify(lab, name))
    dsn = f"postgresql+asyncpg://p0:{lab['password']}@{HOST}:{lab['port']}/{name}"
    os.environ.update(DATABASE_URL=dsn, TEST_DATABASE_URL=dsn, APPLICATION_ENV="testing",
                      REDIS_URL=f"redis://:{lab['rpw']}@{HOST}:{lab['rport']}/0",
                      AUTH_PROVIDER="development", AI_PROVIDER="mock", MS_GRAPH_PROVIDER="mock",
                      STORAGE_PROVIDER="minio", STORAGE_ENDPOINT=f"http://{HOST}:{lab['storage']}",
                      STORAGE_ACCESS_KEY="synthetic", STORAGE_SECRET_KEY="synthetic",
                      AWS_EC2_METADATA_DISABLED="true", INSTANCE_ID="phase0")
    sys.path[:0] = [str(Path.cwd()), str(HERE)]
    from app.core.database import get_engine_config, engine
    from sqlalchemy.engine import make_url
    require(get_engine_config() == (make_url(dsn), {}) and engine.url == make_url(dsn)
            and os.environ["TEST_DATABASE_URL"] == dsn, "engine mismatch")
    from alembic.config import Config
    from alembic import command
    from alembic.script import ScriptDirectory
    config = Config("alembic.ini")
    scripts = ScriptDirectory.from_config(config)
    require(scripts.get_heads() == [HEAD] and scripts.get_revision(HEAD).down_revision == PRIOR,
            "migration graph changed")
    if job == "suite":
        install_storage_stub()
        result = Results()
        code = pytest.main(["tests", "-q", "--tb=no", "-p", "no:cacheprovider"], plugins=[result])
        return {"pytest": int(code), "counts": result.counts, "failures": result.failures}
    if job == "prior":
        command.upgrade(config, PRIOR)
        asyncio.run(verify(lab, name, PRIOR))
    if release_job is None:
        command.upgrade(config, "head")
    else:
        release_job(dsn)
    asyncio.run(verify(lab, name, HEAD, job == "prior"))
    if job == "sample":
        from fixtures import measure
        return asyncio.run(measure(engine, size, chunks))
    return {"head": HEAD, "marker": job == "prior"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--events", type=int, choices=(101, 1000, 100000), default=101)
    parser.add_argument("--chunks", type=int, choices=(1000, 10000, 50000), default=1000)
    parser.add_argument("--jobs", nargs="+", choices=("fresh", "prior", "suite", "sample"),
                        default=["fresh", "prior", "suite", "sample"])
    args = parser.parse_args()
    require(sys.prefix == str(ROOT / ".venv") and os.name == "nt", "use isolated Windows venv")
    require(LAB.resolve() == LAB and len(args.jobs) == len(set(args.jobs)), "unexpected lab path or job")
    failed = False
    with tempfile.TemporaryDirectory(prefix="run-", dir=LAB) as folder:
        work = Path(folder)
        paths = ["app", "tests", "alembic", "alembic.ini", "pytest.ini", "scripts"]
        archive = subprocess.check_output(["git", "archive", "--format=zip", SHA, "--",
                                           *("backend/" + p for p in paths)], cwd=ROOT)
        with zipfile.ZipFile(io.BytesIO(archive)) as snapshot:
            require(not any(Path(f).name.startswith(".env") for f in snapshot.namelist()), "dotenv excluded")
            snapshot.extractall(work)
        files = list(work.rglob("*.py"))
        start = time.perf_counter()
        for path in files:
            ast.parse(path.read_bytes(), filename=path.name)
        print(f"AST parsed {len(files)} files in {time.perf_counter() - start:.3f}s", flush=True)
        with services(work) as lab:
            jobs = {job: "p0_" + job + "_" + work.name[4:].replace("-", "_") for job in args.jobs}
            asyncio.run(provision(lab, jobs.values()))
            for job, db in jobs.items():
                start = time.perf_counter()
                task = json.dumps([lab, job, db, args.events, args.chunks])
                result = subprocess.run([sys.executable, "-I", __file__, "--worker"],
                                        cwd=work / "backend", env=isolated_environment(work),
                                        input=task, text=True, capture_output=True, timeout=900)
                print(job, f"{time.perf_counter() - start:.3f}s", result.stdout.strip(), flush=True)
                failed |= result.returncode != 0
    return int(failed)


if __name__ == "__main__":
    if sys.argv[1:] == ["--worker"]:
        try:
            with open(os.devnull, "w", encoding="utf-8") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                output = child(*json.load(sys.stdin))
            print(json.dumps(output))
            sys.exit(int(bool(output.get("pytest") or output.get("errors"))))
        except Exception as exc:
            frames = traceback.extract_tb(exc.__traceback__)
            print(type(exc).__name__, [(Path(f.filename).name, f.lineno) for f in frames[-12:]],
                  "cause", type(exc.__cause__).__name__)
            sys.exit(1)
    sys.exit(main())
