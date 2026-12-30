# Tracked inventory at 22fc4932

Static route and file inventory. See [baseline](BASELINE.md) for current behavior and [ledger](FINDINGS.md) for test gaps. Paths relative to repository root unless shortened below.

## Source and tests

- frontend/src (58) App.tsx, components/admin/Administration.tsx, components/ai/AiAssistantDrawer.tsx, components/analytics/QualityIntelligence.tsx, components/auth/AuthLayout.tsx, components/auth/Login.tsx, components/auth/Register.tsx, components/calibration/CalibrationCenter.tsx, components/capa/CorrectiveActionsHub.tsx, components/common/CommandPalette.tsx, components/common/ErrorBoundary.tsx, components/common/Header.tsx, components/common/SLATimer.tsx, components/common/Sidebar.tsx, components/common/StatusBadge.tsx, components/common/StatusBar.tsx, components/common/ToastContainer.tsx, components/dashboard/CommandCenter.tsx, components/disputes/DisputeCenter.tsx, components/entry/NewErrorModal.tsx, components/events/ErrorDetailWorkspace.tsx, components/events/EventCommunication.tsx, components/events/QualityEventsTable.tsx, components/evidence/EvidenceGallery.tsx, components/rag/SopAdvisorHub.tsx, components/rca/RootCauseHub.tsx, components/reports/ReportsAudits.tsx, components/work/MyWork.tsx, context/QEMSContext.tsx, hooks/useRoleNavigation.ts, hooks/useStateMachine.ts, index.css, main.tsx, services/api/admin.ts, services/api/ai.ts, services/api/audit.ts, services/api/auth.ts, services/api/bulk.ts, services/api/calibrations.ts, services/api/client.ts, services/api/communications.ts, services/api/events.ts, services/api/evidence.ts, services/api/index.ts, services/api/notifications.ts, services/api/projects.ts, services/api/rag.ts, services/api/rebuttals.ts, services/api/reports.ts, services/api/workflows.ts, services/eventFilters.ts, services/securityService.ts, services/slaService.ts, services/validationService.ts, services/workflowEngine.ts, types/clerk.d.ts, types/index.ts, vite-env.d.ts
- frontend/electron (5) auth.ts, database.ts, main.ts, preload.ts, types.ts
- backend/app/api/v1/routers (25) __init__.py, admin.py, admin_ai.py, admin_sla.py, admin_taxonomy.py, ai.py, ai_insights.py, audit.py, auth.py, bulk.py, calibrations.py, capa.py, communications.py, config.py, effectiveness.py, evidence.py, microsoft_integrations.py, notifications.py, projects.py, quality_events.py, rag.py, rca.py, rebuttals.py, reports.py, sync.py
- backend/app/services (19) __init__.py, ai_capability_service.py, ai_service.py, audit_service.py, auth_service.py, bulk_service.py, communication_service.py, email_service.py, evidence_service.py, microsoft_subscription_service.py, nl_search_service.py, notification_service.py, outbox_service.py, quality_event_service.py, rag_service.py, reporting_service.py, sla_service.py, timeline_service.py, workflow_service.py
- backend/app/repositories (8) ai_repository.py, audit_repository.py, base.py, evidence_repository.py, outbox_repository.py, quality_event_repository.py, timeline_repository.py, workflow_repositories.py
- backend/app/models (8) __init__.py, base.py, calibration.py, core.py, integration.py, meta.py, quality.py, rag.py
- backend/app/workers (3) inbox_worker.py, outbox_worker.py, sla_worker.py
- backend/app/integrations (11) ai/gemini_provider.py, ai/mock_provider.py, ai/provider.py, microsoft/__init__.py, microsoft/graph_api_provider.py, microsoft/mock_graph_provider.py, microsoft/ms_graph_adapter.py, storage/adapter.py, storage/factory.py, storage/minio_adapter.py, storage/supabase_adapter.py
- backend/alembic/versions (22) 0c3e26e4ebe1_phase_5_models_update.py, 0e8ca6dc4921_add_taxonomy_config_to_project.py, 14ef95dc8611_initial_schema_phase_1.py, 4947705df422_add_sla_status_to_quality_events.py, 4a189e9883de_add_request_hash_to_idempotency.py, 76d0fb0a6df8_add_checksum_to_evidence.py, 8218b5c512da_phase_4_ai_and_evidence_models.py, a1b2c3d4e5f6_phase_c_sla_escalation.py, b2c3d4e5f6a7_phase_d_evidence.py, bd2bf9cd4743_add_useridentities.py, c0fcc7fd4106_add_entra_tenant_id_to_tenant.py, c3d4e5f6a7b8_phase_d_notifications.py, d4e5f6a7b8c9_ai_invocation_log.py, d9f1b2c3a4e5_phase_a_sync_history_logs.py, e5f6a7b8c9d0_phase_f_bulk_reporting.py, e8c9d0f1a2b3_phase_b_decision_reopen.py, f6a7b8c9d0e1_phase_g_indexes.py, f9e8d7c6b5a4_phase_b_data_scope_rule.py, g7b8c9d0e1f2_sync_missing_columns.py, h8c9d0e1f2a3_add_project_code_and_description.py, i9d0e1f2a3b4_add_calibration_session_code.py, j0e1f2a3b4c5_add_rag_sop_tables.py
- backend/tests (35) api/test_ai_architecture.py, api/test_ai_hardening.py, api/test_auth_api.py, api/test_communications.py, api/test_evidence_api.py, api/test_evidence_auth.py, api/test_evidence_consistency.py, api/test_evidence_security.py, api/test_ms_webhooks.py, api/test_quality_event_api.py, api/test_role_workspaces.py, api/test_security_matrix.py, api/test_security_verification.py, api/test_sync_engine.py, conftest.py, services/test_quality_event_service.py, services/test_sla_service.py, services/test_transaction_rollback.py, services/test_workflow_service.py, test_database.py, test_health.py, unit/test_calibrations_helpers.py, unit/test_config.py, unit/test_ms_graph.py, unit/test_nl_search.py, unit/test_notifications_and_email.py, unit/test_outbox_worker.py, unit/test_projects_helpers.py, unit/test_rag_service.py, unit/test_reports_and_audit.py, unit/test_roles.py, unit/test_section1_fixes.py, unit/test_sla_worker.py, unit/test_supabase_storage.py, unit/test_traffic_and_resilience.py
- frontend/tests (1) production-readiness.test.ts
- docs (7) BACKEND_IMPLEMENTATION_PLAN.md, DATA_MODEL_MAP.md, FRONTEND_MAP.md, INTEGRATION_MAP.md, SYSTEM_DOCUMENTATION.md, UI_TO_API_MAPPING.md, WORKFLOW_MAP.md

