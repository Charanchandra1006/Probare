# Phase 1B.1 scoped policy checkpoint

**Partial, hold release.** M02 P0 maps to A02 Critical and earlier SEC-01 P0. This is an unstaged local checkpoint on optimization/probare-production at 1b5e93af5ea7190b745ac9c3c14aef6d88a8d83a plus the worktree changes. No production evidence, deployment, migration, external provider calls or changes to role data. Prior sources are docs/Roadmap.md, docs/Prompts.md, docs/source-audits/PRODUCTION_AUDIT.md and the completed earlier crosswalk in FINDINGS.md. The separate earlier audit file is still absent. No repository AGENTS.md was found.

## Plan and decisions

Reproduce the union via mounted requests, separate tenant and project authority, bind parent and child IDs in SQL, recheck pending work and repeat the regression controls. Use the existing schema. No automatic enrollment, privilege expansion or inferred tenant authority. The delegated least-privilege policy and the earlier M01 decision guide this local implementation.

- services/access_policy.py lines 12-157 is the capability table and persisted resolver. api/deps/auth.py lines 183-219 applies it to project, tenant and event handlers. ProjectMember must be singular, canonical and joined to an actor and project in one tenant. Read locks protect the resolved binding through the transaction. Unknown capabilities, absent or duplicate membership and foreign references deny. Duplicate insert races from independent external writers still need schema-level treatment. There is no unique membership pair. M01 keeps its specialized ordered locks, ceiling, placeholder exclusions, replay and audit.
- Tenant operations require exactly one same-tenant UserRole to Role binding named System Administrator. Each directory, test email, project creation, taxonomy, SLA and AI configuration or usage action has its own allowlisted capability. AI usage omits subject IDs and generated summaries. A project administrator can grant only within the approved M01 ceiling and cannot list the tenant directory. The explicit new-project exception below applies solely to the trusted CREATE_PROJECT operation.
- services/auth_service.py line 57 retains the existing session fields and display hints. Project access never follows the combined hints. The M03 prerequisite is read-only existing mappings, no email linking, no restoring missing memberships and no self-registration into privileged roles. Existing Entra subjects must match persisted tenant mapping. Unknown or ambiguous accounts need M03 recovery and invitation handling. No token contract has been validated here.

| Project capability | Exact project roles |
|---|---|
| View, create, related conversation, evidence upload, RCA | All five, with event scope |
| Read all project rows, edit, QA decisions, escalation, bulk edit, audit, export, calibration participation | Auditor, Manager, Governance, Administrator |
| Rebuttal submission | Frontline, Administrator |
| Corrective action | Frontline, Manager, Governance, Administrator |
| Effectiveness, reopen, executive | Manager, Governance, Administrator |
| SOP management, calibration management | Manager, Administrator |
| Project edit or delete, M01 grant | Administrator only |

These choices follow the existing five-role hints, state_machine.json decision and reopen rules, SOP management checks and calibration deletion guard. Frontline reads require employee, owner or creator in the requested project. Legacy team and process rules have no project binding and cannot enlarge this scope. No unrestricted cross-project governance capability exists. Reports and audit temporarily require a project reviewer because frontline row-limited export and sensitive-field controls belong to M05. Existing schedule rows are untouched. Missing execution actors fail closed. M06 still needs assigned participants, actor ownership and approved reveal timing.

## Follow-up 1 from independent review

The first checkpoint returned 200 for a project with no administrator. The revised lifecycle tests ran before the fix with the bootstrap selection. All three failed in 14.914 s. The creator had no membership, audit failure injection was never reached, and the roster exposed duplicate and unknown bindings. The current tests exercise the following boundaries.

