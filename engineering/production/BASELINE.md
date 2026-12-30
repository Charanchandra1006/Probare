# Probare Phase 0 baseline

**Partial. Hold release and further implementation.** Windows lab, 2026-12-30 UTC. The mounted role-assignment handler has no administrative authorization check and the permission resolver pools roles from different projects. **M01 and M02 need urgent owner review.** Deployed SHA, real configuration, exposure and historical activity are unknown. No live service was probed. Obtain sanitized build evidence and explicit authority for any temporary restriction or review. If affected, consider a narrow denial of role writes with a controlled recovery path. Do not reopen unsafe access during rollback.

This work changes only the local baseline, synthetic fixtures and evidence. No production code, schema, provider setting, CI, tracked dependency, Git history, main checkout or reference document was changed. No remediation or subsequent prompt has started. See the [finding ledger](FINDINGS.md), [source and route inventory](INVENTORY.md), [decision checklist](POLICY_DECISIONS.md) and [exact setup, commands and test gates](TEST_PLAN.md).

## Scope, plan and provenance

1. Confirm worktree, instructions and four sources. Reconcile M01–M35, prioritizing the two urgent findings and beginning M33/M34 evidence.
2. Inspect the tracked application, package scripts, migrations and destructive pytest fixture. Use isolated, ephemeral services and a clean frontend install. Preserve failures and existing improvements without changing the application.
3. Exercise the registered API using fixed synthetic data, record single-user measurements, compare historical results and identify owner decisions, test gaps and safe rollback. Keep only evidence and setup under `engineering/production`.

Worktree `D:\Probare-production-opt`, branch `optimization/probare-production`, SHA `22fc4932fe7c724f2dafa2fd0424bc4060f25c0e`. Initial status clean, no unresolved index entries. No applicable AGENTS.md was present at the drive root, worktree root, target directories or in the tracked tree. The shared contract and Prompt 0 in Prompts.md govern this run. The source checkout and its pre-existing untracked audit were excluded. The reference copies remain ignored under docs. The seven tracked documentation files are listed in INVENTORY.md. No ignore rules were changed.

| Input | Verification |
|---|---|
| docs/Roadmap.md, master roadmap | 41,509 bytes. SHA-256 `D829ABD18244497A7A9972D2D30C117FE264970634BB4B4391A90EF9A30C428F` |
| docs/Prompts.md, operating contract and Prompt 0 | 74,394 bytes. SHA-256 `09B44F30E6A559D4BB1DBE99634F95179BCB882E82E64EB1CDCEB565967FC39E` |
| docs/source-audits/PRODUCTION_AUDIT.md | 41,408 bytes. SHA-256 `6F893DF609F630A298CACED78D6A446CA4D400434EEDB79D2EAF0FE7E0F96BD8`. All 25 newer IDs reviewed. |
| Probare-Production-Readiness-Roadmap.md | Authorized original audit supplied by the owner, reported 25,434 bytes. Full text read, lines 1–120, all 23 earlier IDs. No local copy. The transfer required native extended attributes, unavailable in this Windows Python. A text reconstruction would not establish byte identity. |

The earlier revision `bec29420434038d4abb3feaff3e61917e6e6cc03` is an ancestor. Left/right counts were 0/3 with commits 2f7e6b28, a6e74183 and 22fc4932. Thirteen paths changed, 720 lines added and 89 removed. The current SHA matches the newer audit. The local main and cached origin/main refs both match HEAD, divergence 0/0, and this branch has no tracking upstream. No fetch or merge was performed. The earlier report's fork comparison, current remote divergence and potential merge conflicts need separate review.

Improvements since the earlier audit include atomic Redis rate windows, bucket pruning, hashed caller identifiers, request timing and correlation, configurable pool timeout/recycle/pre-ping, payload and timeout middleware, client response handling, a Render Blueprint and six additional static test definitions. Preserve them. The entry limit still depends on Content-Length. Source review resolves the issuer discrepancy in M04. Issuer-derived key lookup is distinct from passing an issuer to the Clerk decode call. Provider contracts remain unverified.

