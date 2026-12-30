# Prompt 0 local reproduction and measurement plan

Scope is the source at `22fc4932fe7c724f2dafa2fd0424bc4060f25c0e`. See [observations](BASELINE.md) and [audit coverage](FINDINGS.md). No migrations, network checks, load or fault testing against existing services. The comparison target is a disposable Windows lab.

## Guard and prerequisites

Use PowerShell 7 in a fresh process at the isolated worktree root. The runner requires Windows x64, CPython 3.12, uv, Git, Node/npm and the two local binary packages below. It takes no database or Redis connection parameters. Do not run raw pytest, repository Compose, seed scripts or Alembic against an existing environment. The pytest session fixture at `backend/tests/conftest.py:31-45` attempts downgrade to base and ignores its failure. Alembic online at `backend/alembic/env.py:41-53` resolves the application engine regardless of the ini URL override.

- The runner extracts only backend source, tests, scripts and migration resources from the pinned Git object into a fresh private temporary directory under `.venv/phase0`. It rejects dotenv entries. Child processes receive a small allowlist of OS variables and synthetic settings. AI and Graph use mock modes, sign-in uses the development provider in testing mode. Storage health is a local stub. MinIO object writes and deletes are in memory. No external provider contract is established.
- Each run creates a new SCRAM-protected PostgreSQL cluster and a password-protected nonpersistent Redis child on loopback. Generated credentials never appear on the command line or in the report. The runner checks process image, PID, bound listeners, PostgreSQL data directory, empty Redis and empty per-job database before importing application settings. The database owner used for tests has no superuser, role creation or database creation privileges. It owns disposable tables, so this is insufficient to evaluate deployed audit permissions.
- The worker rejects nonmatching database names, checks both URL variables, engine URL and the complete get_engine_config result, and limits Python socket resolution and connections to the three ephemeral listeners. Windows asyncio's own stdlib socket pair is allowed only against its just-created listener. This is a guard for these inspected sources, not an OS sandbox for untrusted code. No provider accounts or live environment files belong in this lab.
- The fresh, prior, suite and sample jobs use separate databases. Both migration smokes check the exact head and rag_chunks. Prior also verifies a tenant inserted at the parent revision. The runner terminates its own Redis process, stops PostgreSQL by its new data directory and removes its run directory. Never redirect cleanup to a shared service. If a host interruption leaves a directory behind, inspect its process and data-directory ownership first. No application rollback is needed.

## Exact commands and setup

From an already prepared worktree run only the three commands in the execution block below. For a new lab, use these steps in a dedicated `pwsh -NoProfile` process. The environment cleanup below is process-local. Never overwrite an existing environment. The offline npm install requires the exact cached lockfile packages. If cache is missing, use an approved package source in an isolated build environment. No credentials are required for public packages.