- POST /projects requires the existing tenant CREATE_PROJECT capability. projects.py lines 141-188 allocates the ID, flushes the new project, creates one ProjectMember for the authenticated creator with System Administrator, and records CREATE_PROJECT_ADMIN against that membership in the same transaction. No client ID, role or beneficiary can override it. No UserRole is created. The creator can list, edit and administer that project even after losing tenant creation rights. A tenant admin cannot use this operation to administer a sibling. Audit failure after flush rolls all three records back. No existing project is bootstrapped or repaired.
- The scoped roster lists only same-tenant users with a single canonical binding to the selected project. The Administration selector uses this roster and the existing M01 API. It no longer fetches /admin/users or offers a new name or an administrator grant. Existing same-tenant users outside the roster can still be assigned by exact known ID under M01. Identity invitation, new enrollment and ID discovery require M03. Account-switch and delayed-mutation UI verification remain M08. Neither the bootstrap nor roster changes alter the emergency grant ceiling.
- DataScopeRule in models/core.py and migration f9e8d7c6b5a4 binds a user to a generic entity ID and tenant. Neither Team nor Process carries a project. QualityEvent.team_id references a tenant-level team. QualityEvent.process_id is a string and also accepts taxonomy labels. There is no persisted grant-to-project relationship or reliable basis to infer one from which project currently uses an entity. The two test_unbound_legacy_rule cases demonstrate a single valid same-tenant ID in two projects with exact frontline memberships. Applying the rule to both would grant access on every future matching membership. The rule stays stored and inactive for expansion. Related event reads remain available and unrelated list, detail, sync, mutation and export stay denied. Recover legitimate scopes through owner-reviewed project-specific read bindings in an additive migration with explicit authorization provenance. Never infer a binding from historical labels, event distribution or current membership alone.
- No method or final path changed. Three HTTP matrix rows now describe new-project bootstrap, roster filtering and M01 grant obligations. The test matrix checks the same 99 pairs and 85 anonymous denials. No schema or route additions.

## Scope and compatibility

[HTTP matrix](M02_ROUTES.md) compares method plus effective path through FastAPI iter_route_contexts, including nested includes. Prompt 0's 88 versioned business operations remain, plus three unversioned health GETs and four public framework routes with GET and HEAD. Total 99 method/path pairs. No other mounted apps. CORS preflight is middleware. The unauthenticated matrix exercises 85 versioned operations, excluding public state machine and the two Graph handshake/integration operations. These counts are registration and authentication evidence only.

- Quality list, count, search, detail, sync and child enrichment bind tenant, project and actor row scope. Workflow, communication, AI, evidence and RAG references are checked against their parents. Unknown or deleted evidence and storage paths outside the canonical tenant/project/event/evidence key cannot be signed. Review legacy keys before release. Already issued URLs keep their prior lifetime.
- Sync writes need explicit project_id in payload_json. Scoped idempotency keys include actor and object. Old retry records remain readable in storage but cannot be trusted for cross-version replay. Quiesce pending retries and reconcile before cutover. AI accepts an optional project_id query argument and can derive the project only from an existing object. Draft and aggregate calls require selection. The four AI callers snapshot the selected ID and reject missing scope. Other client routing, cached data and multi-account isolation remain M08.
- The shared policy controls report template, run, worker and sibling references and calibration project boundaries only. M05 and M06 remain open. No assertion of blind scoring, safe peer disclosure, authorized scheduled recipients, complete audit redaction or verified artifact distribution.
- Only same-tenant, still eligible recipients may see linked notifications. Unbound legacy links and unscoped Teams destinations fail closed. This can suppress existing messages. Review destination ownership and legacy links before rollout. No real messaging provider was exercised.

## Non-HTTP actions

Ten action groups are tracked separately. For each row the two checks are obligations. The last column distinguishes actual evidence from remaining work.

| Execution path | Allow | Deny | Evidence |
|---|---|---|---|
| Bulk processing | current editor and local items | demoted submitter, foreign assignee | pending bulk and mounted submission tests |
| Report processing | authorized manual actor and template | revoked actor or sibling template | report job test, in-memory upload |
| Scheduled reports | approved actor and recipients | absent actor | no scheduler registration found, M05 pending |
| AI analysis | local editor and event | changed authority before persist | mock success and real membership removal during the stub call, no insight persisted |
| Evidence signing and RAG retrieval | scoped event and local asset | foreign parent or deleted evidence | existing evidence and RAG tests, legacy key coverage pending |
| SLA clock and breach processing | exact tenant, clock and event | another tenant's clock | test_sla_and_role_fanout_scope, two persisted clocks, only local breach |
| Fan-out and delivery | currently visible event recipient | unrelated or foreign recipient | in-app SQL and role fan-out verified, real providers pending |
| Deferred evaluation email | same employee, event and address | reassigned or revoked | stubbed dispatch, rejected address substitution and post-queue revocation |
| Outbox mail and Teams | mapped local event recipient | arbitrary address or unbound webhook | stubbed delivery to stored recipient, unrelated, foreign, unbound and revoked cases denied |
| Graph inbox | verified subscription owner | unknown or conflicting owner | unchanged, M07 pending |