## Current architecture and coverage

- 257 tracked files before this work. Frontend includes 58 source files and five Electron files. App.tsx selects workspaces, QEMSContext manages shared data, API helpers choose a project and attach identity. Vite uses a relative base with named vendors. The preload bridge exposes native operations, offline sessions and local database functions.
- Backend includes 96 application Python files plus the state machine. FastAPI middleware wraps request context, CORS, security, gzip, size, rate and timeout controls. main.py mounts api/v1/api.py. The [route table](INVENTORY.md) maps 24 routers, 88 versioned operations, three health handlers and direct client call sites. get_current_user resolves provider identity and AuthService context. Permission, membership and row checks vary by handler and service. Some routers use SQLAlchemy directly. Eight repository files, eight model files and 19 service files include package initializers where present.
- PostgreSQL stores events, workflow, audit, scope, evidence metadata, jobs and SOP chunks. Private objects use MinIO or Supabase. Redis supports rate limiting and leases. APScheduler runs SLA, inbox, outbox and notification-delivery cycles in web processes outside testing. Bulk and report jobs use background tasks. Identity options include Clerk and Entra. External adapters include Gemini, Graph/Teams, Resend and SMTP. Providers were isolated or stubbed throughout.
- Compose includes two PostgreSQL definitions, Redis, MinIO and a mounted development backend with reload. It was not launched. Render specifies Docker, readiness, production mode, two web processes, allkeys-lru and nominal 20+10 DB connections per process. It lacks an explicit Graph override and one-time migration command. Vercel specifies asset caching, headers and SPA rewrites. These files do not establish live behavior.
- Python requirements and pytest.ini, Alembic ini and env, Dockerfile, frontend package.json, package-lock v3, tsconfig, Vite, Vercel, root bun.lock and Render config were reviewed. No tracked CI workflow, backend type/lint command, browser suite, signed installer, packaged desktop update or release attestation was found. The frontend has one helper harness. Python has 34 test modules plus conftest, 111 test definitions and 114 runtime cases. Alembic has 22 revisions, one base 14ef95dc8611 and one head j0e1f2a3b4c5. Both online upgrade paths reached it.

## Environment and exact results

Windows 10.0.26300 x64, AMD Ryzen 7 7445HS, 12 logical CPUs, 15.23 GiB visible RAM, PowerShell 7.7.0, Git 2.51.1.windows.1. No CPU pinning, browser or network throttling. The browser and desktop runtime were not opened. Requests used in-process HTTPX and ephemeral loopback PostgreSQL 16.16, Redis 7.4.11 and an inert storage health responder. The app used development identity and mock providers. No production credentials, provider accounts, customer data or prior database were used.

The default Python launcher found no interpreter. uv 0.11.16 found CPython 3.12.6 and created a fresh root .venv. Docker CLI 29.4.3 was installed but its local engine pipe was absent. No installed server binaries were usable for this lab. Disposable Windows test packages avoided starting existing workloads. The [setup instructions](TEST_PLAN.md) give the complete commands, precautions and package provenance.

| Check | Result | Duration or limits |
|---|---|---|
| Python install | Offline cache miss for fastapi-limiter, then clean public wheels install, 70 packages plus psutil 7.2.2 | 0.646 s initial miss, 101.304 s for 70 packages. [Snapshot](windows-test-versions.txt) matched 71/71. Offline dry-run proposed no changes, uv pip check clean. |
| Python syntax | 155/155 tracked backend Python files parsed. Both added scripts parsed separately. | 1.049 s for tracked files. No configured backend type or lint command. |
| Empty migration | Pass, fresh database, head and rag_chunks verified | 5.311 s |
| Previous schema | Pass, separate database at i9d0e1f2a3b4, synthetic tenant retained after head | 5.424 s. No production restore claim. |
| Whole pytest suite | **103 passed, 11 failed, 0 skipped, 0 errors**, pytest exit 1 | 36.264 s including worker startup and fixture migrations |
| Default sample | Failed cursor parity, other recorded requests reached their expected HTTP statuses | 12.002 s including test migration, 0.873 s seeding |
| 1k events / 10k chunks | Failed cursor and search parity | 17.553 s including test migration, 5.225 s seeding |
| 100k events / 50k chunks | Failed search parity. Full cursor traversal deliberately unmeasured at this volume. | 72.515 s including test migration, 50.503 s seeding |

