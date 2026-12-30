# Phase 1B.2 · identity and token verification

**Partial local checkpoint.** Base cd6a2a694ca04b0f789d6b2baaf49219abc30582 on optimization/probare-production. M03 (A03, SEC-02) and M04 (A03, SEC-03) remain P0 pending independent review, real mapping adjudication and approved web and desktop staging contracts. No deployment, real provider, live data or configuration was accessed. No M05–M08 closure.

## Reconciliation and plan

Phase 1A preserved the bounded project-role grant. Phase 1B.1 already removed automatic enrollment, email linkage, hard-coded promotion, read-time regeneration and the second registration decode. It still selected Clerk keys from an issuer without validating iss, accepted missing exp and any origin, and trusted provider/subject alone. Entra used a conditional v1 issuer with v2 keys. At this base the earlier warning about missing Clerk issuer checks was correct. Reproduce first, verify provider-specific signed tokens, add reviewed issuer-bound records, preserve historical rows, enforce disabled state, exercise the mounted clients and replay the earlier suites.

The initial four signed Clerk cases ran against the archived base with the new test file and stubbed PyJWKClient before replacement. Wrong issuer, absent expiry, wrong party and unreviewed legacy mapping each returned 200. The preliminary regression ran 99 passes and four call failures in 59.841 s. The final tests stub the async document boundary and exercise actual key parsing. All four now deny (401, 401, 401, 403). The base switch in the final runner is reserved for exact full-suite comparison.

## Provider contract

