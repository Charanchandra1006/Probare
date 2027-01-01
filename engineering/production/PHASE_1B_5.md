# 1B.5 - M08 client private state (P0, A21 / SEC-05)

Local checkpoint against f4494ffe791bd15b428d9f191ac00e2cbd633b2d on optimization/probare-production. Partial pending independent verification and supported environment checks. G1 remains blocked.

## Decision and compatibility

The previous module cache, mutable project resolver and union display could outlive an identity or project. App.tsx now mounts context/PrivateSession.tsx before private rendering. Each Clerk user/session/organization verifies an uncached /auth/me, checks subject, internal actor, tenant and recognized project mappings, then mounts a fresh QueryClient. Workspace keys begin with private, user, session, organization, tenant, actor, project and current role. Changes to the role map or creation authority also remount the subtree. Devtools share that lifetime. QEMSContext.tsx scopes queries, mutations, optimistic writes and invalidation. Local drafts, selected objects, search and previews cannot move into the next workspace. Project switching rechecks access. No fallback to a sibling on revocation.

services/api/client.ts checks the live owner before and after token lookup, on adapter dispatch and on completion including errors. Each verification or workspace owns its cancellation signal. Disposal invalidates the owner, aborts transport, cancels queries and clears both caches. Sign-out, session change, pagehide and authorization failures remove private state. History restore requires verification. Focus, visibility and a visible 30-second poll recheck memberships. This is detection on refresh or denial, without server push. A server write already dispatched may commit under its original scope. Cancellation cannot recall issued links or downloaded files.

| Surface | Scope and evidence |
|---|---|
| Session, navigation, project creation and administration | Additive project_roles and can_create_project in backend auth schema/service. Exact persisted membership drives each role hint. Only explicit unambiguous active tenant admin authority enables creation, including the empty-project case. The backend retains the legacy aggregate fields for compatibility. The renderer uses a single selected role. Administration requires explicit admin project selection and scoped roster. No tenant directory inference. |
| Events, taxonomy, search, bulk, workflow, RCA, CAPA, effectiveness, rebuttals, discussion, evidence and AI | services/api/workspace.ts binds feature clients to the owned transport and project. Project-specific paths or parameters travel with each operation. Retired calls cannot silently retarget. Delayed query, optimistic mutation, token, upload, AI and discussion fixtures check dispatch or cancellation. |
| Reports, downloads, audit, RAG, calibration, projects and roster | Owned transport and explicit project arguments. Scoped component lifetime guards local state. Existing inert browser checks exercise CSV, calibration, roster and AI. Source review covers remaining clients, without claiming an interactive journey for every endpoint. Public health and state-machine reads carry no workspace data. |
| Notifications | Optional project_id on list, read and read-all narrows existing tenant/recipient/visible event predicates. Omission retains legacy behavior. Mounted tests verify unrelated project denial including unchanged read state and positive authorized reads. OS notices omit private details. |
| Desktop and sync | Electron serves the same renderer and Clerk sign-in. No active renderer offline replay client was found. Six legacy unbound auth/database IPC actions including clearing now deny without opening files. Error recovery preserves historical browser storage. Never replay, delete or assign old records to the current login. Before enabling recovery, back up locally under operator control, validate each owner, tenant, project, version and replay idempotency against authoritative records and audit explicit reconciliation. Keep ambiguous entries held. |

No route additions or migrations. M02_ROUTES.md updates obligations within 101 registrations (90 versioned, three health, eight framework), including the 87 protected anonymous probes. Ship the additive API before any renderer update. Missing scope metadata fails closed. Keep the additive fields and restricted IPC on rollback. Restrict the affected surface and roll forward with a corrected scoped client. Do not restore a shared cache, role union routing or legacy unbound storage.

## Guarded comparison

From the worktree use `.venv\phase1b-graph\Scripts\python.exe -I engineering/production/phase1b.py --client` followed by the arguments below. Reused CPython 3.12.6 phase lab dependencies, disposable loopback PostgreSQL 16.16 and Redis 7.4.11, verified process/data directory and effective engine guards, sanitized environment and inert providers. The new selector pins f4494ffe above for the reference. Candidate uses the actual working tree. Only tests/api/test_client_scope.py is new relative to that reference. No standalone migration change to rehearse.

| Arguments | Worker seconds | Outcome |
|---|---:|---|
| suite --base | 81.611 | 167 files, API 216/4, services 17/4, integration 3/3, unit 45/0. Total 281 passed, 11 failed, exit 1 |
| client | 11.818 then 14.209 | Initial missing project_roles KeyError at line 17, then both mounted tests passed, exit 0 |
| suite | 91.956 | 168 files, API 218/4, remaining categories unchanged. Total 283 passed, 11 failed, exit 1 |
| regression | 104.962 | 185 API and one unit passed, including all prior 184 M01–M07 cases, exit 0 |