### Failure isolation

| Suite | Passed | Failed | Skipped |
|---|---:|---:|---:|
| tests/unit | 45 | 0 | 0 |
| tests/services | 17 | 4 | 0 |
| tests/api | 38 | 4 | 0 |
| tests/test_database.py and tests/test_health.py | 3 | 3 | 0 |

These are observed failures of the original tests at the pinned revision. No assertions or application code were changed. Lines below are relative to backend/tests.

| Test and line | Observed failure and scope |
|---|---|
| api/test_evidence_auth.py:123, test_evidence_audit_history_preserved | Upload 201 and delete 204. Expected DELETE, service records SOFT_DELETE at services/evidence_service.py:308. Review audit contract. |
| api/test_evidence_security.py:66, test_evidence_magic_byte_mismatch | HTTP 400, expected message absent. No native libmagic was installed. Signature fallback can reject unidentified bytes earlier. Repeat with Linux libmagic. |
| api/test_security_matrix.py:114, test_idor_unrelated_employee_access | 404 vs expected 403. services/communication_service.py:55-65 returns 404 when scoped lookup finds no event. This case returned no conversation. |
| api/test_sync_engine.py:39, test_offline_sync_and_conflict_resolution | KeyError before event creation. conftest.py:147-152 omits team in setup_ai_test_data. Offline conflict behavior unverified. |
| services/test_sla_service.py:45 and :122, test_sla_due_date_with_configured_policy and test_sla_status_custom_policy | Two TypeErrors constructing SLAPolicy. Tests use legacy name, resolution_target_hours and warning_threshold_percent fields. Inspect models/meta.py against policy before changes. |
| services/test_sla_service.py:73 and :81, test_sla_status_due_soon and test_sla_status_at_risk | Two threshold assertions disagree with services/sla_service.py:64-101. The tests use 5.5 and 4 hours remaining in a 24-hour window. Confirm rules with the owner. |
| test_health.py:8, :14 and :20, test_health_check, test_health_live and test_health_ready | Three exact-body assertions failed with HTTP 200. main.py also returns instance metadata and readiness checks. |

Setup history is excluded from the final counts. Initial Windows initdb required a path for the generated password and asyncio needed its own verified loopback socket pair. An early HTTP storage prototype produced 99 passes and 15 failures in 88.818 s. A rerun stalled reading the prototype request body and only that test child was stopped after 401.634 s. The supervisor stopped its services. The final object adapter stub avoids those network writes. An intermediate diagnostic hook stopped at 45 cases with pytest exit 3. The corrected hook completed all 114. An initial sample also encountered Windows log encoding and was repeated with a UTF-8 discard sink. No provider validation is inferred from the stub.

### Frontend and Electron

Node 22.20.0, npm 10.9.3, React 19.3.0, TypeScript 5.8.3, tsx 4.23.13, Vite 6.4.3, Tailwind 4.3.3, esbuild 0.25.12, Electron 44.4.1 and electron-builder 26.15.3. SHA-256 of the frontend npm lock is `784E1C112B34E1450613E0843B3CF900B73780FED038ED62788A3A25A383CC0D`. Both installs used the lock and cached package artifacts with empty node_modules and inert public configuration. npm deprecation warnings were recorded. No advisory review was run.

| Command | Current | Newer audit reference |
|---|---|---|
| npm.cmd ci --offline --no-audit --no-fund | 607 packages in 37.583 s, second clean control 27.513 s | Reused dependencies |
| npm.cmd run lint | Pass in 10.300 s. Runs tsc --noEmit, no separate lint rule engine or typecheck script. | TypeScript pass |
| npm.cmd test | 37 helper assertions passed, 0 failed, 0 skipped in 1.853 s | 37 passed |
| npm.cmd run build | 2,472 modules, Vite 32.95 s, 35.424 s wall. Control 31.50 s, 33.968 s wall. | 2,472 modules, one run 11.79 s |
| npm.cmd run build:electron | Pass in 1.743 s. Main 1,210,704 bytes and preload 1,287 bytes. | Bundles passed |
| npm.cmd run build:app | Blocked. This workstation is not an approved clean packaging and signing VM. | Unverified |