## API dependencies and callers

Start with backend/app/main.py and api/v1/api.py. Paths below follow /api/v1. Router files are relative to backend/app/api/v1/routers. Client line references are relative to frontend/src/services/api unless specified. Matched on HTTP method and normalized path template, ignoring parameter names, query string and final slash. These are static call sites, with no claim that a screen reaches the code or that schemas match.

The dependency column shows direct declarations and selected checks inside the route. User means get_current_user. Project means require_project_access, which calls get_current_user. Projects indicates a reference to accessible_projects in the body. This can be a list or first-project selection, including in ai.py. It does not establish a membership check. Uppercase permission names are require_permissions arguments. Roles denotes a role reference and may only affect presentation. A dash means no direct match in this scan. Follow each route into its service before drawing conclusions about access. Services list direct imports in the file, including supporting services. Some handlers use SQLAlchemy directly.

Unversioned GET /health, /health/live and /health/ready are registered by main.py. StatusBar.tsx:28 calls /health. The FastAPI schema path is configured separately.

### auth.py (registry line 21)

Service and repository modules include auth_service.

| Method and path | Line | Dependencies and direct checks | Client |
|---|---:|---|---|
| GET /auth/me | 7 | User | auth.ts:18, auth.ts:28, client.ts:24 |
| POST /auth/register | 26 | - | auth.ts:27 |

### admin.py (registry line 22)

Service and repository modules include email_service.

