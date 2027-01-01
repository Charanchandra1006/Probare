import type { AxiosInstance } from 'axios';
import { CalibrationSession } from '../../types';

export const formatCalibrationId = (s?: { id?: string; sessionCode?: string } | null): string => {
  if (!s) return '';
  if (s.sessionCode) return s.sessionCode;
  return s.id ? `CAL-${s.id.slice(0, 5).toUpperCase()}` : '';
};

export const calibrationsApi = (apiClient: AxiosInstance) => ({
  getCalibrations: async (projectId: string): Promise<CalibrationSession[]> => {
    const response = await apiClient.get(`/projects/${projectId}/calibrations`);
    return response.data;
  },

  reveal: async (projectId: string, sessionId: string) =>
    (await apiClient.post(`/projects/${projectId}/calibrations/${sessionId}/reveal`)).data,

  createSession: async (projectId: string, data: {
    title: string;
    processArea: string;
    sampleCaseId?: string;
    scheduledDate?: string;
    participantIds?: string[];
  }): Promise<CalibrationSession> => {
    const response = await apiClient.post(`/projects/${projectId}/calibrations`, data);
    return response.data;
  },

  submitEvaluation: async (
    projectId: string,
    sessionId: string,
    userId: string,
    scoreData: { score: number; notes?: string }
  ): Promise<any> => {
    const response = await apiClient.post(
      `/projects/${projectId}/calibrations/${sessionId}/participants/${userId}/score`,
      scoreData
    );
    return response.data;
  },

  saveConsensus: async (projectId: string, sessionId: string, decisionRationale: string): Promise<any> => {
    const response = await apiClient.patch(
      `/projects/${projectId}/calibrations/${sessionId}/consensus`,
      { decisionRationale }
    );
    return response.data;
  },

  deleteSession: async (projectId: string, sessionId: string): Promise<void> => {
    await apiClient.delete(`/projects/${projectId}/calibrations/${sessionId}`);
  },
});