| HTML-referenced asset | Current raw bytes | Current gzip bytes | Historical reference |
|---|---:|---:|---|
| Entry | 614,737 | 160,821 | 614,771 raw |
| Charts preload | 384,285 | 111,863 | 384,285 raw |
| Clerk | 86,930 | 22,762 | — |
| Query | 50,228 | 15,439 | — |
| Icons | 29,982 | 6,179 | — |
| All five JS | 1,166,162 | 317,064 | 1,166,196 raw, about 317.10 kB gzip |
| CSS | 95,485 | 16,691 | 65,120 raw, about 11.61 kB gzip |

The second clean build included the root ignore file. It reproduced the same output names, byte sizes and large-chunk warning. CSS is 30,365 bytes larger and entry JS is 34 bytes smaller than the historical report. Its precise installed packages and build conditions were unavailable. No causal or performance regression claim follows. The status bar health interval is 30 seconds, events 60 seconds and notifications 15 seconds. That implies about seven periodic requests per minute per active client if all fire, or about 11.7 requests/s for 100 active clients. These are static estimates. Browser request timing, tab throttling, redirects, accessibility and installer behavior remain unmeasured.

## Local measurements

Counts below precede the synthetic PATCH and dispute. Each dataset has two tenants, four projects, 16 users, 26 memberships, four teams, two scope rules, two provider-only disabled identities with no remaining grants, four SLA clocks, one dispute, one RCA, one CAPA, one evidence row and one completed report. There are three calibration participants and two evaluations. Four documents contain the focus corpus plus three decoys. Total event and audit rows each equal the focus count plus nine. See [fixture definitions](fixtures.py) and the [SQL oracle](TEST_PLAN.md).

| Focus events / chunks | First page / reported total | Distinct events via cursor | Scoped total / SQL | Search hits / SQL High | Local RAG ms | Outbox prep / direct cycle ms |
|---|---|---|---|---|---:|---|
| 101 / 1,000 | 100 / 101 | 100, one omitted | 51 / 51 | 26 / 26 | 199.54 | 21.28 / 16.99 |
| 1,000 / 10,000 | 100 / 1,000 | 982, 18 omitted | 500 / 500 | 25 / 250 | 2,183.63 | 4.04 / 9.76 |
| 100,000 / 50,000 | 100 / 100,000 | 1,100 in 11 pages, capped | 50,000 / 50,000 | 25 / 25,000 | 10,011.25 | 4.66 / 11.53 |

Readiness reported database, Redis and stub storage OK. For each corpus the single labeled SOP page ranked first in five citations with zero foreign document IDs returned. Local hash fallback was used for retrieval and natural-language search reported no AI. Each mock classification and mock Graph dispatch recorded one call. One outbox item reached PROCESSED in each run. Preparation includes enqueue and commit. The direct worker cycle includes commit and excludes scheduler delay. No lease-loss, background queue age, token billing, real provider quality or availability measurement.

### Request observations

One request per row, in order. All times in ms. Bytes are uncompressed response bodies. SQL counts successful cursor executions and sums driver execution intervals. Acquisition measures pool.connect wall time including overhead and any pre-ping, so it is only an upper bound on pool queue wait. CPU is process CPU delta at Windows timer precision, including zeros. RSS is sampled MiB after the request, not peak memory. Other local build or test activity overlapped portions of the small profiles. No p95 or deployment extrapolation. The search oracle uses high severity before the mutation. PATCH updates a title, and dispute submits a synthetic rebuttal.