No skips. Original sorted node ID, phase and outcome SHA-256 on both full runs was `75e7afc884eedbd7744818aff2f665248a61e7ff01557b27302297ad79407c20`. Direct comparison of the full sanitized failure arrays also matched. All failures were in call phase and remain open below.

## Offline client verification

Node 22.20.0 and npm 10.9.3. Archive with `git archive -o "$tempRoot/web.zip" f4494ffe791bd15b428d9f191ac00e2cbd633b2d -- frontend ':!frontend/.env*'` and expand under .venv/phase1b-client-web. Use TEST_PLAN.md isolated process environment, offline cache, separate homes, inert publishable key and loopback discard API (127.0.0.1 port 1). From the extracted frontend, `npm.cmd ci --offline --no-audit --no-fund` installed 607 packages in 28.913 s with deprecation warnings. Overlay all .ts and .tsx files from worktree `git ls-files -co --exclude-standard -- frontend/src frontend/electron` at matching paths and compare SHA-256 before running. These include all modified client sources.

| Command from extracted frontend | Seconds | Exit 0 result |
|---|---:|---|
| npm.cmd run lint | 9.472 | tsc --noEmit |
| npm.cmd run test | 1.343 | 37 passed, zero failures |
| npm.cmd run build | 30.737 | Vite built |
| npm.cmd run build:electron | 1.243 | Main and preload built |
| node ../../../engineering/production/ai_browser.cjs | 2.011 | Calibration, CSV, redirect props, denial/retry, four AI journeys, roster grant and switch |
| node ../../../engineering/production/client_browser.cjs | 2.926 | 13 stages in isolated Chrome using actual main.tsx, StrictMode, mock Clerk, Axios adapter and public fetch |
| node ../../../engineering/production/client_electron.cjs | 0.122 | Compiled main/preload in VM with stub IPC and filesystem. Six storage actions denied with zero file access, picker and clipboard bridges retained |

Browser assertions cover same-tab account and session changes, pending account lookup, cold project transitions with slow reads and writes, empty caches after disposal, token delay before bulk dispatch, role loss, no membership, explicit first-project creation, expiry, synthetic pagehide/pageshow/history events, logout, stale AI/evidence and late discussion. The harness probes the mounted context as well as rendered controls. Native back-forward caching, live identity timing, end-to-end provider transport and installed desktop behavior remain unverified.

## Release gates

Independent review, the eleven existing failures, supported web and installed desktop sign-in/revocation checks and historical queue reconciliation remain open. Retain M02–M07 gates for scoped role approval, mapping and recovery administrators, provider configuration and staging, report destination/privacy and historical provenance, owner-confirmed calibration lifecycle/quorum/override, and approved Graph trust/ownership. No live service or data changes. No release or next phase authorized.

## Unchanged failures

| Exact original node | Observed call failure |
|---|---|
| `tests/api/test_evidence_auth.py::test_evidence_audit_history_preserved` | AssertionError HTTP 201/204, SOFT_DELETE. Baseline line 113 expected DELETE. |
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

## Independent orchestration review (2027-01-02)

Reviewed the actual 49-path patch, including owned Clerk session and project transport, role hints against persisted policy, notification predicates, cache disposal, scoped query/mutation keys, preserved legacy storage and the guarded runner. No new route or schema; no live provider or data. Original reference documents and main remained unchanged. Verified all 65 tracked/new frontend source files against the isolated offline snapshot by SHA-256; reran tsc, 37/37 frontend helpers, Vite web build (28.94s, existing chunk warning), Electron main/preload build, existing inert Chrome journeys, 13-stage private-session Chrome fixture, and compiled IPC denial fixture. All passed.

Independently ran the guarded Windows Phase 1B.5 runner with --client suite --base (84.572s, 281 passed / 11 existing failures), --client suite (78.915s, 283 passed / 11 existing failures), and --client regression (97.824s, 186 passed / 0 failures). Verified loopback private Redis and PostgreSQL PID/data directories. All 292 pinned outcomes have identical SHA-256 75e7afc884eedbd7744818aff2f665248a61e7ff01557b27302297ad79407c20; exact eleven diagnostic arrays matched. No new regressions. All reviewed source hashes matched after tests; git diff --check passed.

M08 local checkpoint accepted; M01-M08 local security and regression work verified to the documented limits. G1 production qualification remains open for the explicitly documented owner/provider, installed desktop, historical data reconciliation and existing failure gates. The roadmap permits 2A local platform work without release or performance integration; carry all unresolved gates forward. This is not approval for a live cutover, deployment, provider configuration, or a production-readiness claim.
