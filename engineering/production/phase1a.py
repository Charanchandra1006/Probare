"""Run M01 tests in the existing disposable Windows lab, with a fresh CPython venv."""
import argparse
import asyncio
import ast
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import traceback
import zipfile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import baseline as lab
from baseline import ROOT, require

BASE = "a680dce213554951b7067107fb1285a34cc21a78"
TEST = "backend/tests/api/test_admin_roles.py"
HANDLER = "backend/app/api/v1/routers/admin.py"
PATHS = ["backend/" + name for name in ("app", "tests", "alembic", "alembic.ini", "pytest.ini", "scripts")]
SELECT = {
    "regression": "test_admin_roles",
    "matrix": "test_auth_api or test_role_workspaces or test_security_matrix or test_security_verification or test_roles",
    "suite": "",
}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def snapshot(work, base, selection):
    # A fixed source allowlist excludes local configuration, caches and other untracked files.
    paths = set(git("ls-tree", "-r", "--name-only", BASE, "--", *PATHS).decode().splitlines())
    if base:
        source = git("archive", "--format=zip", BASE, "--", *PATHS)
        with zipfile.ZipFile(io.BytesIO(source)) as archive:
            original = {rel: archive.read(rel) for rel in paths}
    else:
        changed = set(git("diff", "--name-only", BASE, "--", *PATHS).decode().splitlines())
        extra = set(git("ls-files", "-o", "--exclude-standard", "--", *PATHS).decode().splitlines())
        require((changed | extra) <= {HANDLER, TEST}, "review unexpected source changes first")
    if not base or selection == "regression":
        paths.add(TEST)
    count = 0
    for rel in sorted(paths):
        path = ROOT / rel
        require(path.resolve() == path and not path.name.startswith(".env"), "unsafe source")
        data = original[rel] if base and rel != TEST else path.read_bytes()
        dest = work / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        if dest.suffix == ".py":
            ast.parse(data, filename=rel)
            count += 1
        if rel in (HANDLER, TEST):
            print(rel, hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest(), flush=True)
    print("AST parsed", count, "Python files", flush=True)


class Results(lab.Results):
    """Keep full pytest node IDs, phases and safe diagnostics. Never print tracebacks or bodies."""
    def pytest_sessionstart(self, session):
        from app.core.config import settings
        from app.integrations.storage.minio_adapter import MinIOStorageAdapter
        require(settings.APPLICATION_ENV == "testing" and settings.AUTH_PROVIDER == "development"
                and settings.MS_GRAPH_PROVIDER == settings.AI_PROVIDER == "mock"
                and settings.STORAGE_PROVIDER == "minio"
                and settings.STORAGE_ENDPOINT == os.environ["STORAGE_ENDPOINT"]
                and settings.REDIS_URL == os.environ["REDIS_URL"]
                and settings.DATABASE_URL == os.environ["TEST_DATABASE_URL"]
                and not any((settings.SMTP_HOST, settings.RESEND_API_KEY, settings.AI_API_KEY,
                             settings.CLERK_SECRET_KEY, settings.MICROSOFT_CLIENT_SECRET,
                             settings.SUPABASE_SERVICE_ROLE_KEY, settings.TEAMS_WEBHOOK_URL))
                and MinIOStorageAdapter.upload_file.__module__ == lab.__name__
                and MinIOStorageAdapter.delete_file.__module__ == lab.__name__, "provider guard failed")
        self.original = []

    @pytest.hookimpl(tryfirst=True)
    def pytest_runtest_makereport(self, item, call):
        super().pytest_runtest_makereport(item, call)
        if call.excinfo:
            # Report only known synthetic assertion facts, excluding random identifiers.
            error = str(call.excinfo.value)
            facts = [s for s in (
                "SOFT_DELETE", "Could not determine file type securely", "404 == 403",
                "'team'", "'name' is an invalid keyword", "'warning_threshold_percent' is an invalid keyword",
                "ON_TRACK", "DUE_SOON", "AT_RISK", "'instance'", "'checks'",
                "(200, False)", "(422, False)", "local variable 'uuid'", "expected 1, got 0",
            ) if s in error]
            if item.nodeid.startswith("tests/test_health.py::"):
                response = call.excinfo.traceback[-1].frame.f_locals.get("response")
                if response is not None and response.status_code == 200:
                    body = response.json()
                    facts.extend(k for k in ("instance", "checks") if k in body)
                    facts.extend(s for s in ("ok", "alive", "ready") if body.get("status") == s)
            self.diagnostics.setdefault(item.nodeid, [type(call.excinfo.value).__name__]).append(facts)

    def pytest_runtest_logreport(self, report):
        super().pytest_runtest_logreport(report)
        if report.failed or report.skipped:
            _, *rest = self.failures[-1]
            self.failures[-1] = (report.nodeid, *rest)
        if not report.nodeid.startswith(TEST.removeprefix("backend/") + "::"):
            self.original.append((report.nodeid, report.when, report.outcome))

    def pytest_sessionfinish(self, session, exitstatus):
        self.counts["node_ids_sha256"] = hashlib.sha256(
            json.dumps(sorted(item.nodeid for item in session.items)).encode()
        ).hexdigest()
        self.counts["original_cases_sha256"] = hashlib.sha256(
            json.dumps(sorted(self.original)).encode()
        ).hexdigest()


def worker():
    try:
        with open(os.devnull, "w", encoding="utf-8") as sink, \
                contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            private, db, selection = json.load(sys.stdin)
            if SELECT[selection]:
                os.environ["PYTEST_ADDOPTS"] = '-k "' + SELECT[selection] + '"'
            # Reuse the complete guarded worker including engine, DSN, socket and Alembic checks.
            # Only the reporting plugin differs in this child process.
            lab.Results = Results
            result = lab.child(private, "suite", db, 0, 0)
        print(json.dumps(result))
        return result["pytest"]
    except Exception as exc:
        print(type(exc).__name__, [(Path(f.filename).name, f.lineno)
                                   for f in traceback.extract_tb(exc.__traceback__)[-8:]])
        return 2


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("selection", choices=SELECT)
    parser.add_argument("--base", action="store_true", help="checkpoint sources, plus M01 tests for regression")
    args = parser.parse_args()
    require(os.name == "nt" and Path(sys.prefix) == ROOT / ".venv/phase1a"
            and lab.LAB.resolve() == lab.LAB, "use the Windows Phase 1A venv")
    print("checkpoint" if args.base else "worktree", args.selection, flush=True)
    with tempfile.TemporaryDirectory(prefix="run-", dir=lab.LAB) as folder:
        work = Path(folder)
        snapshot(work, args.base, args.selection)
        with lab.services(work) as private:
            db = "p0_suite_" + work.name[4:].replace("-", "_")
            asyncio.run(lab.provision(private, [db]))
            start = time.perf_counter()
            result = subprocess.run([sys.executable, "-I", __file__, "--worker"],
                                    cwd=work / "backend", env=lab.isolated_environment(work),
                                    input=json.dumps([private, db, args.selection]),
                                    text=True, capture_output=True, timeout=900)
            print(f"worker {time.perf_counter() - start:.3f}s", result.stdout.strip(), flush=True)
            return result.returncode


if __name__ == "__main__":
    sys.exit(worker() if sys.argv[1:] == ["--worker"] else main())
