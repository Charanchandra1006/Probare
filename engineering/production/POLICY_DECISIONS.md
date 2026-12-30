# Decisions required from the Probare owner

**Open entries remain subject to the specific Phase 1A and 1B.1 local decisions recorded below.** Please record the decision, approver, effective date, evidence and review date for each item. Supply only sanitized facts. Keep credentials, live identities, raw logs, records and private configuration out of this repository. Absence of a decision grants no access.

## Urgent release hold

1. **Service owner and security, M01–M04.** Which exact backend, web and desktop revisions are deployed? Provide a read-only build identifier or image digest mapped to a commit, migration revision, relevant feature status, authentication mode and exposure of the membership-write surface. Approve any separate, restricted historical review. No probing the public service.
2. **Owner and operations, M01–M02.** If affected or uncertain, decide whether to authorize a narrow temporary block of role mutations and restrict privileged workflows that rely on mixed project roles. Preserve existing assignments and authoritative history. Name the emergency contact, audited recovery path, verification window and rollback owner. A blocked route can interrupt onboarding. Maintain denial during rollback. No production action was taken.
3. **Identity and product, M01–M03.** Which actors may assign, revoke or change each role in which tenant and target project? May a QA Manager grant any roles, and what is the ceiling? Is an administrator tenant-wide, project-only or explicitly delegated? Define self-change, last-admin retention, transfers, placeholder identity creation or matching, invitation acceptance, first administrator bootstrap, break-glass recovery, required audit values and notifications. Until agreed, no positive grant matrix is assumed.
4. **Desktop owner, M32.** Is an affected client distributed? Which builds and release channels? If shipped, decide on a distribution hold and supported rollback ahead of wider rollout.

## Product, privacy and identity

| Decision | Owner response requested | Relevant masters |
|---|---|---|
| Organizational boundary | Internal single company or multi-tenant SaaS? Map organizations, tenants, projects, teams, shared identities and independent administration. | M01–M05 |
| Permission matrix | For Frontline Employee, QA Auditor, QA Manager, Quality Governance and System Administrator, specify allowed tenant, project, team, process, own/assigned/other record, attachment, messaging, exports, audit, SOP, AI, sync, administration and background actions. Include cross-project membership, no membership, former members, list vs detail and inaccessible-object 403/404 semantics. | M01–M08, M17–M21, M25–M28 |
| Authentication | Specify enabled Clerk and Entra tenants, issuer/subject binding, supported token types, accepted parties, audience when applicable, mandatory claims, expiry/skew, key refresh, outage behavior and web/desktop redirect allowlists. How may accounts be linked, recovered and unlinked? Define invitation, disabled, terminated and revoked handling, session/cache revocation latency and audit. | M03, M04, M08, M32 |
| Calibration | Who creates sessions, adds participants, submits scores, sees peer notes and when? Define blind reveal, quorum, consensus, variance, facilitator overrides, edits, deletion and audit. | M06 |
| Reports and audit | Which rows, templates, historical files, scheduled recipients, actor fields, old/new values and privileged exports are permitted? Define reauthorization, actor redaction, immutable retention, controlled access, CSV spreadsheet behavior, machine-readable JSON expectations and signed URL expiry. | M05, M18, M21, M27 |
| Evidence, SOP and AI | Set file/type/size, quarantine, scanning, checksum, legal hold, archival, deletion, version approval, restoration and orphan cleanup policy. Which text and fields may go to AI, under what consent, regional boundary, provider retention, per-project budget and human review? Define log redaction and audit retention. | M11, M21, M25–M28, M34 |

## Compatibility and workflow

| Decision | Owner response requested | Relevant masters |
|---|---|---|
| Workflow and SLA | Authoritative state transitions, decision authority, CAPA, reopen and effectiveness rules. Set clock start, time zone, working calendars, holidays, stage and severity precedence, pause/resume, warning and breach boundaries, missing values, closed behavior, notification deadlines and escalation recipients. | M14, M17–M19, M24 |
| IDs and versioning | Global, tenant or project uniqueness for QE, PRJ and CAL? Permitted gaps, legacy and null codes, offline allocation. Which clients may omit expected_version, on which operations and until which date? Define conflicts, offline reconciliation and audit expectations. | M14–M16, M32 |
| Idempotency and jobs | Choose actor, tenant, project and operation scope, TTL, in-progress response, payload mismatch, replay after revocation, retry windows and delivery deduplication. Name owners for pending, dead-letter and reconciliation queues. | M16–M19 |
| Data and UX | Approve server filter semantics, pagination order and tie breaking, unknown SLA display, aggregate definitions, date boundaries, accepted freshness, desktop minimum size, supported browsers, assistive technologies and older clients. | M08, M22–M24, M29–M32 |
| Desktop operations | Define offline entitlement, data retention and encryption requirements, OS encryption failure, trusted origins, file/clipboard and bridge behavior, sign-out cleanup, supported Windows versions, installer signing, update source, staged rollback and device recovery. | M04, M08, M32 |

