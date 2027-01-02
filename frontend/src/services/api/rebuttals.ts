import type { AxiosInstance } from 'axios';
import { RebuttalRecord, DisputeCategory } from '../../types';


export const rebuttalsApi = (apiClient: AxiosInstance, projectId: string) => ({
  submitRebuttal: async (eventId: string, data: { category: DisputeCategory, explanation: string, evidenceFiles: any[], expected_version: number }): Promise<RebuttalRecord> => {
    const response = await apiClient.post(`/projects/${projectId}/quality-events/${eventId}/rebuttal`, {
      category: data.category,
      expected_version: data.expected_version,
      explanation: data.explanation,
      evidence_files: data.evidenceFiles || [],
    });
    return response.data.data;
  },
  
  resolveRebuttal: async (eventId: string, data: { decision: string, rationale: string, expected_version: number }): Promise<any> => {
    const response = await apiClient.post(`/projects/${projectId}/quality-events/${eventId}/rebuttal/decision`, data);
    return response.data.data;
  },
});