## Reproduction

Windows x64, CPython 3.12.6, uv offline wheel cache, 71 pinned packages and pip check. Same private binary prerequisites as TEST_PLAN.md. phase1b.py uses Phase 1A diagnostics and the Phase 0 process, socket, database and provider guards. Each run uses fresh PostgreSQL 16.16 and Redis 7.4.11 with verified private loopback listeners and disposable data. It snapshots current reviewed files plus the matrix. The base flag verifies and archives the fixed Phase 1A commit 1b5e93af5ea7190b745ac9c3c14aef6d88a8d83a even after a later commit. The suite comparison takes the original tests from that commit. Run from the worktree root. Create the isolated environment only if absent.

~~~powershell
uv --no-config venv --offline --python 3.12 .venv/phase1b
uv --no-config pip install --offline --python .venv/phase1b/Scripts/python.exe --only-binary :all: -r engineering/production/windows-test-versions.txt
uv --no-config pip check --offline --python .venv/phase1b/Scripts/python.exe
.venv/phase1b/Scripts/python.exe -I engineering/production/phase1b.py suite --base
.venv/phase1b/Scripts/python.exe -I engineering/production/phase1b.py fresh
.venv/phase1b/Scripts/python.exe -I engineering/production/phase1b.py prior
.venv/phase1b/Scripts/python.exe -I engineering/production/phase1b.py regression
.venv/phase1b/Scripts/python.exe -I engineering/production/phase1b.py suite
~~~

Initial red run used the same guarded regression selection with --base and the Phase 1A environment before expanding the cases. 55 passed and nine failed in 32.901 s. Eight unexpected successes included sibling edit, duplicate membership edit, restored authority, directory and project creation. Foreign edit returned 404 versus expected 403. The first collection attempt used a relative test import and was corrected. A synthetic bulk test exposed a missing parent flush, now explicit. The fresh and prior migration checks passed in 6.215 and 6.275 s at j0e1f2a3b4c5 with the prior data marker preserved. No schema edits.

The pinned baseline suite reran in 47.986 s with 149 passes, 11 failures and zero skips. The M01 directory assertion now expects project-only denial plus tenant-admin success. All grant, state, audit and race assertions remain. Evidence demotion updates the persisted role instead of overriding display fields. Direct event service tests require actor context and verify missing-scope denial. Audit metadata unit input now includes its fixture tenant and project.

## Results

The first two-tenant SLA fixture failed on insert. Migrated PostgreSQL requires a process and legacy warning_threshold_percent in addition to warning_threshold_pct. The test now inserts a complete policy with a tenant-owned process. The worker explicitly flushes clock updates before selecting breaches for notification with scheduler autoflush disabled. Only the local clock breached and only its authorized QA recipient received a delivery row. Repeated-cycle deduplication and real transports remain unverified.

Final guarded regression passed 98/98 in 56.040 s, including all 46 M01 cases and 52 new M02 cases. Full suite compiled 158 backend Python files, then returned exit 1 with 201 passed, 11 failed, zero skipped in 58.124 s. API 136/4, services 17/4, integration 3/3, unit 45/0. Both full runs have the same digest of original node ID, pytest phase and outcome tuples, a6fc4bc91a849126516618e3b6b705b0c7537aab7d3cf927792b3df52a6d4550. This checks the original 160 cases. It cannot prove that every assertion is identical. Changes to four existing test files are described above.

All failures were in the call phase, with the same exception class, status and safe cause on both runs. Only the evidence audit assertion moved from line 123 to 113.

| Exact original node | Result on both runs |
|---|---|
| `tests/api/test_evidence_auth.py::test_evidence_audit_history_preserved` | AssertionError line 123 then 113. HTTP 201/204, SOFT_DELETE instead of DELETE. |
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

