import type { AxiosInstance } from 'axios';

export const auditApi = (apiClient: AxiosInstance) => ({
  getTrail: async (projectId: string, params?: Record<string, any>) => {
    const response = await apiClient.get(`/projects/${projectId}/audit-trail`, { params });
    return response.data;
  },
});
