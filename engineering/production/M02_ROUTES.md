# Mounted operation obligations for M02

Each row is a test obligation, not a claim of coverage. P requires one exact membership. E also requires an event and all referenced children in the same tenant and project. T requires an explicit tenant administrator binding. See PHASE_1B_1.md for results and remaining checks.

| Method and final path | Authority | Positive | Boundary denial |
|---|---|---|---|
| GET /api/v1/auth/me | Self identity | current actor | other actor or revoked scope |
| POST /api/v1/auth/register | Clerk mapping only | mapped subject | unmapped subject |
| GET /api/v1/admin/users | T LIST_USERS | persisted admin, own tenant | project admin or foreign parent |
| POST /api/v1/admin/users/roles | P grant M01 | roster member or existing same-tenant ID, non-admin role | sibling admin, foreign ID or privileged target |
| POST /api/v1/admin/test-email | T TEST_EMAIL | persisted admin, own tenant | project admin or foreign parent |
| GET /api/v1/projects | Self memberships | current actor | other actor or revoked scope |
| POST /api/v1/projects | T CREATE_PROJECT | creator gets one audited new-project admin membership | project-only admin, foreign tenant or failed audit |
| PATCH /api/v1/projects/{project_id} | P MANAGE_PROJECT | allowed role and local IDs | sibling role or foreign ID |
| GET /api/v1/projects/{project_id}/taxonomy | P view | allowed role and local IDs | sibling role or foreign ID |
| GET /api/v1/projects/{project_id}/users | P roster | eligible local members and canonical roles | duplicate, unknown, sibling-only or foreign row |
| DELETE /api/v1/projects/{project_id} | P MANAGE_PROJECT | allowed role and local IDs | sibling role or foreign ID |
| POST /api/v1/projects/{project_id}/quality-events | P create | allowed role and local IDs | sibling role or foreign ID |
| GET /api/v1/projects/{project_id}/quality-events | E view | allowed actor and visible row | unrelated row or sibling child |
| POST /api/v1/projects/{project_id}/quality-events/nl-search | E view | allowed actor and visible row | unrelated row or sibling child |
| GET /api/v1/projects/{project_id}/quality-events/{event_id} | E view | allowed actor and visible row | unrelated row or sibling child |
| PATCH /api/v1/projects/{project_id}/quality-events/{event_id} | E edit | allowed actor and visible row | unrelated row or sibling child |
| POST /api/v1/projects/{project_id}/quality-events/{event_id}/transitions | E transition | allowed actor and visible row | unrelated row or sibling child |
| POST /api/v1/projects/{project_id}/quality-events/{event_id}/evidence | E create | allowed actor and visible row | unrelated row or sibling child |
| GET /api/v1/projects/{project_id}/quality-events/{event_id}/evidence | E view | allowed actor and visible row | unrelated row or sibling child |
| GET /api/v1/projects/{project_id}/quality-events/{event_id}/evidence/{evidence_id}/download | E view | allowed actor and visible row | unrelated row or sibling child |
| DELETE /api/v1/projects/{project_id}/quality-events/{event_id}/evidence/{evidence_id} | E edit | allowed actor and visible row | unrelated row or sibling child |
| POST /api/v1/projects/{project_id}/quality-events/{event_id}/ai/analyze | E edit | allowed actor and visible row | unrelated row or sibling child |
| GET /api/v1/projects/{project_id}/quality-events/{event_id}/ai/insights | E view | allowed actor and visible row | unrelated row or sibling child |
| POST /api/v1/ai/duplicate-check | E view | allowed actor and visible row | unrelated row or sibling child |
| POST /api/v1/ai/categorize | E create or P draft | allowed actor and visible row | unrelated row or sibling child |
| POST /api/v1/ai/summarize-rebuttal | E view | allowed actor and visible row | unrelated row or sibling child |
| POST /api/v1/ai/summarize-evidence | E evidence | allowed actor and visible row | unrelated row or sibling child |
| POST /api/v1/ai/root-cause-suggestion | E RCA or P draft | allowed actor and visible row | unrelated row or sibling child |
| POST /api/v1/ai/impact-prediction | E view | allowed actor and visible row | unrelated row or sibling child |
| POST /api/v1/ai/trend-analysis | P all rows | allowed role and local IDs | sibling role or foreign ID |
| POST /api/v1/ai/ask | P view | allowed role and local IDs | sibling role or foreign ID |
| POST /api/v1/ai/executive-report | P executive | allowed role and local IDs | sibling role or foreign ID |
| POST /api/v1/ai/confirm-duplicate | E edit both | allowed actor and visible row | unrelated row or sibling child |
| PATCH /api/v1/ai/invocations/{invocation_id}/feedback | Self invocation + object | current actor | other actor or revoked scope |
| GET /api/v1/integrations/microsoft/webhooks | Handshake | validation challenge | malformed challenge |
| POST /api/v1/integrations/microsoft/webhooks | Integration M07 | verified subscription | unknown subscription |
| POST /api/v1/projects/{project_id}/quality-events/{event_id}/rebuttal | E submit rebuttal | allowed actor and visible row | unrelated row or sibling child |
| POST /api/v1/projects/{project_id}/quality-events/{event_id}/rebuttal/decision | E review | allowed actor and visible row | unrelated row or sibling child |
| POST /api/v1/projects/{project_id}/quality-events/{event_id}/rca | E RCA | allowed actor and visible row | unrelated row or sibling child |
| POST /api/v1/projects/{project_id}/quality-events/{event_id}/corrective-actions | E CAPA | allowed actor and visible row | unrelated row or sibling child |
| PATCH /api/v1/projects/{project_id}/corrective-actions/{action_id} | E CAPA | allowed actor and visible row | unrelated row or sibling child |
| POST /api/v1/projects/{project_id}/quality-events/{event_id}/effectiveness-review | E effectiveness | allowed actor and visible row | unrelated row or sibling child |
| GET /api/v1/projects/{project_id}/quality-events/{event_id}/conversation | E conversation | allowed actor and visible row | unrelated row or sibling child |
| GET /api/v1/projects/{project_id}/quality-events/{event_id}/conversation/messages | E conversation | allowed actor and visible row | unrelated row or sibling child |
| POST /api/v1/projects/{project_id}/quality-events/{event_id}/conversation/messages | E conversation | allowed actor and visible row | unrelated row or sibling child |
| POST /api/v1/projects/{project_id}/quality-events/{event_id}/conversation/messages/{message_id}/read | E conversation | allowed actor and visible row | unrelated row or sibling child |
| GET /api/v1/notifications | Self linked event | current actor | other actor or revoked scope |
| POST /api/v1/notifications/{notification_id}/read | Self linked event | current actor | other actor or revoked scope |
| POST /api/v1/notifications/read-all | Self linked event | current actor | other actor or revoked scope |
| GET /api/v1/sync/changes | E per project | allowed actor and visible row | unrelated row or sibling child |
| POST /api/v1/sync/push | E create or edit | allowed actor and visible row | unrelated row or sibling child |
| GET /api/v1/config/state-machine | Public config | anonymous read | no private fields |
| GET /api/v1/admin/sla-policies | T READ_SLA | persisted admin, own tenant | project admin or foreign parent |
| POST /api/v1/admin/sla-policies | T WRITE_SLA | persisted admin, own tenant | project admin or foreign parent |
| GET /api/v1/admin/escalation-matrices | T READ_SLA | persisted admin, own tenant | project admin or foreign parent |
| POST /api/v1/admin/escalation-matrices | T WRITE_SLA | persisted admin, own tenant | project admin or foreign parent |
| GET /api/v1/admin/taxonomy/categories | T READ_TAXONOMY | persisted admin, own tenant | project admin or foreign parent |
| POST /api/v1/admin/taxonomy/categories | T WRITE_TAXONOMY | persisted admin, own tenant | project admin or foreign parent |
| GET /api/v1/admin/taxonomy/processes | T READ_TAXONOMY | persisted admin, own tenant | project admin or foreign parent |
| POST /api/v1/admin/taxonomy/processes | T WRITE_TAXONOMY | persisted admin, own tenant | project admin or foreign parent |
| GET /api/v1/admin/taxonomy/sub-processes | T READ_TAXONOMY | persisted admin, own tenant | project admin or foreign parent |
| POST /api/v1/admin/taxonomy/sub-processes | T WRITE_TAXONOMY | persisted admin, own tenant | project admin or foreign parent |
| GET /api/v1/admin/taxonomy/error-types | T READ_TAXONOMY | persisted admin, own tenant | project admin or foreign parent |
| POST /api/v1/admin/taxonomy/error-types | T WRITE_TAXONOMY | persisted admin, own tenant | project admin or foreign parent |
| GET /api/v1/admin/ai-config | T READ_AI_CONFIG | persisted admin, own tenant | project admin or foreign parent |
| POST /api/v1/admin/ai-config | T WRITE_AI_CONFIG | persisted admin, own tenant | project admin or foreign parent |
| PATCH /api/v1/admin/ai-config/{config_id}/activate | T WRITE_AI_CONFIG | persisted admin, own tenant | project admin or foreign parent |
| PATCH /api/v1/admin/ai-config/{config_id}/capability-flags | T WRITE_AI_CONFIG | persisted admin, own tenant | project admin or foreign parent |
| PATCH /api/v1/admin/ai-config/{config_id}/capability-caps | T WRITE_AI_CONFIG | persisted admin, own tenant | project admin or foreign parent |
| GET /api/v1/admin/ai-invocations | T READ_AI_USAGE | persisted admin, own tenant | project admin or foreign parent |
| POST /api/v1/projects/{project_id}/bulk/ | P bulk edit | allowed role and local IDs | sibling role or foreign ID |
| GET /api/v1/projects/{project_id}/bulk/{job_id} | P bulk edit + owner | allowed role and local IDs | sibling role or foreign ID |
| GET /api/v1/projects/{project_id}/bulk/{job_id}/items | P bulk edit + owner | allowed role and local IDs | sibling role or foreign ID |
| POST /api/v1/projects/{project_id}/reports/templates | P EXPORT M05 | allowed role and local IDs | sibling role or foreign ID |
| GET /api/v1/projects/{project_id}/reports/templates | P EXPORT M05 | allowed role and local IDs | sibling role or foreign ID |
| GET /api/v1/projects/{project_id}/reports/templates/{template_id}/download | P EXPORT M05 | allowed role and local IDs | sibling role or foreign ID |
| POST /api/v1/projects/{project_id}/reports/templates/{template_id}/run | P EXPORT M05 | allowed role and local IDs | sibling role or foreign ID |
| GET /api/v1/projects/{project_id}/reports/runs/{run_id} | P EXPORT M05 | allowed role and local IDs | sibling role or foreign ID |
| GET /api/v1/projects/{project_id}/audit-trail | P AUDIT M05 | allowed role and local IDs | sibling role or foreign ID |
| GET /api/v1/projects/{project_id}/rag/documents | P view | allowed role and local IDs | sibling role or foreign ID |
| POST /api/v1/projects/{project_id}/rag/documents | P MANAGE_SOP | allowed role and local IDs | sibling role or foreign ID |
| DELETE /api/v1/projects/{project_id}/rag/documents/{document_id} | P MANAGE_SOP | allowed role and local IDs | sibling role or foreign ID |
| POST /api/v1/projects/{project_id}/rag/advise | E view | allowed actor and visible row | unrelated row or sibling child |
| GET /api/v1/projects/{project_id}/calibrations | P CALIBRATE M06 | allowed role and local IDs | sibling role or foreign ID |
| POST /api/v1/projects/{project_id}/calibrations | P MANAGE_CALIBRATION M06 | allowed role and local IDs | sibling role or foreign ID |
| POST /api/v1/projects/{project_id}/calibrations/{session_id}/participants/{user_id}/score | P CALIBRATE M06 | allowed role and local IDs | sibling role or foreign ID |
| PATCH /api/v1/projects/{project_id}/calibrations/{session_id}/consensus | P MANAGE_CALIBRATION M06 | allowed role and local IDs | sibling role or foreign ID |
| DELETE /api/v1/projects/{project_id}/calibrations/{session_id} | P MANAGE_CALIBRATION M06 | allowed role and local IDs | sibling role or foreign ID |
| GET /health | Public | anonymous metadata | no private fields |
| GET /health/live | Public | anonymous metadata | no private fields |
| GET /health/ready | Public | anonymous metadata | no private fields |
| GET /api/v1/openapi.json | Public | anonymous metadata | no private fields |
| HEAD /api/v1/openapi.json | Public | anonymous metadata | no private fields |
| GET /docs | Public | anonymous metadata | no private fields |
| HEAD /docs | Public | anonymous metadata | no private fields |
| GET /docs/oauth2-redirect | Public | anonymous metadata | no private fields |
| HEAD /docs/oauth2-redirect | Public | anonymous metadata | no private fields |
| GET /redoc | Public | anonymous metadata | no private fields |
| HEAD /redoc | Public | anonymous metadata | no private fields |
