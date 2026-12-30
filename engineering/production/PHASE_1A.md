# Emergency role assignment, Phase 1A

**M01 / A01, P0. Local gate passed. Broad release remains blocked.** Evidence from 2026-12-30 UTC on `optimization/probare-production`, checkpoint `a680dce213554951b7067107fb1285a34cc21a78` plus the reviewable changes below. No live requests, rollout, schema change, shared identity policy change or Phase 1B work. The deployed revision, provider behavior, exposure and historical activity are unknown.

## Scope and contract

[Owner approval](POLICY_DECISIONS.md#owner-decision-narrow-local-phase-1a-2026-12-30) permits an existing System Administrator in the exact project to assign an existing same-tenant user one of Frontline Employee, QA Auditor, QA Manager or Quality Governance. The [crosswalk](FINDINGS.md#source-closure-index) maps only A01 to M01. The original earlier report was unavailable locally, so the Phase 0 crosswalk and master roadmap supply the earlier context. The local roadmap, prompt pack and newer audit hashes match [the checkpoint](BASELINE.md#scope-plan-and-provenance). No applicable AGENTS.md was found.

The plan was to reproduce unauthorized writes through the registered API, restrict this single operation with locked database checks and an atomic audit, then repeat the regression, matrix and original suite with a deny-by-default rollback. References below are relative to `backend/app` unless otherwise indicated.

- `main.py:99` and `api/v1/api.py:22` mount `POST /api/v1/admin/users/roles`. The client in `frontend/src/services/api/admin.ts:15-21` sends `user_id`, `project_id`, `role` and expects a message. Valid requests keep the same status and message. The unchanged UI in `Administration.tsx:246-258,521-539` still offers free text and an administrator choice. Such requests are denied. UI and desktop interaction were not exercised.
- `api/deps/auth.py:209-243` authenticates and checks generic permissions and membership separately. `services/auth_service.py:267-377` pools roles and can create memberships before validation. MANAGE_USERS also covers QA Manager. None of these supplies grant authority. The route-only dependency in `api/v1/routers/admin.py:52-66` uses the existing authentication function and rejects ORM flushes on this session during authentication. It removes the listener in a finally block. Current provisioning, profile repair or membership restoration requiring a flush therefore cannot authorize this request. Other routes keep their existing behavior. Recheck this guard if authentication moves to direct SQL or another session.
- `admin.py:69-126` locks the tenant-bound project for share, the two same-tenant accounts in ID order for update, then their exact project memberships for update with refreshed state. Exactly one actor membership must be System Administrator. Missing, duplicate, unknown or non-admin actor authority denies. Target membership may be absent or one recognized non-admin role. Reject self-changes, admin grants, duplicate or unrecognized current roles and administrator changes. As a conservative application of the no-admin-to-admin rule, an administrator assignment on the target via another project or UserRole also blocks the operation. These checks supply no positive authority. There is no change to the shared permission resolver.
- Users are matched by stored ID only. Unknown names and emails cannot create users or claim an account. No placeholder flag exists. The guard excludes the old dummy domain `@demo.internal` and the legacy profile markers `@clerk.local` and `New User` from `api/deps/auth.py:83-106`. A legitimate account still bearing these markers will need separate identity review. No invite, email, bootstrap or automatic cleanup path was added.
- `admin.py:128-146` writes a ProjectMember and an ASSIGN_ROLE event through `services/audit_service.py:9-37` in one commit. The event includes the actor, tenant, project, membership ID, target ID and old/new roles. Old value is null at insertion. A replay requesting the already assigned role is reauthorized and returns the original success shape without a second change or audit. No new idempotency-key contract.
- The initial Alembic revision `14ef95dc8611` at lines 262-283 and 349-361 has the needed audit fields and no unique membership pair. The account locks serialize first grants within this operation. Independent writers outside this operation can still create duplicates. No schema migration or changes to existing role data are needed. The test fixture upgraded a fresh database to the single head `j0e1f2a3b4c5` on each run. The previous-schema smoke was not repeated because no migration changed.

The lock and refresh design follows [PostgreSQL 16 row locks](https://www.postgresql.org/docs/16/explicit-locking.html#LOCKING-ROWS), [read committed behavior](https://www.postgresql.org/docs/16/transaction-iso.html#XACT-READ-COMMITTED), [SQLAlchemy refresh](https://docs.sqlalchemy.org/en/21/orm/queryguide/api.html#populate-existing) and [session events](https://docs.sqlalchemy.org/en/21/orm/extensions/asyncio.html#using-events-with-the-asyncio-extension).

## Reproduction

PowerShell 7.7.0 on Windows x64, Git 2.51.1.windows.1, uv 0.11.16, CPython 3.12.6. The new offline venv installed all 71 packages in [the exact version list](windows-test-versions.txt) and passed uv pip check. FastAPI 0.170.4, SQLAlchemy 2.1.10, asyncpg 0.32.0, Alembic 1.20.1, HTTPX 0.29.0, pytest 9.2.0 and pytest-asyncio 1.5.0. Use the existing private binary directories under `.venv/phase0` prepared as in [TEST_PLAN](TEST_PLAN.md#exact-commands-and-setup). No need to reinstall or replace the Phase 0 environment.

From the authorized worktree, use the installation block only for a missing Phase 1A environment with the wheels already cached.

~~~powershell
Set-Location D:\Probare-production-opt
git status --short --branch
git rev-parse HEAD
if (Test-Path .venv\phase1a) { throw 'Use the existing environment for the execution block' }
uv --no-config venv --offline --python 3.12 .venv\phase1a
uv --no-config pip install --offline --python .venv\phase1a\Scripts\python.exe --only-binary :all: -r engineering/production/windows-test-versions.txt
uv --no-config pip check --offline --python .venv\phase1a\Scripts\python.exe
.venv\phase1a\Scripts\python.exe -I -V
~~~

Run each command independently and retain its exit status. The control regression, matrix and both full suites are expected to return 1 for the failures below.

~~~powershell
Set-Location D:\Probare-production-opt
.venv\phase1a\Scripts\python.exe -I engineering/production/phase1a.py regression --base
.venv\phase1a\Scripts\python.exe -I engineering/production/phase1a.py regression
.venv\phase1a\Scripts\python.exe -I engineering/production/phase1a.py matrix
.venv\phase1a\Scripts\python.exe -I engineering/production/phase1a.py suite --base
.venv\phase1a\Scripts\python.exe -I engineering/production/phase1a.py suite
.venv\phase1a\Scripts\python.exe -I -c "from pathlib import Path;import time;t=time.perf_counter();files=list(Path('backend').rglob('*.py'))+list(Path('engineering/production').glob('*.py'));[compile(p.read_bytes(),str(p),'exec') for p in files];print(len(files),'files compiled in',round(time.perf_counter()-t,3),'s')"
git diff --check
~~~

[phase1a.py](phase1a.py) uses an explicit source list from the checkpoint and the new test file. Without `--base` it copies the actual worktree bytes and rejects unexpected changed source paths. With `--base` it reads the checkpoint and adds the current regression module only for the focused comparison. The worker imports [baseline.py](baseline.py) unchanged, reuses its loopback checks, network guard and private environment, and replaces the results collector only in that process. It verifies the resolved provider modes, inert adapters and destination before test setup. Never run raw pytest against an existing database. The fixture attempts a downgrade before upgrading.

Each run used a new PostgreSQL 16.16 cluster and Redis 7.4.11 process with verified owner processes, listeners, database directory and empty destination. The guarded worker used development authentication, mock AI and Graph, stub storage health and in-memory object writes. The mounted HTTPX/ASGI tests use the real development provider with a test database session dependency. No real Clerk, Entra, disabled-user enforcement, ingress, external delivery or provider contract was tested. There is no local disabled column on User. There was no frontend or desktop code change, so their Phase 0 results remain historical.

## Results

Times are guarded worker wall seconds including pytest setup and migration, excluding snapshot and service startup. All five final runs had zero skips, collection, setup or teardown errors.

| Selection | Passed | Failed | Exit | Seconds |
|---|---:|---:|---:|---:|
| Regression against checkpoint | 7 | 39 | 1 | 24.954 |
| Regression against worktree | 46 | 0 | 0 | 25.149 |
| Existing auth, roles, role workspaces, security matrix and security verification | 18 | 1 | 1 | 14.988 |
| Checkpoint full suite | 103 | 11 | 1 | 26.025 |
| Worktree full suite | 149 | 11 | 1 | 43.085 |

The worker parsed all 155 original backend Python files, plus the new test when present. Separate in-memory compilation of 159 backend and evidence Python files passed in 0.293 s. Source SHA-256 with LF normalization for `admin.py` was `bb0288822701d73fff0299e900762aa04f5807f60e85e99aea853fa5fa07be93` before and `2428a4610e9bdb3feadb39a03535436770c29368b161430c71590995447970e5` after. Both final regression runs used `dc2b972b911bd1c3f6717f1aec09b463519c8a4b50f703a9719f824058b8d904` for the test module.

The first 40-case reproduction found a false positive in the audit-failure test. An unrelated insertion failure could also return 500. The revised test requires the injected failure to be reached after a flush. The next 41-case checkpoint run failed 34 times, including a malformed request that changed state before the handler. The first patch passed 40/41. An overlong email-shaped ID returned 400 and was changed to a uniform unknown-ID 404. The final matrix added five denial cases. Only the final same-test comparisons are tabulated above.

### M01 regression comparison

All IDs below share `tests/api/test_admin_roles.py::` and pytest phase `call`. Parameters are the literal suffixes inside brackets. Every listed failure passed after the patch. The remaining seven denial controls passed both times.

| Case and parameters | Checkpoint observation |
|---|---|
| `test_denied_actor` • Frontline Employee, QA Auditor, QA Manager, Quality Governance, none, global, mixed, sibling, ambiguous, legacy | All ten returned 200 and changed state. Submitted actor and permission fields did not make these callers legitimate. |
| `test_auth_cannot_restore_a_grantor_before_body_validation` | 422 and changed state with no valid body. The pre-route dependency can restore memberships. After patch, 403 and unchanged state. |
| `test_denied_request` • unknown-target-404, name-404, email-404, foreign-404, admin-403, mixed-403, second-403, duplicate-403, legacy-403, grant-admin-403, self-elevate-403, empty-id-404 | All twelve returned 200 and changed state, including a malformed existing cross-tenant link and unapproved dummy creation. |
| `test_denied_request` • foreign-new-404, dummy-404, profile-404, New User-404, global-403, sibling-403 | UnboundLocalError on uuid. The nested import on the old dummy path shadowed the module import when inserting for an existing account. |
| `test_grant_and_replay` • Frontline Employee, QA Auditor, QA Manager, Quality Governance | Same uuid error. After patch, a single membership and attributable event with unchanged state on replay. |
| `test_update_preserves_sibling_and_records_old_role` | HTTP 200 but ValueError when expecting one audit row and getting zero. After patch the original membership ID survives, the sibling stays unchanged and the old and new role match. User listing and auth refresh also return 200. |
| `test_audit_failure_rolls_back` • member, target | The injected audit failure was never reached. Update returned 200 and insertion returned 500. After patch both reach the failure after flush and return 500 with unchanged state. |
| `test_pending_role_change_wins` • admin-Frontline Employee, member-System Administrator | Both returned 200. After patch an independent PostgreSQL transaction observes the blocked request via pg_blocking_pids, commits the actor demotion or target promotion, then the request returns 403 with only the competing change retained. |
| `test_simultaneous_first_grants` | Same uuid error. After patch, two grantors receive 200 and exactly one membership and one event exist. |

Denial snapshots compare all columns in tenants, projects, users, user_identities, roles, user_roles, project_members and audit_events before and after requests. They include all synthetic fixtures in both tenants. No successful-grant audit is written for a denial. Stable replay is covered for the same role, with a separate denied attempt on the sibling project.

### Full-suite comparison

The original 114 cases have identical full node IDs including parametrization, setup/call/teardown and outcomes. Both sorted tuple digests are `83aa4cb2f7b3e1291e84cb7306965799441fb73389880bdadb0a491b37dfbe8c`. The complete failure lists also matched on case ID, phase, exception class, test line, response status codes and the safe reason fields below. Every failure occurred in `call` without parameter suffixes. All remain open.

| Exact pytest ID | Same observation before and after |
|---|---|
| `tests/api/test_evidence_auth.py::test_evidence_audit_history_preserved` | AssertionError line 123. HTTP 201/204, SOFT_DELETE instead of DELETE. |
| `tests/api/test_evidence_security.py::test_evidence_magic_byte_mismatch` | AssertionError line 66. HTTP 400 with “Could not determine file type securely” instead of the expected extension mismatch. |
| `tests/api/test_security_matrix.py::test_idor_unrelated_employee_access` | AssertionError line 114. HTTP 404 expected 403. This is the sole matrix failure. |
| `tests/api/test_sync_engine.py::test_offline_sync_and_conflict_resolution` | KeyError line 39, missing team fixture entry. |
| `tests/services/test_sla_service.py::test_sla_due_date_with_configured_policy` | TypeError line 45, invalid SLAPolicy keyword name. |
| `tests/services/test_sla_service.py::test_sla_status_due_soon` | AssertionError line 73, ON_TRACK expected DUE_SOON. |
| `tests/services/test_sla_service.py::test_sla_status_at_risk` | AssertionError line 81, DUE_SOON expected AT_RISK. |
| `tests/services/test_sla_service.py::test_sla_status_custom_policy` | TypeError line 122, invalid SLAPolicy keyword warning_threshold_percent. |
| `tests/test_health.py::test_health_check` | AssertionError line 8. HTTP 200, ok plus instance, expected status alone. |
| `tests/test_health.py::test_health_live` | AssertionError line 14. HTTP 200, alive plus instance, expected status alone. |
| `tests/test_health.py::test_health_ready` | AssertionError line 20. HTTP 200, ready plus instance and checks, expected status alone. |

## Safety and next decision

The owner should independently review this diff and the deployed revision. If exposure is confirmed or uncertain, seek explicit operational approval for a tested patch or a reversible restriction of just this POST at every reachable ingress and backend path. Verify denied writes leave state unchanged, check allowed assignments and audit on the candidate in isolated staging, and preserve an audited recovery path. If rollback is needed, keep the guard or block the operation before reverting any application version. Verify the block on each replica and keep it until a corrected build passes the same tests. Do not restore the unguarded handler, remove memberships or rewrite audit history.

With separate authorization, reconcile recent role changes, current memberships and available audit and access records, prioritizing administrator assignments, duplicates, orphaned placeholders and foreign links. The old handler wrote no grant audit, so absence of events cannot settle historical use. Coordinate an investigation with the owner if evidence warrants it. No historical abuse is established.

The shared permission union and ordinary authentication's identity linking and membership restoration remain unresolved. A separate request can still exercise those paths. Review M02-M08 and the owner policy before starting Phase 1B. This evidence does not authorize a release, deployment or further implementation.

## Independent verification before commit (2026-12-30)

The orchestrator inspected the actual diff and reran the guarded real PostgreSQL/Redis commands for worktree regression (46 passed, exit 0, 25.785 s), checkpoint suite (103 passed, 11 failures, exit 1, 27.929 s) and worktree suite (149 passed, 11 failures, exit 1, 45.190 s). Both full suite original-case SHA-256 digests matched the above exactly; all eleven failures had identical full IDs, phases, exception class, line, status and diagnostic facts. All 159 Python files compiled. The approved Phase 1A local acceptance passes; no new regressions found in the collected tests. Provider contracts and broad release remain unverified. No schema or frontend change; immutable roadmap and prompts hashes match, original main is unchanged. The next prompt requires owner-approved broader policy.
