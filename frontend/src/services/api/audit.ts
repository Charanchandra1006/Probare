import { apiClient } from './client';

export const auditApi = {
  getTrail: async (projectId: string, params?: Record<string, any>) => {
    const response = await apiClient.get(`/projects/${projectId}/audit-trail`, { params });
    return response.data;
  },
};