~~~powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
Set-Location D:\Probare-production-opt
git --no-optional-locks status --short --branch
git rev-parse HEAD
git rev-list --left-right --count bec29420434038d4abb3feaff3e61917e6e6cc03...HEAD
git rev-list --left-right --count origin/main...HEAD
git diff --stat bec29420434038d4abb3feaff3e61917e6e6cc03 HEAD
git ls-files -u
$sha = '22fc4932fe7c724f2dafa2fd0424bc4060f25c0e'
if ((git branch --show-current) -ne 'optimization/probare-production' -or (git rev-parse HEAD) -ne $sha -or (Test-Path .venv)) { throw 'Use a fresh baseline checkout' }
uv --no-config venv --offline --python 3.12 .venv
New-Item -ItemType Directory -Path .venv\phase0
git archive -o .venv/phase0/tracked.zip HEAD -- frontend backend ':!backend/.env*' ':!frontend/.env*'
Expand-Archive -LiteralPath .venv\phase0\tracked.zip -DestinationPath .venv\phase0
$root = (Get-Location).Path
$tempRoot = "$root\.venv\phase0"
$npmCache = "$env:LOCALAPPDATA\npm-cache"
$uvCache = "$env:LOCALAPPDATA\uv\cache"
$keep = 'Path','SystemRoot','SystemDrive','WINDIR','COMSPEC','PATHEXT','TEMP','TMP','PROCESSOR_ARCHITECTURE','NUMBER_OF_PROCESSORS','OS','PROGRAMFILES','PROGRAMFILES(X86)','ProgramW6432','PSModulePath'
Get-ChildItem Env: | Where-Object Name -NotIn $keep | ForEach-Object { Remove-Item -LiteralPath ('Env:\' + $_.Name) }
$env:USERPROFILE = $env:HOME = $env:APPDATA = $env:LOCALAPPDATA = $tempRoot
$env:UV_CACHE_DIR = $uvCache
$env:NPM_CONFIG_CACHE = $npmCache
$env:NPM_CONFIG_USERCONFIG = "$tempRoot\empty.npmrc"
$env:NPM_CONFIG_GLOBALCONFIG = "$tempRoot\global.npmrc"
$env:NPM_CONFIG_REGISTRY = 'https://registry.npmjs.org'
$env:CI = $env:NO_COLOR = '1'
$env:NPM_CONFIG_AUDIT = $env:NPM_CONFIG_FUND = 'false'
$env:VITE_API_URL = 'http://127.0.0.1:1'
$env:VITE_CLERK_PUBLISHABLE_KEY = 'pk_test_' + [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes('phase0.invalid$'))
uv --no-config pip install --python .venv\Scripts\python.exe --only-binary :all: --default-index https://pypi.org/simple -r backend/requirements.txt
uv --no-config pip install --python .venv\Scripts\python.exe --only-binary :all: --default-index https://pypi.org/simple psutil==7.2.2
uv --no-config pip check --offline --python .venv\Scripts\python.exe
uv --no-config pip install --offline --dry-run --python .venv\Scripts\python.exe --only-binary :all: -r engineering/production/windows-test-versions.txt
Push-Location .venv\phase0
New-Item -ItemType Directory -Path pg16
Push-Location pg16
npm.cmd install --prefix . --no-save --ignore-scripts --no-audit --no-fund --fetch-retries=1 --fetch-timeout=60000 @embedded-postgres/windows-x64@16.16.0-beta.19
Pop-Location
Invoke-WebRequest -Uri 'https://github.com/redis-windows/redis-windows/releases/download/7.4.11/Redis-7.4.11-Windows-x64-cygwin.zip' -OutFile redis7.zip -TimeoutSec 90
if ((Get-FileHash redis7.zip).Hash -ne '835999942bbef27e2b01f4a36955522cf19fff6511e67bbfe3fee322f6586705') { throw 'Unexpected Redis archive digest' }
Expand-Archive -LiteralPath redis7.zip -DestinationPath redis7
Push-Location frontend
if (Test-Path node_modules) { throw 'Fresh install required' }
npm.cmd ci --offline --no-audit --no-fund
$env:NPM_CONFIG_OFFLINE = 'true'
npm.cmd run lint
npm.cmd test
npm.cmd run build
npm.cmd run build:electron
node -e "const fs=require('fs'),z=require('zlib'); for(const [,p] of fs.readFileSync('dist/index.html','utf8').matchAll(/(assets\/[\w.-]+\.(?:css|js))/g)){let b=fs.readFileSync('dist/'+p);console.log(p,b.length,z.gzipSync(b).length)}"
Pop-Location
Pop-Location
~~~

The captured Windows dependency list freezes the actual observed environment for comparisons. For an exact replay in another fresh venv, replace the two install commands with `uv --no-config pip install --python .venv\Scripts\python.exe --only-binary :all: --default-index https://pypi.org/simple -r engineering/production/windows-test-versions.txt` and verify `pip check`. The original pip resolution used the project manifest. A dry run should propose no changes. The snapshot is local evidence only and has no effect on application package resolution.

The PostgreSQL npm artifact reported integrity `sha512-gZaGX69jDQLBTVfw0NjgmsJvMVSkdaS24z/jXRgfpQX4oiQ2KGIGsxEpAleCGGYC7ZxWEZcAo7yGHhE0IXGQhg==`. Redis is the checksum-checked community [7.4.11 Windows build](https://github.com/redis-windows/redis-windows/releases/tag/7.4.11). These binaries are local test tools. Neither installs a Windows service. Repeat release qualification on production-equivalent Linux images in approved staging.

The frontend control used a second new directory with `git archive -o .venv/phase0/control.zip 22fc4932fe7c724f2dafa2fd0424bc4060f25c0e -- .gitignore frontend ':!frontend/.env*'`, extracted into `.venv/phase0/webcontrol`. Repeat ci, build and the Node size command from its frontend directory.

### Execution block

Run from the worktree root. Preserve every exit code. A nonzero exit is expected at this SHA for the failing checks below.

~~~powershell
.venv\Scripts\python.exe -I engineering/production/baseline.py
.venv\Scripts\python.exe -I engineering/production/baseline.py --jobs sample --events 1000 --chunks 10000
.venv\Scripts\python.exe -I engineering/production/baseline.py --jobs sample --events 100000 --chunks 50000
~~~

The default runs all four jobs at 101 events and 1,000 chunks. Individual commands may select `--jobs fresh prior`, `--jobs suite` or `--jobs sample`. The runner calls Python AST parsing and Alembic ScriptDirectory checks, `command.upgrade(config, "head")`, prior `command.upgrade(config, "i9d0e1f2a3b4")` followed by head, and `pytest.main(["tests", "-q", "--tb=no", "-p", "no:cacheprovider"], plugins=[result])` from the isolated backend. It retains failing node IDs, lines, types and status codes while discarding application output. No test selection, assertion changes or skip markers. The sample opens the FastAPI lifespan and HTTPX ASGITransport at the actual registered paths. It returns failure for unexpected statuses and count mismatches.

## Fixture contract

Seed 2204932, UTC 2026-01-01. UUIDs derive from the seed and scenario labels. Each of two tenants has two projects, two teams and eight users. In each tenant u0 is team-scoped Frontline, u1 and u2 are QA Auditor reviewers, u3 is QA Manager and the scenario facilitator, u4 is Quality Governance, u5 is System Administrator, u6 is QA Manager then Frontline and u7 has no surviving membership. u2 has no membership in the second project. The two u7 identities also have synthetic disabled provider records only. There is no disabled field on the local User model. No access grant, override, real provider enforcement or revocation result is inferred from these labels.

Project a0 gets N events, N history rows and C chunks. Each other project gets three events and a labeled decoy chunk. Timestamps tie in groups of three. Alternate teams and employee assignments. Every fourth row is High. Cycle through Under Review, Logged, Rebuttal Pending, CAPA In Progress and Closed. Include a dispute, RCA, CAPA, running/paused/breached/completed clocks, mixed submitted/draft calibration scores, synthetic 30-byte evidence and 48-byte CSV content tied to metadata. Object bytes are inert fixtures, with no hosted storage. See fixtures.py for exact deterministic content. For a0 the project, u0 team and High counts must be N, ceil(N/2), ceil(N/4). Use pre-mutation SQL with the deterministic a, a0 and a/team0 keys.

~~~sql
SELECT count(*), count(*) FILTER (WHERE team_id = :team),
       count(*) FILTER (WHERE severity = 'High')
FROM quality_events WHERE tenant_id = :tenant AND project_id = :project
~~~

Check ordered IDs with `ORDER BY created_at DESC, id DESC`, comparing sets, duplicates, boundaries and totals. The current sampler caps traversal at 11 pages for large datasets. For release testing stream the full reference set and every application page. Ground truth for the single SOP question is a0/doc page 1. All decoy citations are wrong. The mock classifier and Graph delivery should each be called once. Expand the label set before drawing quality conclusions.

## Verification gates and source mapping

All sources for these gates are mapped individually in [FINDINGS.md](FINDINGS.md). These are outstanding requirements. No subsequent phase has started.

- **G1 — M01–M08, M32.** Before emergency M01 work obtain grant policy, deploy evidence if authorized and separate owner approval. In a new disposable cluster, test the actual mounted role-write route first with unauthenticated and all five synthetic roles. Cover sibling and other tenant projects, nonmembers, revoked and disabled actors, inappropriate targets, self-escalation, excessive grants, placeholders and invalid roles. Compare users, memberships, permissions and audit before and after denial. Check allowed grants only against signed policy, including actor, target, previous/new role and tenant. Exercise UI role submission, mixed memberships, session refresh and bounded denial on rollback. Retain role listing, authentication, configuration and event read smoke. Require a failing regression before containment and repeat it after. No broad elevation from the permission union. Expand to every route, jobs, claims, account switches, redaction and calibration as policy is settled.
- **G2 — M09–M13, M35.** Repeat clean installs, full suite and migrations. Check fail-closed startup and a synthetic image exclusion canary, runtime UID, trusted ingress, streamed payloads, CORS, quotas and redacted faults. Run dependency, image and secret checks only in approved build isolation. Verify one release migration and the previous compatible build with retained historical data.
- **G3 — M14–M17, M21, M24.** Use independent PostgreSQL transactions, concurrent writes/allocations/retries, rollback and crash after commit. Compare immutable audit history, notification intent, old clients, time boundaries and SLA state. Require explicit compatibility, authority and retention decisions.
- **G4 — M17–M20, M22–M29, M33.** Use isolated staging only with owner-approved capacities. Start with a cold and warm single user. Ramp 10, 50 and 100 active users for 10–20 minutes each, short 200-user stress and 1–2 hours at 100. Assume 1,000 registered provisionally. Re-size before running if that means simultaneous. Start with 45% list/detail, 15% search, 10% disputes, 10% edits, 10% uploads and 10% reports as a proposed mix. Model polling separately and validate mix with the owner. Repeat at fixed seed/profile, measure serialized rows and bytes, p50/p95/p99, throughput, unexpected statuses, SQL counts/time/plans, acquisition and queue wait, CPU, peak RSS, DB/Redis saturation, queue age, retries, worker heartbeat, mock calls and delivery lag. Test duplicate effects, lease loss and recovery with separate workers. Run SOP/AI independently with labeled relevance, citation checks, cost and approved fallback. Stop on unauthorized exposure, corrupted counts, lost writes or agreed saturation thresholds. No production test or fallback.
- **G5 — M08, M29–M32.** Exercise every role in a test browser on fixed desktop and mobile network/device profiles. Capture cold/warm request counts, LCP, INP, CLS, render cost, visibility behavior and account switches. Include keyboard, screen reader, contrast, zoom, focus and dialogs. On an authorized isolated Windows VM use `npm.cmd run build:app` only after reviewing packaging inputs and signing policy. Check signature, startup, sign-in, native file/clipboard flows, IPC boundaries, offline encryption, upgrade, uninstall and rollback. Never publish from these checks.
- **G6 — M21, M33–M35.** Require sanitized host budgets, usage and recovery evidence, named operators and staging approval. Rehearse alerting and restoration to a separate isolated environment. Compare object checksums, SOP versions, audit, events and pending jobs with reference counts, verify older app compatibility and record observed RPO/RTO. No unapproved access to backups.

Proposed targets from the roadmap require owner confirmation. Same-region read/write p95 at most 300/500 ms respectively, unexpected failures below 0.5%, LCP at most 2.5 s, INP at most 200 ms, CLS at most 0.1, healthy notification p95 below 60 s, provider-dependent RAG p95 at most 8 s, availability 99.9%, RPO at most 24 h and RTO at most 4 h. Correctness and isolation require zero omissions, duplicates, lost writes or unauthorized rows. None of these targets is certified by this local run.