[Clerk session claims](https://clerk.com/docs/guides/sessions/session-tokens), [manual verification](https://clerk.com/docs/guides/sessions/manual-jwt-verification) and [redirect props](https://clerk.com/docs/guides/development/customize-redirect-urls) informed services/tokens.py:39–177 and the client checks. [Microsoft claim reference](https://learn.microsoft.com/en-us/entra/identity-platform/access-token-claims-reference), [access token validation](https://learn.microsoft.com/en-us/entra/identity-platform/access-tokens) and [key rotation](https://learn.microsoft.com/en-us/entra/identity-platform/signing-key-rollover) inform directory-specific discovery. These are conservative local profiles. Exact production claims and redirect registration are unverified.

- AUTH_PROVIDER selects clerk or entra. Unknown configuration fails closed. Development requires the explicit development provider, development or testing environment, dev_ prefix and enabled user. Both /auth/me and the compatibility Clerk /auth/register acknowledgement use the same authentication dependency. No registration write. No new HTTP paths, 99 method/path pairs unchanged. See [route obligations](M02_ROUTES.md).
- Require an RS256 signature from a configured key source, JWT header, kid, exact issuer, subject and integer exp, iat and nbf with 15 seconds of skew. Reject invalid ordering. Keys are cached per contract for one hour with serialized refresh, five-second retry cooldown (new keys may need a retry), three-second HTTP timeouts, five-second total fetch deadline, 256 KiB limit, no redirects or environment proxy. Expired keys cannot authorize during an outage. Invalid credentials return 401, approval holds 403, unavailable configuration or key source 503. No payload or exception is included.
- Clerk uses explicit CLERK_ISSUER_URL (HTTPS origin without trailing slash) and CLERK_AUTHORIZED_PARTIES (JSON array of exact browser origins). Require session v2, user and session identifiers, active status if present, no impersonation. Require azp even though the provider can omit it. The existing client gets the default session token. With no CLERK_AUDIENCE only absent aud is accepted. Set it for a single explicit audience. Missing azp, old token versions and custom templates need staging review.
- Electron serves a random IPv4 loopback port. CLERK_ALLOW_ELECTRON_LOOPBACK defaults false. Opt-in accepts only literal http://127.0.0.1 with a port from 1024 through 65535. This proves a signed origin claim, not desktop binary ownership. Another local process may use that origin class. Keep it off until desktop origin trust, Clerk settings and CORS are approved. No broad localhost, opaque origin or wildcard fallback.
- Entra requires MICROSOFT_TENANT_ID as one directory GUID, ENTRA_TOKEN_VERSION of 1.0 or 2.0, ENTRA_API_AUDIENCE (API GUID, or explicit resource URI for v1), ENTRA_AUTHORIZED_CLIENTS (JSON GUID list), and a dedicated ENTRA_API_SCOPE. Do not reuse a Graph client identifier as assumed API audience. Require tid and ver, appid for v1 or azp for v2 and exact delegated scope in scp. No ID token or application-only login. Use the corresponding tenant-specific OpenID metadata and exact issuer, HTTPS Microsoft login host for JWKS and key issuer checks where supplied. No common-directory authority. The frontend uses Clerk. Entra is exercised as a backend contract.

## Operator runbook and compatibility gate

Alembic k1f2a3b4c5d6 expands j0e1f2a3b4c5 with users.disabled, identity_bindings and identity_reviews. It leaves all legacy rows and assignments intact. It creates zero trusted mappings. **Do not switch traffic after migration alone. All historical accounts, including administrators, are held until reviewed.** Existing Clerk rows lack issuer provenance. Tenant.entra_tenant_id and User.entra_id_sub identify legacy Entra candidates, but old sign-in did not establish exact audience/version provenance. Never infer a link from matching email, names, token roles or a default organization.

1. Before any approved rollout, inventory each active user, tenant, existing roles, conflicting links and intended issuer from separately authorized records. Obtain provider ownership proof for the exact issuer and subject and independent proof of control over the intended local account. Require separate owner review for disputes and privileged accounts. Record the decision in a restricted case system. Pass only an opaque case reference. Never paste tokens, contacts or evidence into logs. Freeze legacy writers during reconciliation.
2. Use a named, audited operator database session in a protected maintenance process. Restrict the runtime role to reading bindings and deny changes to reviews, account disable state and bindings. This separation requires deployment verification. services/identity.py:40–130 exposes transaction helpers only. No public operator endpoint exists. The helper records PostgreSQL session_user and the case reference. It trusts the operator's external adjudication and cannot validate a ticket system. Use one transaction per approved operation, abort on any exception. Example with placeholders supplied in memory by the approved maintenance process.

```python
from app.services.identity import review, enroll

async with operator_sessions.begin() as db:
    await review(db, tenant_id=approved_tenant, user_id=existing_user,
                 operation="bind", issuer=approved_issuer, subject=verified_subject,
                 ticket=case_reference)
```

3. bind rejects duplicate or conflicting historical candidates. Hold those cases. Only after documented adjudication use reconcile with the same arguments and the independently established winner. No operation transfers an existing binding. One provider/issuer/subject and one provider/user are enforced in PostgreSQL. A changed subject or issuer for an already bound provider needs reviewed migration before switching. A new account uses enroll with tenant_id, stable new user_id, verified name and normalized email, issuer, subject and ticket. Exact replay returns the existing binding. Email collisions deny. Enrollment grants zero roles. Only a separate authorized M01 grant gives project membership. Existing trusted tenant administrators retain the M02 new-project bootstrap. No initial tenant superuser is created.
4. Use revoke or restore on an exact binding. For account-wide disable or enable use review with tenant_id, user_id, ticket and operation. Re-enable and restore require a newly issued token after the change. Revoke the upstream session separately when required. Offline JWT verification cannot detect immediate provider logout. A reviewed binding alone may access an empty session after the last project is removed. Existing M02 project and tenant checks remain authoritative. Disabled accounts are excluded from the scoped policy, project roster and grant target checks.
5. Verify a recovery administrator for each intended tenant, reviewed account coverage and positive and negative provider sign-in in approved staging before switching. Preserve an independent operator channel. No automatic startup migration or destructive downgrade. Keep the expanded tables and audit data. Hold traffic or use a compatible corrective patch that respects disable and revocation. Never fall back to the unverified legacy lookup.

## Reproduction

Windows x64, CPython 3.12.6, PyJWT 2.15.1, cryptography 51.0.1, HTTPX 0.29.0, Alembic 1.20.1. Clean offline environment and compatibility check took 12.660 s for 71 pinned packages. Use the process-local environment and cache guards in TEST_PLAN.md from the worktree root. Each job uses independent ephemeral PostgreSQL 16.16 and Redis 7.4.11 with loopback ownership, destination, effective engine, mock service and socket guards. Only generated keys, synthetic records and stubbed discovery were used. No staging or provider requests.

```powershell
uv --no-config venv --offline --python 3.12 .venv/phase1b-identity
uv --no-config pip install --offline --python .venv/phase1b-identity/Scripts/python.exe --only-binary :all: -r engineering/production/windows-test-versions.txt
uv --no-config pip check --offline --python .venv/phase1b-identity/Scripts/python.exe
$py = '.venv/phase1b-identity/Scripts/python.exe'
& $py -I engineering/production/phase1b.py --identity suite --base
& $py -I engineering/production/phase1b.py --identity fresh
& $py -I engineering/production/phase1b.py --identity prior
& $py -I engineering/production/phase1b.py --identity regression
& $py -I engineering/production/phase1b.py --identity suite
```

Use --identity for the new head. The earlier mode retains the 1A reference for its historical checkpoint. Fresh migration passed in 6.621 s. Prior upgrade passed in 16.085 s, preserving the tenant marker, two colliding historical identities, a distinct Clerk row and the Entra mapping. Head and parent asserted. No new grant or trusted binding came from migration. The first full integration run found an ImportError in test_jwt_security after replacing the old Entra class. The test now uses the configured provider factory and checks HTTPException status 401 for both malformed and forged HS256 tokens instead of matching exception text. No other original test was edited.

## Backend results

- Pinned 1B.1 suite, 158 Python files, 201 passed and 11 failed in 93.246 s. Current suite, 162 files compiled, 243 passed and 11 failed in 69.967 s. Both exited 1 with zero skips. Current API 178/4, services 17/4, integration 3/3, unit 45/0.
- Targeted regression passed 142/142 in 69.198 s. This includes the 98 M01/M02 cases, original identity spoofing and JWT verification cases and 42 new cases in tests/api/test_identity.py. Recovered administrator bootstrap, same-email distinct subject, reviewed conflicts, concurrent enrollment, competing approvals, rollback on invalid audit case, disabled and revoked accounts, last-member removal, wrong directory and signed claim variants were exercised. The key test manually advances the cache cooldown and expiry and injects a timeout. Transport deadlines were inspected, not measured against a provider.
- Both full runs produced SHA-256 f73106022bd2ebe9831287f281dacebf9937ccd6bdac238432e37f7218c99e08 over sorted original node ID, phase and outcome tuples for 212 original cases. The runner excludes only the new file from this digest. No added failures. Each failure below occurred in the call phase on both runs.

| Exact original node | Result on both runs |
|---|---|
| `tests/api/test_evidence_auth.py::test_evidence_audit_history_preserved` | AssertionError line 113. HTTP 201/204, SOFT_DELETE instead of DELETE. |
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

## Client checks

Fresh tracked frontend archive at cd6a2a69 excluding dotenv, overlaid the four changed frontend sources. Applied TEST_PLAN.md environment allowlist with tempRoot .venv/phase1b-id1, offline cache only, invalid synthetic Clerk key and loopback API. Node 22.20.0 and npm 10.9.3.

```powershell
git archive -o "$tempRoot/web.zip" cd6a2a694ca04b0f789d6b2baaf49219abc30582 -- frontend ':!frontend/.env*'
Expand-Archive -LiteralPath "$tempRoot/web.zip" -DestinationPath $tempRoot
foreach ($file in @('frontend/src/components/auth/Register.tsx','frontend/src/context/QEMSContext.tsx','frontend/src/services/api/auth.ts','frontend/src/services/api/client.ts')) {
    Copy-Item -LiteralPath $file -Destination "$tempRoot/$file"
}
Set-Location "$tempRoot/frontend"
npm.cmd ci --offline --no-audit --no-fund
npm.cmd run lint
npm.cmd test
npm.cmd run build
npm.cmd run build:electron
node ../../../engineering/production/ai_browser.cjs
```

607 packages in 23.660 s, typecheck 10.427 s, 37 helpers passed in 1.483 s (count reconfirmed in 1.497 s), Vite 34.948 s and Electron 1.458 s. Isolated Chrome passed in 2.608 s with inert Axios and stub Clerk components. Verified login and signup link props, signup return to root, signup approval notice, denied then successful /me retry without registration, four AI journeys and roster grant/switch. No actual provider redirect, installed Electron sign-in, private cache isolation or session-switch assurance. M08 remains separate.

## Independent verification before scoped checkpoint commit (2026-12-30)

The orchestrator reviewed the additive migration, issuer-bound validation, operator review and real client changes. Independent guarded runs passed empty-to-head (5.855 s), previous-schema-to-head with synthetic historical identity preservation (6.980 s), and compiled all 162 backend Python files. Full pinned 1B.1 reference: 201 passed, 11 failures (67.811 s); current 1B.2: 243 passed, same 11 failures (71.161 s). Original-case digest matched exactly, including IDs, phases and outcomes, and all listed failure diagnostics matched. All four changed frontend sources matched the test snapshot by SHA-256; independent 37/37 helpers, typecheck, web build, Electron bundle and inert Chrome account/redirect/AI/roster scenarios passed. The local checkpoint is verified, not the live cutover. Clerk desktop loopback remains opt-in and staging validation is still required; actual Entra clients, claims and cross-application account mappings are not established. Existing records are retained, but no historical binding is presumed trustworthy: prohibit deployment until reviewed mappings, admin recovery, provider configuration, restricted operator privileges and staging sign-in are verified. No external or production access.