| Method and path | Line | Dependencies and direct checks | Client |
|---|---:|---|---|
| GET /admin/users | 28 | User, MANAGE_USERS | admin.ts:11 |
| POST /admin/users/roles | 44 | User | admin.ts:16 |
| POST /admin/test-email | 107 | User, MANAGE_USERS | - |

### projects.py (registry line 23)

No direct service or repository import. Check handler and dependencies.

| Method and path | Line | Dependencies and direct checks | Client |
|---|---:|---|---|
| GET /projects | 123 | User, Projects | projects.ts:47 |
| POST /projects | 141 | User, Roles | projects.ts:56 |
| PATCH /projects/{project_id} | 187 | User, Roles | projects.ts:61 |
| GET /projects/{project_id}/taxonomy | 224 | User, Projects | projects.ts:66 |
| GET /projects/{project_id}/users | 252 | User, Projects | projects.ts:71 |
| DELETE /projects/{project_id} | 279 | User, Roles | projects.ts:76 |

### quality_events.py (registry line 24)

Service and repository modules include audit_service, nl_search_service, notification_service, outbox_service, quality_event_service, timeline_service, workflow_service.

| Method and path | Line | Dependencies and direct checks | Client |
|---|---:|---|---|
| POST /projects/{project_id}/quality-events | 37 | Project, CREATE_QUALITY_EVENT, Limiter | events.ts:127 |
| GET /projects/{project_id}/quality-events | 172 | Project, VIEW_QUALITY_EVENT | events.ts:93 |
| POST /projects/{project_id}/quality-events/nl-search | 234 | Project, VIEW_QUALITY_EVENT | events.ts:166 |
| GET /projects/{project_id}/quality-events/{event_id} | 317 | Project, VIEW_QUALITY_EVENT | events.ts:102 |
| PATCH /projects/{project_id}/quality-events/{event_id} | 344 | Project, EDIT_QUALITY_EVENT, Limiter | events.ts:150 |
| POST /projects/{project_id}/quality-events/{event_id}/transitions | 423 | Project, Limiter | events.ts:156 |

### evidence.py (registry line 25)

Service and repository modules include audit_service, evidence_repository, evidence_service, quality_event_repository, timeline_service.

| Method and path | Line | Dependencies and direct checks | Client |
|---|---:|---|---|
| POST /projects/{project_id}/quality-events/{event_id}/evidence | 28 | User, Projects, Permissions | evidence.ts:14 |
| GET /projects/{project_id}/quality-events/{event_id}/evidence | 54 | User, Projects, Permissions | evidence.ts:20 |
| GET /projects/{project_id}/quality-events/{event_id}/evidence/{evidence_id}/download | 67 | User, Projects, Permissions | evidence.ts:26 |
| DELETE /projects/{project_id}/quality-events/{event_id}/evidence/{evidence_id} | 100 | User, Projects, Permissions | - |

### ai_insights.py (registry line 26)

Service and repository modules include ai_repository, ai_service, quality_event_repository.

| Method and path | Line | Dependencies and direct checks | Client |
|---|---:|---|---|
| POST /projects/{project_id}/quality-events/{event_id}/ai/analyze | 43 | User, Projects, Permissions | - |
| GET /projects/{project_id}/quality-events/{event_id}/ai/insights | 71 | User, Projects, Permissions | - |

### ai.py (registry line 27)

Service and repository modules include ai_capability_service.

| Method and path | Line | Dependencies and direct checks | Client |
|---|---:|---|---|
| POST /ai/duplicate-check | 94 | User, Projects | - |
| POST /ai/categorize | 120 | User, Projects | ai.ts:6 |
| POST /ai/summarize-rebuttal | 145 | User, Projects | - |
| POST /ai/summarize-evidence | 167 | User, Projects | - |
| POST /ai/root-cause-suggestion | 190 | User, Projects | ai.ts:17 |
| POST /ai/impact-prediction | 212 | User, Projects | - |
| POST /ai/trend-analysis | 234 | User, Projects | ai.ts:36 |
| POST /ai/ask | 256 | User, Projects | ai.ts:25 |
| POST /ai/executive-report | 278 | User, Projects | - |
| POST /ai/confirm-duplicate | 300 | User | - |
| PATCH /ai/invocations/{invocation_id}/feedback | 321 | User | - |