The new tests in backend/tests/api/test_scoped_policy.py include a separate expected role matrix for every project capability, each tenant capability and unknown actions. Mounted positives and denials cover project edits, directory, configuration reads, taxonomy creation, mixed QA and frontline event lists, sync read and write, unrelated children and assignment references, notifications, duplicate confirmation, derived access, bulk status, submission and sibling report templates and runs. Real PostgreSQL lock observation verifies that a pending demotion wins a project edit. Both bulk and report processing were exercised with and without revocation before execution. Test coverage remains incomplete for some individual writes and workers listed above. The old unrelated employee test continues to receive a safe 404 and expects 403.

## Client checks

Node 22.20.0 and npm 10.9.3. Applied TEST_PLAN.md's process-local environment allowlist and offline cache setup with tempRoot set to the fresh .venv/phase1b-web4 folder and the synthetic invalid Clerk key and loopback API. Archived tracked frontend HEAD excluding dotenv, then copied both current worktree frontend changes over the archived file. Reproduce in a fresh folder with the same guards.

~~~powershell
git archive -o "$tempRoot/web.zip" HEAD -- frontend ':!frontend/.env*'
Expand-Archive -LiteralPath "$tempRoot/web.zip" -DestinationPath $tempRoot
Copy-Item -LiteralPath frontend/src/services/api/ai.ts -Destination "$tempRoot/frontend/src/services/api/ai.ts"
Copy-Item -LiteralPath frontend/src/components/admin/Administration.tsx -Destination "$tempRoot/frontend/src/components/admin/Administration.tsx"
Set-Location "$tempRoot/frontend"
npm.cmd ci --offline --no-audit --no-fund
npm.cmd run lint
npm.cmd test
npm.cmd run build
npm.cmd run build:electron
node ../../../engineering/production/ai_browser.cjs
~~~

607 packages installed in 29.321 s. Typecheck passed in 10.337 s, 37 helper checks passed in 1.614 s, Vite built in 35.836 s and Electron built in 1.604 s. Chrome 159.0.8154.113 passed five journeys in 6.032 s using an inert Axios adapter. Four AI calls sent project A, rejected missing selection, then sent B. The real React Administration form with a stub session loaded a project roster, excluded administrator choices, submitted the exact project, user and QA Auditor role, then cleared the target on project change without any tenant directory request. No desktop login, private render, live token or delayed account-switch test. Browser probes use a fresh temporary profile, no API requests and a restrictive page content security policy.

## Review and rollback

51 unstaged paths including six new files. Suggested review units are scoped authority and direct callers, object and background enforcement, the AI caller and roster selector, then regression and evidence. Keep compatible changes together for integration. No database rollback is needed. If a legitimate workflow is blocked, hold the affected operation and correct its scoped check. Never restore union checks, implicit assignment, automatic email linkage, unverified destinations or historic unscoped retries. Global readable number allocators, existing ambiguous memberships, previously auto-granted authority and historical artifact mappings still require review. No attempt was made to repair real records or inspect deployment.

Independent verification is required before proceeding to 1B.2. No M03-M08 acceptance, original audit closure, production signoff or authority to proceed to Prompt 2A is implied.

## Independent verification before scoped checkpoint commit (2026-12-30)

After the targeted correction, the actual worktree full backend suite was independently rerun: 201 passed and the same 11 pre-existing failures (59.224 s guarded worker). The immutable 1A reference returned 149 passed and 11 failures (50.562 s). Both had matching original-case digests, and failure IDs, phases, exceptions, status and reasons match; the evidence test line number changed in the revised fixture as noted above. All 158 source files compiled. Both exact changed frontend files matched the tested snapshot by SHA-256; offline typecheck, 37/37 helper checks, Vite, Electron and five inert Chrome journeys independently passed. Route coverage test is included in the full suite (99 method/path pairs). This is a verified incremental 1B.1 checkpoint, not closure of M02 or the remaining 1B gates. Continue in dependency order, with unresolved historical scopes, identity enrollment, token verification, derived data, webhook and client boundaries and deployment risks explicitly open. No live operations performed.