## Operational approvals

- [ ] **Providers and availability, M07, M09–M12, M18–M20, M25–M28.** Confirm which of Graph/Teams, Resend, SMTP, object storage, Redis and Gemini are enabled, optional, disabled or required. Specify notification verification, subscription ownership, replay, retries, graceful degradation, readiness criteria, trusted ingress, origins, proxy chain, size and rate limits. Approve any sandbox provider tests separately.
- [ ] **Capacity and cost, M20, M22, M25, M27–M29, M33.** Does 1,000 mean registered, daily active or simultaneous? Provide peak users, active tabs, regional traffic, request mix, expected event/history volume, upload and report sizes, SOP counts, growth, host tiers, replicas, connection ceilings, Redis memory/eviction and monthly compute, storage, egress and provider budgets. Confirm proposed staging load and stop thresholds.
- [ ] **Continuity, M21, M33–M35.** Approve availability, RPO and RTO by capability, backup frequency, PITR, encryption and retention, private object versions, restore targets, evidence and audit reconciliation, alert owners, incident communication and restore drill scope. Provide sanitized backup success and last restore timing only.
- [ ] **Release authority, M09–M13, M32–M35.** Name migration and runtime role owners, exact release artifact, compatible previous version, staging environment with egress isolation, change window, rollback triggers and signoff. Approve any provider, infrastructure, budget, schema cutover, packaging, pilot, monitoring, load or fault activity separately. Record any accepted residual risk with rationale, compensating control, owner, expiry and follow-up.

There is no approval for a new production action, merge, commit or next prompt in this packet. See [test gates](TEST_PLAN.md) for the evidence needed before review.

## Owner decision: narrow local Phase 1A (2026-12-30)

Charan approved a baseline evidence checkpoint and the strict Phase 1A grant policy. Only an existing System Administrator of the exact target project may assign non-admin roles to an existing user in the same tenant; deny self-changes, unknown users, placeholders and admin grants. Do not infer any wider management authority. The prior baseline failures remain recorded; all other decisions, production containment, deployment and release authority remain open. No live operations are authorized.

## Delegated local decision: 1B.1 scoped authority (2026-12-30)

Charan delegated routine technical decisions and requested independent verification, conservative local implementation and logical commits. Exact project membership supplies project authority; independent same-tenant persisted administrator binding supplies only expressly listed tenant actions. No project role expands authority to another project. An expressly authorized tenant administrator creating a brand-new project may atomically establish the initial administrator membership for that project only with an attributable audit; never grant or bootstrap authority for existing projects through this route. The approved M01 role-mutation ceiling remains unchanged. Ambiguous legacy memberships and tenant-level team/process data-scope rules do not enlarge project permissions; review scope provenance and restore only explicit approved mappings. See PHASE_1B_1.md for detailed matrix, scope and pending rollout obligations. Other identity and recovery decisions, external provider configuration, real record reconciliation and production operations are not implicitly approved.

## Delegated local decision: 1B.2 identity and token trust (2026-12-30)

Select one explicit provider contract at a time, require configured issuer, authorized party, time claims, signature and appropriate audience or delegated API scope. Only reviewed provider/issuer/subject bindings may authenticate an enabled user; no email or token-role linkage, auto-tenant, auto-membership or auto-admin. New enrollment and recovery are audited operator-reviewed transactions, without grants; preserve and reconcile historical records non-destructively. Missing or unapproved config and ambiguous identity deny. Before production cutover, independently verify active account coverage, recovering administrators, supported web/desktop token contracts and exact restricted maintenance/runtime privileges. This local policy does not authorize provider or production configuration, account linking against real data or deployment.