### microsoft_integrations.py (registry line 28)

No direct service or repository import. Check handler and dependencies.

| Method and path | Line | Dependencies and direct checks | Client |
|---|---:|---|---|
| GET /integrations/microsoft/webhooks | 15 | - | - |
| POST /integrations/microsoft/webhooks | 26 | - | - |

### rebuttals.py (registry line 29)

Service and repository modules include audit_service, notification_service, outbox_service, quality_event_repository, quality_event_service, timeline_service, workflow_service.

| Method and path | Line | Dependencies and direct checks | Client |
|---|---:|---|---|
| POST /projects/{project_id}/quality-events/{event_id}/rebuttal | 25 | User, Idempotency header, Projects | rebuttals.ts:7 |
| POST /projects/{project_id}/quality-events/{event_id}/rebuttal/decision | 57 | User, Idempotency header, Projects | rebuttals.ts:16 |

### rca.py (registry line 30)

Service and repository modules include audit_service, outbox_service, quality_event_repository, quality_event_service, timeline_service, workflow_service.

| Method and path | Line | Dependencies and direct checks | Client |
|---|---:|---|---|
| POST /projects/{project_id}/quality-events/{event_id}/rca | 19 | User, Idempotency header, Projects | workflows.ts:7 |

### capa.py (registry line 31)

Service and repository modules include audit_service, outbox_service, quality_event_repository, quality_event_service, timeline_service, workflow_repositories, workflow_service.

| Method and path | Line | Dependencies and direct checks | Client |
|---|---:|---|---|
| POST /projects/{project_id}/quality-events/{event_id}/corrective-actions | 19 | User, Idempotency header, Projects | workflows.ts:15 |
| PATCH /projects/{project_id}/corrective-actions/{action_id} | 49 | User, Idempotency header, Projects | workflows.ts:21 |

### effectiveness.py (registry line 32)

Service and repository modules include audit_service, outbox_service, quality_event_repository, quality_event_service, timeline_service, workflow_service.

| Method and path | Line | Dependencies and direct checks | Client |
|---|---:|---|---|
| POST /projects/{project_id}/quality-events/{event_id}/effectiveness-review | 19 | User, Idempotency header, Projects | workflows.ts:29 |

### communications.py (registry line 33)

Service and repository modules include communication_service.

| Method and path | Line | Dependencies and direct checks | Client |
|---|---:|---|---|
| GET /projects/{project_id}/quality-events/{event_id}/conversation | 16 | Project | communications.ts:28 |
| GET /projects/{project_id}/quality-events/{event_id}/conversation/messages | 40 | Project | communications.ts:34 |
| POST /projects/{project_id}/quality-events/{event_id}/conversation/messages | 72 | Project | communications.ts:42 |
| POST /projects/{project_id}/quality-events/{event_id}/conversation/messages/{message_id}/read | 100 | Project | communications.ts:51 |

### notifications.py (registry line 35)

Service and repository modules include notification_service, outbox_service.

| Method and path | Line | Dependencies and direct checks | Client |
|---|---:|---|---|
| GET /notifications | 25 | User | notifications.ts:6 |
| POST /notifications/{notification_id}/read | 56 | User | notifications.ts:11 |
| POST /notifications/read-all | 72 | User | notifications.ts:16 |

### sync.py (registry line 38)

Service and repository modules include quality_event_service.

| Method and path | Line | Dependencies and direct checks | Client |
|---|---:|---|---|
| GET /sync/changes | 60 | User, Projects | - |
| POST /sync/push | 129 | User, Projects | - |

### config.py (registry line 41)

No direct service or repository import. Check handler and dependencies.

| Method and path | Line | Dependencies and direct checks | Client |
|---|---:|---|---|
| GET /config/state-machine | 11 | - | hooks/useStateMachine.ts:14 |

### admin_sla.py (registry line 44)

No direct service or repository import. Check handler and dependencies.

