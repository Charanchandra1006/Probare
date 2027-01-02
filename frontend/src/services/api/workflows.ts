import type { AxiosInstance } from 'axios';
import { RootCauseAnalysis, CorrectiveAction, EffectivenessReview } from '../../types';

export const rcaApi = (apiClient: AxiosInstance, projectId: string) => ({
  saveRCA: async (eventId: string, rca: RootCauseAnalysis): Promise<RootCauseAnalysis> => {
    const response = await apiClient.post(`/projects/${projectId}/quality-events/${eventId}/rca`, rca);
    return response.data.data;
  },
});

export const capaApi = (apiClient: AxiosInstance, projectId: string) => ({
  addCorrectiveAction: async (eventId: string, action: Partial<CorrectiveAction>): Promise<CorrectiveAction> => {
    const response = await apiClient.post(`/projects/${projectId}/quality-events/${eventId}/corrective-actions`, action);
    return response.data.data;
  },

  updateCorrectiveActionStatus: async (actionId: string, status: string, expected_version: number, notes?: string): Promise<CorrectiveAction> => {
    const response = await apiClient.patch(`/projects/${projectId}/corrective-actions/${actionId}`, { status, notes, expected_version });
    return response.data.data;
  },
});

export const effectivenessApi = (apiClient: AxiosInstance, projectId: string) => ({
  submitEffectivenessReview: async (eventId: string, review: Partial<EffectivenessReview>): Promise<EffectivenessReview> => {
    const response = await apiClient.post(`/projects/${projectId}/quality-events/${eventId}/effectiveness-review`, review);
    return response.data.data;
  },
});