| Events | Operation | HTTP | Bytes | SQL count | Wall | SQL | Acquire | CPU | RSS |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 101 | live | 200 | 38 | 0 | 39.83 | 0 | 0 | 15.62 | 137.8 |
| 101 | ready | 200 | 93 | 1 | 641.7 | 0.88 | 1.36 | 593.75 | 138 |
| 101 | list | 200 | 130324 | 14 | 166.76 | 41.13 | 1.47 | 140.62 | 142 |
| 101 | cursor0 | 200 | 61 | 5 | 19.96 | 4.77 | 0.92 | 15.62 | 142 |
| 101 | scoped | 200 | 65119 | 15 | 48 | 18.04 | 0.71 | 62.5 | 142.1 |
| 101 | detail | 200 | 1537 | 13 | 30.25 | 10.94 | 0.92 | 31.25 | 142.1 |
| 101 | search | 200 | 35247 | 15 | 45.56 | 10.65 | 0.72 | 31.25 | 142.7 |
| 101 | rag | 200 | 2635 | 7 | 199.54 | 72.02 | 1.1 | 203.12 | 148.6 |
| 101 | categorize | 200 | 59 | 7 | 153.17 | 16.49 | 1.12 | 15.62 | 146.7 |
| 101 | patch | 200 | 1283 | 15 | 34.77 | 9.69 | 2.27 | 15.62 | 146.7 |
| 101 | dispute | 201 | 149 | 12 | 72.86 | 29.71 | 1.04 | 46.88 | 146.8 |
| 1000 | live | 200 | 38 | 0 | 35.9 | 0 | 0 | 0 | 139.6 |
| 1000 | ready | 200 | 93 | 1 | 493.09 | 0.73 | 1.33 | 468.75 | 139.6 |
| 1000 | list | 200 | 130312 | 14 | 254.34 | 49.75 | 0.91 | 156.25 | 142.2 |
| 1000 | cursor0 | 200 | 129166 | 14 | 42.06 | 15.33 | 0.84 | 0 | 142.8 |
| 1000 | cursor1 | 200 | 129166 | 14 | 36 | 11.13 | 0.67 | 31.25 | 142.9 |
| 1000 | cursor2 | 200 | 129166 | 14 | 40.52 | 13.17 | 1.2 | 31.25 | 143 |
| 1000 | cursor3 | 200 | 129166 | 14 | 39.78 | 13.27 | 1.02 | 31.25 | 143 |
| 1000 | cursor4 | 200 | 129166 | 14 | 37.89 | 13.49 | 0.83 | 31.25 | 143 |
| 1000 | cursor5 | 200 | 129166 | 14 | 42.34 | 13.35 | 0.84 | 15.62 | 143.1 |
| 1000 | cursor6 | 200 | 129166 | 14 | 34.85 | 10.49 | 0.77 | 31.25 | 143.1 |
| 1000 | cursor7 | 200 | 129166 | 14 | 36.53 | 11.02 | 0.91 | 31.25 | 143.1 |
| 1000 | cursor8 | 200 | 105919 | 14 | 35.58 | 13.24 | 0.74 | 31.25 | 143.1 |
| 1000 | scoped | 200 | 65120 | 15 | 40.1 | 16.81 | 1.23 | 15.62 | 143.1 |
| 1000 | detail | 200 | 1537 | 13 | 25.95 | 9.67 | 0.85 | 31.25 | 143.1 |
| 1000 | search | 200 | 33909 | 15 | 55.23 | 12.07 | 1.21 | 46.88 | 143.9 |
| 1000 | rag | 200 | 2647 | 7 | 2183.63 | 988.04 | 0.67 | 2109.38 | 154.7 |
| 1000 | categorize | 200 | 59 | 7 | 147.44 | 19.72 | 1 | 15.62 | 154.7 |
| 1000 | patch | 200 | 1283 | 15 | 38.97 | 11.3 | 1.65 | 31.25 | 154.8 |
| 1000 | dispute | 201 | 149 | 12 | 111.59 | 34.48 | 1.27 | 62.5 | 154.8 |
| 100000 | live | 200 | 38 | 0 | 45.27 | 0 | 0 | 46.88 | 139.1 |
| 100000 | ready | 200 | 93 | 1 | 600.62 | 0.76 | 1.68 | 546.88 | 139.2 |
| 100000 | list | 200 | 130314 | 14 | 420.81 | 246.68 | 0.88 | 140.62 | 142.3 |
| 100000 | cursor0 | 200 | 129168 | 14 | 169.6 | 134.22 | 1.17 | 62.5 | 142.9 |
| 100000 | cursor1 | 200 | 129168 | 14 | 161.87 | 132.25 | 0.95 | 31.25 | 143 |
| 100000 | cursor2 | 200 | 129168 | 14 | 148.72 | 119.43 | 0.72 | 31.25 | 143.1 |
| 100000 | cursor3 | 200 | 129168 | 14 | 160.16 | 132.1 | 1.09 | 46.88 | 143.1 |
| 100000 | cursor4 | 200 | 129168 | 14 | 150.25 | 120.31 | 0.76 | 0 | 143.1 |
| 100000 | cursor5 | 200 | 129168 | 14 | 139.59 | 113.7 | 1.08 | 15.62 | 143.1 |
| 100000 | cursor6 | 200 | 129168 | 14 | 233.68 | 206.01 | 1.1 | 15.62 | 143.1 |
| 100000 | cursor7 | 200 | 129168 | 14 | 153.75 | 121.1 | 1.2 | 0 | 143.1 |
| 100000 | cursor8 | 200 | 129186 | 14 | 133.03 | 108.94 | 0.92 | 15.62 | 143.1 |
| 100000 | cursor9 | 200 | 129268 | 14 | 127.92 | 105.64 | 0.7 | 15.62 | 143.1 |
| 100000 | scoped | 200 | 65122 | 15 | 169.16 | 143.15 | 0.66 | 46.88 | 143.2 |
| 100000 | detail | 200 | 1537 | 13 | 89.05 | 68.95 | 1.37 | 31.25 | 143.2 |
| 100000 | search | 200 | 33909 | 15 | 159.74 | 113.69 | 0.97 | 46.88 | 144.1 |
| 100000 | rag | 200 | 2654 | 7 | 10011.25 | 4144.07 | 1.16 | 9687.5 | 157.4 |
| 100000 | categorize | 200 | 59 | 7 | 234.22 | 15.84 | 44.54 | 31.25 | 157.4 |
| 100000 | patch | 200 | 1283 | 15 | 121.06 | 56.56 | 1.46 | 15.62 | 157.5 |
| 100000 | dispute | 201 | 149 | 12 | 102.37 | 31.72 | 1.3 | 15.62 | 157.5 |