| Method and path | Line | Dependencies and direct checks | Client |
|---|---:|---|---|
| GET /admin/sla-policies | 28 | User | - |
| POST /admin/sla-policies | 37 | User | - |
| GET /admin/escalation-matrices | 68 | User | - |
| POST /admin/escalation-matrices | 77 | User | - |

### admin_taxonomy.py (registry line 47)

No direct service or repository import. Check handler and dependencies.

| Method and path | Line | Dependencies and direct checks | Client |
|---|---:|---|---|
| GET /admin/taxonomy/categories | 43 | User | - |
| POST /admin/taxonomy/categories | 51 | User | - |
| GET /admin/taxonomy/processes | 62 | User | - |
| POST /admin/taxonomy/processes | 70 | User | - |
| GET /admin/taxonomy/sub-processes | 81 | User | - |
| POST /admin/taxonomy/sub-processes | 89 | User | - |
| GET /admin/taxonomy/error-types | 100 | User | - |
| POST /admin/taxonomy/error-types | 108 | User | - |

### admin_ai.py (registry line 50)

No direct service or repository import. Check handler and dependencies.

| Method and path | Line | Dependencies and direct checks | Client |
|---|---:|---|---|
| GET /admin/ai-config | 93 | User, _require_admin | - |
| POST /admin/ai-config | 107 | User, _require_admin | - |
| PATCH /admin/ai-config/{config_id}/activate | 132 | User, _require_admin | - |
| PATCH /admin/ai-config/{config_id}/capability-flags | 162 | User, _require_admin | - |
| PATCH /admin/ai-config/{config_id}/capability-caps | 197 | User, _require_admin | - |
| GET /admin/ai-invocations | 232 | User, _require_admin | - |

### bulk.py (registry line 53)

Service and repository modules include audit_service, bulk_service, outbox_service, quality_event_service, timeline_service, workflow_service.

| Method and path | Line | Dependencies and direct checks | Client |
|---|---:|---|---|
| POST /projects/{project_id}/bulk/ | 68 | User, Projects, Permissions | bulk.ts:11, bulk.ts:21 |
| GET /projects/{project_id}/bulk/{job_id} | 106 | User, Projects | - |
| GET /projects/{project_id}/bulk/{job_id}/items | 124 | User, Projects | - |

### reports.py (registry line 56)

Service and repository modules include reporting_service.

| Method and path | Line | Dependencies and direct checks | Client |
|---|---:|---|---|
| POST /projects/{project_id}/reports/templates | 68 | User, Projects | reports.ts:12 |
| GET /projects/{project_id}/reports/templates | 93 | User, Projects | reports.ts:6 |
| GET /projects/{project_id}/reports/templates/{template_id}/download | 110 | User, Projects | reports.ts:26 |
| POST /projects/{project_id}/reports/templates/{template_id}/run | 136 | User, Projects | reports.ts:18 |
| GET /projects/{project_id}/reports/runs/{run_id} | 162 | User, Projects | reports.ts:37 |

### audit.py (registry line 59)

No direct service or repository import. Check handler and dependencies.

| Method and path | Line | Dependencies and direct checks | Client |
|---|---:|---|---|
| GET /projects/{project_id}/audit-trail | 121 | User, Projects | audit.ts:6 |

### rag.py (registry line 62)

Service and repository modules include audit_service, quality_event_service, rag_service.

| Method and path | Line | Dependencies and direct checks | Client |
|---|---:|---|---|
| GET /projects/{project_id}/rag/documents | 47 | Project, VIEW_QUALITY_EVENT | rag.ts:62 |
| POST /projects/{project_id}/rag/documents | 81 | Project, _require_sop_manager | rag.ts:77 |
| DELETE /projects/{project_id}/rag/documents/{document_id} | 131 | Project, _require_sop_manager | rag.ts:83 |
| POST /projects/{project_id}/rag/advise | 158 | Project, VIEW_QUALITY_EVENT | rag.ts:92 |

### calibrations.py (registry line 65)

No direct service or repository import. Check handler and dependencies.

