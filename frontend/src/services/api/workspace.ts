import type { AxiosInstance } from 'axios';
import {
  adminApi, aiApi, auditApi, bulkApi, calibrationsApi, communicationsApi, eventsApi, evidenceApi, notificationsApi, projectsApi, ragApi, rebuttalsApi, reportsApi, rcaApi, capaApi, effectivenessApi
} from './index';

export function workspaceApi(client: AxiosInstance, projectId: string) {
  if (!projectId) throw new Error('Select a project before using the workspace.');
  return {
    adminApi: adminApi(client),
    aiApi: aiApi(client, projectId),
    auditApi: auditApi(client),
    bulkApi: bulkApi(client, projectId),
    calibrationsApi: calibrationsApi(client),
    communicationsApi: communicationsApi(client, projectId),
    eventsApi: eventsApi(client, projectId),
    evidenceApi: evidenceApi(client, projectId),
    notificationsApi: notificationsApi(client, projectId),
    projectsApi: projectsApi(client),
    ragApi: ragApi(client),
    rebuttalsApi: rebuttalsApi(client, projectId),
    reportsApi: reportsApi(client),
    rcaApi: rcaApi(client, projectId),
    capaApi: capaApi(client, projectId),
    effectivenessApi: effectivenessApi(client, projectId),
  };
}