## Gate and handoff

Passed local checks include syntax, dependency compatibility, both migration paths, two clean frontend installs and builds, the type check, helper harness and two Electron bundles. The complete pytest command and all three sample commands returned nonzero. Five separate verification areas remain blocked or unrun. They cover deployed revision and operations, live provider contracts, browser journeys, signed Windows packaging and production-equivalent staging including backup/restore, load and recovery. Hosted limits, cost, backups, RPO/RTO and shipping state are unknown. See [owner decisions](POLICY_DECISIONS.md).

The register has 28 confirmed findings, five partial and two blocked. None closed. This packet has no commit. Evidence and setup are new, untracked files under engineering/production. All runtime artifacts stay ignored. A reviewer can rerun the commands without depending on the dirty source checkout. Retain the access hold. Consider only independently authorized emergency M01 containment after G1 policy and targeted isolated regression checks. Do not combine it with this baseline or treat unrelated failures as resolved.

## Independent verification and owner-approved checkpoint (2026-12-30)

The same isolated Windows baseline was independently rerun against the pinned original revision. Both migration jobs passed; the previous-schema synthetic marker survived. The full backend suite reproduced the same 11 specific failures (103 passed), with no application changes. The frontend type check, 37 helper assertions, web build and Electron bundle all passed independently. All 35 master rows, 48 distinct source IDs and 76 source-to-master links matched exactly. The owner approved preserving this evidence as a checkpoint despite the existing test failures and separately approved the strict local Phase 1A policy below. This is not a green release gate. No production access, deploy, push or merge is authorized.