| Method and path | Line | Dependencies and direct checks | Client |
|---|---:|---|---|
| GET /projects/{project_id}/calibrations | 173 | Project | calibrations.ts:14 |
| POST /projects/{project_id}/calibrations | 189 | Project | calibrations.ts:29 |
| POST /projects/{project_id}/calibrations/{session_id}/participants/{user_id}/score | 249 | Project | calibrations.ts:39 |
| PATCH /projects/{project_id}/calibrations/{session_id}/consensus | 360 | Project | calibrations.ts:48 |
| DELETE /projects/{project_id}/calibrations/{session_id} | 410 | Project, Roles | calibrations.ts:57 |

Counted 24 mounted router modules and 88 versioned method/path decorators. Dynamic URLs and aliases need separate client review.


## Configuration names only

Backend settings from core/config.py include PROJECT_NAME, API_V1_STR, APPLICATION_ENV, AUTH_PROVIDER, CORS_ORIGINS, DATABASE_URL, REDIS_URL, STORAGE_PROVIDER, STORAGE_ENDPOINT, STORAGE_ACCESS_KEY, STORAGE_SECRET_KEY, STORAGE_BUCKET, SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, SUPABASE_STORAGE_BUCKET, MICROSOFT_CLIENT_ID, MICROSOFT_TENANT_ID, MICROSOFT_CLIENT_SECRET, MICROSOFT_REDIRECT_URI, MICROSOFT_SENDER_EMAIL, CLERK_PUBLISHABLE_KEY, CLERK_SECRET_KEY, CLERK_ISSUER_URL, AI_PROVIDER, AI_API_KEY, RESEND_API_KEY, EMAIL_FROM, SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_USE_TLS, SMTP_USE_SSL, FRONTEND_APP_URL, MS_GRAPH_PROVIDER, MS_GRAPH_WEBHOOK_SECRET, TEAMS_WEBHOOK_URL, SLA_CHECK_INTERVAL_SECONDS, RATE_LIMIT_ENABLED, RATE_LIMIT_GLOBAL_PER_MINUTE, RATE_LIMIT_AUTH_PER_MINUTE, RATE_LIMIT_AI_PER_MINUTE, RATE_LIMIT_UPLOAD_PER_MINUTE, RATE_LIMIT_BULK_PER_MINUTE, RATE_LIMIT_REPORT_PER_MINUTE, RATE_LIMIT_WEBHOOK_PER_MINUTE, MAX_REQUEST_BODY_BYTES, REQUEST_TIMEOUT_SECONDS, LONG_REQUEST_TIMEOUT_SECONDS, TRUSTED_PROXY_HEADERS, ENABLE_GZIP_COMPRESSION, INSTANCE_ID, DB_POOL_SIZE, DB_MAX_OVERFLOW, DB_POOL_TIMEOUT, DB_POOL_RECYCLE, DB_POOL_PRE_PING.

Blueprint keys in render.yaml include APPLICATION_ENV, AUTH_PROVIDER, AI_PROVIDER, WEB_CONCURRENCY, RATE_LIMIT_ENABLED, RATE_LIMIT_GLOBAL_PER_MINUTE, RATE_LIMIT_AUTH_PER_MINUTE, RATE_LIMIT_AI_PER_MINUTE, RATE_LIMIT_UPLOAD_PER_MINUTE, RATE_LIMIT_BULK_PER_MINUTE, RATE_LIMIT_REPORT_PER_MINUTE, RATE_LIMIT_WEBHOOK_PER_MINUTE, MAX_REQUEST_BODY_BYTES, REQUEST_TIMEOUT_SECONDS, LONG_REQUEST_TIMEOUT_SECONDS, TRUSTED_PROXY_HEADERS, ENABLE_GZIP_COMPRESSION, DB_POOL_SIZE, DB_MAX_OVERFLOW, DB_POOL_TIMEOUT, DB_POOL_RECYCLE, DB_POOL_PRE_PING, REDIS_URL, DATABASE_URL, CLERK_ISSUER_URL, CLERK_PUBLISHABLE_KEY, CLERK_SECRET_KEY, AI_API_KEY, SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, RESEND_API_KEY, EMAIL_FROM.

Frontend source references include VITE_API_URL, VITE_CLERK_PUBLISHABLE_KEY and VITE_DEV_TOKEN. These names were collected with git grep. Do not supply real values to this lab.
