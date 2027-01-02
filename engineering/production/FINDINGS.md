# Probare finding ledger

**Hold broad release.** M01 has a [locally verified Phase 1A patch](PHASE_1A.md). Deployed exposure remains unknown and M02 is still urgent. Baseline source review at `22fc4932fe7c724f2dafa2fd0424bc4060f25c0e` on `optimization/probare-production`. See the [baseline](BASELINE.md), [inventory](INVENTORY.md), [gate definitions](TEST_PLAN.md) and [pending owner decisions](POLICY_DECISIONS.md).

## Phase 2B desktop hold

[M32 evidence and rollback](PHASE_2B.md) at 574b7071 supersedes the historical desktop row below. P1, P0 if unsafe desktop shipped. A10 High and DESK-01 P1 remain partial. Local guarded suite 315/315 and clean client checks passed. Native offline access stays disabled. Full audit, image advisory, signed Windows lifecycle, provider parity and owner review of retained data block distribution.

## Phase 2A backend quality checkpoint

[Guarded comparison at ad8c31c6](PHASE_2A.md#phase-2a-backend-quality-checkpoint) reproduced 304/315 and verified 315/315 on Windows with identical node IDs. Security regression passed 186/186. M13 (A23, OPS-01, UI-02) remains partial. Run 53236766334 passed both secret scans and Linux image smoke, with Linux backend, full npm audit and image advisory gates still red on the base. M24 (DATA-03) has verified local fixes for policy inserts and stage selection, with cross-client semantics still open. Corrected fixtures and stronger checks for scoped denial, evidence, sync and health do not close M02, M08, M11, M12, M20 or M21. No production evidence or release approval.

## Phase 2A CI qualification

[Run 53234996584 at e39a1c53](PHASE_2A.md) partially verifies M09/M10 on Linux. Image build, non-root smoke, exclusion, migrations, production boot and image secret scanning passed. The checkout scan failed remotely. The pending workflow change replaces one locally reproduced synthetic fixture false positive with build-time generation. Pinned Trivy passed locally without exclusions. Image advisory rows and backend failed node IDs require sanitized CI output. M13 remains blocked by the full npm audit and failing backend suite. Local Windows comparison retained the exact 315 outcomes, 304 passed and 11 historical failures. No claim of identical Linux failures. G1 and G2 stay open.

## Phase 2A local evidence

See [the 2A checkpoint and rollback checklist](PHASE_2A.md) for updated M09-M13 and minimum M33 evidence at 0ce92515d55b29ecb2c0286cbec5a2b65d50a81f. All six remain partial. G1 and G2 remain open.

Follow-up verification on the same base preserved all 294 outcomes and passed 21 new cases. M09 passed fresh and prior production-mode boot with a restricted runtime role and real CORS construction. M10 requires actual Docker and image scan evidence. M11/M33 covered mounted HTTP and domain errors, safe correlation and redaction. M12 exercised spool capacity, 25 MiB multipart and rotating signed tokens for one actor. M13 passed clean client builds and blocking lint with warnings. Full npm audit still fails on tar 7.5.24 via electron-builder and seven moderate entries. Installer contents remain unverified. The 18 local secret scanner hits were classified by provenance in the checkpoint. No CI exceptions were added. The table below preserves the original observations.

## Reading the register

The first table reconciles the master register with the baseline SHA unless a later phase is cited. Confirmed means the described source behavior is present. It does not imply exploitation. Partial identifies specific existing improvements or local evidence with outstanding criteria. Blocked identifies facts that require operational evidence. All rows have static source evidence. Explicit measurements are local. Gate references describe outstanding tests unless the baseline records a result.

The following statements apply to the original Prompt 0 run only. Owner assignment and residual-risk signoff are pending. No fix, PR, commit, migration, deployment, accepted-risk expiry or change in application behavior. The evidence and isolated runner are the only additions. The baseline is the before result. After is unmeasured. Rollback consists of stopping this lab and setting aside just the phase files. No application or data rollback is required. Future closures must record owner, approval, change SHA, passing tests, after result, residual risk and data-safe rollback in the relevant row. Keep any approved access restrictions in force.

Locations are relative to `backend/app` unless rooted at backend, frontend or the repository. R means `backend/app/api/v1/routers`, S means `backend/app/services`, F means `frontend/src`. The phase column records roadmap placement only.

| Master and priority | Phase | Source IDs | Status | Finding and current source | Evidence and risk | Verification remaining |
|---|---|---|---|---|---|---|
| M01 P0 | 1A | A01 | fixed+verified locally | **Role grants** — a680dce2 plus [1A worktree changes](PHASE_1A.md), R/admin.py:47-146, api/v1/api.py:22, main.py:99 | The owner approved the strict local policy. Mounted API and PostgreSQL tests showed unauthorized writes and pre-route membership creation. The handler now requires an existing exact-project administrator, denies ambiguous and protected targets, and records each grant atomically. | backend/tests/api/test_admin_roles.py, 7 passed / 39 failed before, 46 passed after. No new full-suite failures. Verify deployment and provider behavior separately. Preserve denial or block this operation on rollback. |
| M02 P0 | 1B.1 | A02, SEC-01 | partial | **Project roles** at 1b5e93af plus [scoped policy changes](PHASE_1B_1.md), S/access_policy.py:46-157, api/deps/auth.py:183-219, S/quality_event_service.py:20-73 | Mounted regressions reproduced sibling edits, tenant access and membership restoration. 98/98 targeted passed, full 201/11 versus 149/11 on pinned 1A (1b5e93af). Exact project and separate tenant checks now protect the exercised paths. See [HTTP obligations](M02_ROUTES.md) and job evidence. | Keep G1 open for independent review, unexercised boundaries and M03-M08 dependencies. Preserve denials on rollback. |
| M03 P0 | 1B.2 | A03, SEC-02 | partial | **Identity lifecycle** at cd6a2a69 plus [local changes](PHASE_1B_2.md), S/identity.py:12-130, models/core.py:19-57, k1f2a3b4c5d6 | Existing unreviewed mapping returned 200, now held. Audited binding and revocation, collision and race tests passed. Both upgrade paths passed. | Review historical links and administrator recovery before cutover. Preserve binding and review data on rollback. |
| M04 P0 | 1B.2 | A03, SEC-03 | partial | **Token validation** at cd6a2a69 plus [local changes](PHASE_1B_2.md), S/tokens.py:39-177, api/deps/auth.py:23-62 | Signed wrong issuer, missing expiry and wrong party returned 200 before, 401 now. Clerk and Entra profile, selection, rotation and outage tests passed. 142/142 targeted, 243/11 versus 201/11 full. | Confirm actual web and Electron origins, redirect and provider contracts in staging. Never restore permissive decode. |
| M05 P0 | 1B.3 | A04, SEC-04 | partial | **Reports and audit** at 3b8cc1f3 plus [local changes](PHASE_1B_3.md), S/reporting_service.py:77-416, R/audit.py:25-102, R/bulk.py:98-141 | Frontline register denied and audit exposed fields before. SQL row/field oracle, export, artifact, recipient revocation and redaction tests passed. Full 259/11 versus 243/11, same original outcomes. Guarded regression 158/158. | MinIO report storage disabled. M27 formula protection open. Hold unbound schedules and legacy artifacts. Verify private storage and actual URL expiry before rollout. Retain provenance. M21 separate. |
| M06 P1 | 1B.3 | A05 | partial | **Calibration** at 3b8cc1f3 plus [local changes](PHASE_1B_3.md), R/calibrations.py:63-280, CalibrationCenter.tsx | Baseline accepted impersonation and exposed derived scores. Verified blind equivalence, own zero score, all-assigned quorum, serialized facilitator reveal, benchmark, spread, rationale and attribution. No override. | Owner confirmation required for reveal timing, quorum and override policy. Hold legacy sessions. Verify historical facilitator and evaluation provenance, retain nullable columns and avoid rollback to premature disclosure. |
| M07 P1 / P0 if exposed | 1B.4 | A09 | partial | **Graph notifications** at f6000417 plus [local changes](PHASE_1B_4.md), R/microsoft_integrations.py:11-57, S/graph_inbox.py:27-184, workers/inbox_worker.py:16-60 | Mock accepted delivery, POST challenge failed before. Verified scoped ownership, lifecycle, replay, disabled handling, migration retention and worker rollback. 184/184 targeted, full 281/11 versus 259/11 with matching original outcomes and diagnostics. | Off by default. Hold old workers and historical records. Confirm operator binding, fresh root, real provider semantics, permissions, proxy logging and timing in approved staging. Retain provenance on rollback. |
| M08 P0 | 1B.5 | A21, SEC-05 | partial | **Client isolation** at f4494ffe + local diff. F/context/PrivateSession.tsx:19-187, F/context/QEMSContext.tsx:81+, F/services/api/client.ts:14-68, frontend/electron/main.ts | Shared cache and mutable project routing replaced with owned transport, scoped workspace and exact role hints. Unbound storage held. [Evidence](PHASE_1B_5.md) includes 186 targeted passes, 281/11 to 283/11, 37 helpers, Chrome transitions and compiled IPC denial. | Independent review, real provider and desktop checks, historical reconciliation pending. Roll forward with scoped fixes only. |
| M09 P0 for fresh release | 2A | A06, OPS-01 | partial | **Fresh release** — render.yaml:15-22,59-80, core/config.py:63,97-107, backend/Dockerfile:25-31 | Production rejects the default mock Graph mode. Blueprint omits its override and a release migration command. Both isolated migration paths passed. | G2 still needs a synthetic production-mode image, missing-config refusal, once-only migration and compatible rollback. |
| M10 P1 | 2A | A11, OPS-01 | confirmed | **Image context** — backend/Dockerfile:1-17, docker-compose.yml:73-82 | The image copies the backend context without a tracked backend ignore file or USER directive. Historical image contents are unknown. | G2 needs an inert exclusion canary, layer and UID checks, pinned clean build and separate development context. |
| M11 P1 / P0 if disclosure confirmed | 2A | A13, REL-02 | confirmed | **Failure disclosure** — main.py:149-163, S/evidence_service.py:189-194, S/rag_service.py:225-244, integrations/ai/gemini_provider.py:185-256,303 | Readiness and upload failures can expose exception text. Provider URLs and diagnostics can carry sensitive values. No live disclosure established. | G2 must verify synthetic markers absent from client, log and trace sinks while correlation survives. |
| M12 P1 | 2A | A12, REL-02 | partial | **Traffic and proxy limits** — api/middleware/resilience.py:13-44, api/deps/rate_limiter.py:11-27,37-58,93-101,144, backend/Dockerfile:30-31 | Atomic Lua TTL handling, hashed actor keys and local pruning now exist. Content-Length only, forwarding trust and origin policy still need ingress evidence. | G2 needs streamed limits, trusted proxy attribution, multi-worker failover, fallback memory, CORS and quota checks. |
| M13 P1 | 2A, maintain through 9 | A23, OPS-01, UI-02 | partial | **Dependency and release gates** — backend/requirements.txt:1-22, frontend/package.json:7-17,29-63 | Clean installations work here. Python dependencies mostly have floors, both Clerk packages and duplicate Vite declarations remain. No tracked CI gate. Pytest is red. | G2 needs deterministic resolution, real lint, browser, image, migration and release checks with required failure handling. |
| M14 P0 | 3 | A07, INT-01 | partial | **Concurrent updates** — S/quality_event_service.py:420, S/workflow_service.py:43, R/quality_events.py:371 at 9c30178e | Competing edits committed and conflicting transitions hit IntegrityError. Scoped locks, mapper checks and explicit version advances. See test_atomic.py writer, QA Auditor close, decision, sync, bulk and SLA races. client_browser.cjs verifies retained drafts, stale rejection and event-bound advice. [Phase 3](PHASE_3.md) | Hold legacy version window and incompatible writers. |
| M15 P0 | 3 | A15, INT-02 | partial | **Readable identifiers** — S/quality_event_service.py:121, R/projects.py:65, R/calibrations.py:51 at 9c30178e | Per-request scans replaced by three transactional counters. Parallel creation, rollback, legacy seeds and route tests in test_atomic.py and phase1b.py. [Phase 3](PHASE_3.md) | Quiesce all old allocators. Preserve counter state and approve restore before switch. |
| M16 P1 | 3 | A16, INT-03 | partial | **Replay handling** — S/workflow_service.py:192, R/quality_events.py:37, F/services/api/client.ts:48 at 9c30178e | Existing actor scope retained. Unique transaction claim replaces lookup race. test_atomic.py and client_browser.cjs cover connection loss, replay, scope, mismatch and retry. Transition retries recheck visibility before returning current state. [Phase 3](PHASE_3.md) | Retain historical keys. Hold expiry, compatibility horizon and old queue reconciliation. |
| M17 P1 | 3, 4 | INT-03, A08 | partial | **Notification intent** — R/quality_events.py:142,401 and R/rebuttals.py:81 at 9c30178e | Post-commit work moved to durable intent. test_delivery_retry and test_children_replay_and_employee_scope exercise faults, retries and reassignment. [Phase 3](PHASE_3.md) | Keep provider transport at least once. Reconcile pending records before Phase 4. |
| M18 P1 | 4 | A08, A17, REL-03, AI-01 | confirmed | **Accepted jobs** — R/reports.py:136-158, R/bulk.py:68-102, S/reporting_service.py:284-335, core/scheduler.py:169-181 | Bulk and report submission use process-local background tasks. No durable reclaim job is registered. SOP ingestion is inline. | G4 needs crash/reclaim at every boundary, private artifacts, bounded retry and preserved 202/run identifiers. |
| M19 P1 | 4 | A19, REL-01 | confirmed | **Lease ownership** — core/scheduler.py:54-114,133-181, main.py:40-48 | Hostname identifies a lease. Renewal loss breaks the renewer while work can continue. Worker row claims remain useful. | G4 needs real Redis expiry and two overlapping workers, fencing, recovery, duplicate-effect and backlog evidence. |
| M20 P1 | 4 | A19, PERF-02, REL-02 | partial | **Pool and readiness** — core/database.py:25-33, main.py:109-163, render.yaml:4-5,21-22,49-58 | Pool tuning now includes pre-ping and recycle. Nominal 60 connections per two-process replica before other consumers. Readiness probes storage and treats a Supabase 404 as healthy. Limits unknown. | G4 needs confirmed budgets, wait distribution, missing-bucket, Redis outage and stale connection cases. See health failures. |
| M21 P1 | 3, 8 | OPS-02, A04 | partial | **Audit history** — models/integration.py:6, repositories/audit_repository.py:6 at 9c30178e | Added append-only trigger and correlation. phase1b.py runtime role probe covers insert, rollback and mutation denials. [Phase 3](PHASE_3.md) | Verify actual grants and approved maintenance. Hold retention and Phase 8 restore. |
| M22 P1 | 5 | A14, DATA-01 | confirmed | **Pagination and derived counts** — F/services/api/events.ts:91-102, F/components/dashboard/CommandCenter.tsx:66-75, S/quality_event_service.py:105-120, R/quality_events.py:253-264,305-312 | Client discards page metadata. Timestamp-only traversal returned 982 of 1,000 tied rows. Natural-language search saw 25 high-severity rows against 250 in SQL. | Measured by sample. G4 requires complete traversal, scope, filters, search, dashboard and drill-down parity at all profiles. |
| M23 P1 | 5 | DATA-02 | confirmed | **List hydration** — S/quality_event_service.py:104-124,191-254,395-412 | Count and batch hydration include evidence, child workflows and history on a list page. The 1k profile returned 130,312 bytes and used 14 SQL executions. | Measured by sample. G4 needs plans, SQL, p95, bytes and unchanged detail, history and access. |
| M24 P1 | 5 | DATA-03 | confirmed | **SLA drift** — F/services/api/events.ts:40-44,76-79, S/sla_service.py:64-101, S/quality_event_service.py:398-399 | Frontend invents a 48-hour missing deadline and recomputes status. Four service tests fail, including constructor and threshold discrepancies. | G3 needs an owner-approved clock and unknown, paused, closed and boundary cases. Helper assertions cannot settle policy. |
| M25 P1 | 6 | A17, AI-01 | confirmed | **SOP retrieval cost** — S/rag_service.py:75-129,253-320,410-497, R/rag.py:81-126 | Request-time table checks, synchronous parsing, inline embeddings and all scoped rows ranked in Python. Local sample is one labeled query. | G4 needs bounded extraction, repeated corpus tests, RSS, ranking and citation quality, indexing recovery and real approved cost evidence. |
| M26 P1 | 6 | AI-02 | confirmed | **SOP provenance** — S/rag_service.py:295-338,399-407 | Archival may fail without preventing indexing. Document-level model metadata can reflect only the last batch. Deletion is best effort. | G4 needs archive and delete failure, mixed model, reindex, orphan, version and citation tests. |
| M27 P1 | 6 | A18, REL-03 | confirmed | **Buffered exports** — S/reporting_service.py:143-158,223-258,301-323, R/reports.py:130-134 | Rows and CSV bytes are accumulated before streaming. Untrusted text reaches the spreadsheet consumer. | G4 needs bounded RSS under concurrent traffic, exact authorized counts, inert formula text, JSON fidelity, expiry and interrupted export tests. |
| M28 P1 | 6 | A24, AI-01, AI-02, REL-02 | confirmed | **AI admission** — S/ai_capability_service.py:97-112, S/rag_service.py:216-244 | Counting earlier invocations does not reserve remaining capacity. One mock classification and local retrieval establish no provider cost or privacy guarantees. | G4 needs concurrent cap checks, fallback, minimization, grounded suggestions, human review and billing reconciliation. |
| M29 P2 | 7 | A20, PERF-01, UI-01 | confirmed | **Web startup** — F/App.tsx:9-23, frontend/vite.config.ts:25-33, F/context/QEMSContext.tsx:162-196, F/components/common/StatusBar.tsx:54 | Eager imports, recurring fetches and a measured 384,285-byte chart preload. User traffic is unknown. | G5 needs cold and warm vitals, render cost, request rates, role journeys and deep-link parity on fixed profiles. |
| M30 P2 | 7 | A23, UI-01, UI-02 | confirmed | **UI maintainability** — F/context/QEMSContext.tsx:25-72,443-465, F/components/events/ErrorDetailWorkspace.tsx:1, frontend/package.json:7-17 | Broad context and large workspaces. The lint command checks types. The only tracked frontend test script covers helpers. | G5 needs component, contract, real lint, role-based browser and render regression checks. |
| M31 P2 | 7 | A22, UI-01 | confirmed | **Accessible overlays** — F/components/entry/NewErrorModal.tsx:531-565, F/components/common/CommandPalette.tsx:148-170, frontend/electron/main.ts:9-14 | Inspected overlays lack explicit dialog semantics. Autofocus does not establish containment or restoration. Runtime accessibility unverified. | G5 needs keyboard, screen reader, focus return, zoom, contrast, smaller layout and shortcut checks. |
| M32 P1 / P0 if unsafe desktop shipped | 2B | A10, DESK-01 | confirmed | **Desktop trust** — frontend/electron/main.ts:9-46,75-150, frontend/electron/preload.ts:3-27, frontend/electron/auth.ts:20-55 | Sandbox and context isolation exist. Privileged handlers have no visible sender validation and session storage can fall back to plaintext. Shipping status unknown. | G5 needs IPC and navigation boundaries, encryption, sign-in and signed clean Windows install, upgrade and rollback evidence. |
| M33 P1 | 0, 2A, 4, 6, 8 | A24, PERF-02, REL-01, AI-01 | partial | **Measurement and operations** — api/middleware/__init__.py:23-43, core/logging.py:20-35, core/scheduler.py:169-181 | Correlation and timing exist. Phase 0 added isolated SQL, response, CPU, RSS, acquisition, queue and mock call observations. No deployed usage, alert or billing evidence. | G4 and G6 need distributions, sustained load, queue health, alert ownership, fault drills, privacy controls and spend reconciliation. |
| M34 P1 | 0, 8, 9 | A24, OPS-02, OPS-01 | blocked | **Recovery and continuity** — render.yaml:1-16, backend/alembic/env.py:41-59, models/integration.py:6-16 | Prior-schema marker survived the synthetic upgrade. This is not a backup restore. No authorized retention, PITR, artifact recovery, cost or production revision evidence. | G6 needs approved backups and timed isolated recovery across data, objects, checksums, jobs, audit and prior compatible app. |
| M35 P2 | 8 | A25, UI-02, OPS-01 | confirmed | **Documentation and claims** — README.md:35,39,53,73,93, frontend/vite.config.ts:6-13 | Token-saving and blind-review claims exceed the available evidence. Python prerequisites differ and install guidance is mutable. Normal Vite build worked. | G2 and G6 require reproduced clean CI and Windows instructions, accurate release and operational runbooks and measured claims. |

## Source closure index

Earlier IDs refer to the 23 findings at bec29420 and A IDs to the 25 findings at 22fc4932. The 48 IDs span 76 source-to-master relationships. Only A01 has met its local Phase 1A criteria. Operational verification is pending. Every linked row and its roadmap acceptance criterion must be satisfied before source closure. Original severity is distinct from release priority.

| Original ID | Original severity | All required masters |
|---|---|---|
| A01 | Critical | M01 |
| A02 | Critical | M02 |
| A03 | High | M03, M04 |
| A04 | High | M05, M21 |
| A05 | High | M06 |
| A06 | High | M09 |
| A07 | High | M14 |
| A08 | High | M17, M18 |
| A09 | High | M07 |
| A10 | High | M32 |
| A11 | High | M10 |
| A12 | High | M12 |
| A13 | High | M11 |
| A14 | Medium | M22 |
| A15 | Medium | M15 |
| A16 | Medium | M16 |
| A17 | Medium | M18, M25 |
| A18 | Medium | M27 |
| A19 | Medium | M19, M20 |
| A20 | Medium | M29 |
| A21 | Medium | M08 |
| A22 | Medium | M31 |
| A23 | Medium | M13, M30 |
| A24 | Medium | M28, M33, M34 |
| A25 | Low | M35 |
| AI-01 | P1 | M18, M25, M28, M33 |
| AI-02 | P1 | M26, M28 |
| DATA-01 | P1 | M22 |
| DATA-02 | P1 | M23 |
| DATA-03 | P1 | M24 |
| DESK-01 | P1 | M32 |
| INT-01 | P0 | M14 |
| INT-02 | P0 | M15 |
| INT-03 | P1 | M16, M17 |
| OPS-01 | P1 | M09, M10, M13, M34, M35 |
| OPS-02 | P1 | M21, M34 |
| PERF-01 | P1 | M29 |
| PERF-02 | P1 | M20, M33 |
| REL-01 | P1 | M19, M33 |
| REL-02 | P1 | M11, M12, M20, M28 |
| REL-03 | P1 | M18, M27 |
| SEC-01 | P0 | M02 |
| SEC-02 | P0 | M03 |
| SEC-03 | P0 | M04 |
| SEC-04 | P0 | M05 |
| SEC-05 | P0 | M08 |
| UI-01 | P2 | M29, M30, M31 |
| UI-02 | P2 | M13, M30, M35 |

## Additional observations needing review

- M02 and M09. `R/admin_sla.py:37-65,77` and `R/admin_taxonomy.py:51-60,70,89,108` use current-user dependencies and tenant-bound writes. No grant-specific dependency is visible on those routes. Confirm intended administrative capability and include them in G1. No live request or new grant policy.
- M04. The registration handler repeats a separate decode path. Include it when verifying provider claims. The earlier audit's issuer caveat agrees with the inspected call sites.
- M22. The search service receives the first 100 events before ranking. The shortfall reproduced separately from the frontend and from the cursor gap.
- M13, M20, M21 and M24. The failed baseline checks are tracked in BASELINE.md. A different denial code does not establish unauthorized data access. Reconcile the contract before changing code or tests.
