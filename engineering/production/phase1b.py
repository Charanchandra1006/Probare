"""Run reviewed current sources inside the guarded disposable Windows lab."""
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


def snapshot(work, base, selection):
    matrix = Path("engineering/production/M02_ROUTES.md")
    (work / matrix).parent.mkdir(parents=True, exist_ok=True)
    (work / matrix).write_bytes((harness.ROOT / matrix).read_bytes())
    if base:
        return original(work, base, selection)
    extras = set(harness.git("ls-files", "-o", "--exclude-standard", "--", *harness.PATHS).decode().splitlines())
    harness.require(extras <= {harness.TEST, "backend/app/services/access_policy.py"}, "review extra sources")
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
    parser = argparse.ArgumentParser()
    parser.add_argument("selection", choices=[*harness.SELECT, "fresh", "prior"])
    parser.add_argument("--base", action="store_true")
    args = parser.parse_args()
    lab = harness.lab
    harness.require(os.name == "nt" and Path(sys.prefix) == lab.ROOT / ".venv/phase1b"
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
            result = subprocess.run([sys.executable, "-I", script, "--worker"],
                                    cwd=work / "backend", env=lab.isolated_environment(work),
                                    input=json.dumps(payload), text=True, capture_output=True, timeout=900)
            print(f"worker {time.perf_counter() - start:.3f}s", result.stdout.strip(), flush=True)
            return result.returncode


if __name__ == "__main__":
    sys.exit(harness.worker() if sys.argv[1:] == ["--worker"] else main())
