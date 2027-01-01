import type { AxiosInstance } from 'axios';

export const reportsApi = (apiClient: AxiosInstance) => ({
  getTemplates: async (projectId: string) => {
    const response = await apiClient.get(`/projects/${projectId}/reports/templates`);
    return response.data;
  },

  createTemplate: async (projectId: string, data: any) => {
    const response = await apiClient.post(`/projects/${projectId}/reports/templates`, data);
    return response.data;
  },

  triggerRun: async (projectId: string, templateId: string, format: string = 'csv') => {
    const response = await apiClient.post(`/projects/${projectId}/reports/templates/${templateId}/run`, {
      export_format: format,
    });
    return response.data;
  },

  downloadTemplateCsv: async (projectId: string, templateId: string, fallbackName: string): Promise<{ blob: Blob; filename: string }> => {
    const response = await apiClient.get(`/projects/${projectId}/reports/templates/${templateId}/download`, {
      responseType: 'blob',
    });
    const disposition = String(response.headers?.['content-disposition'] || '');
    const match = disposition.match(/filename="?([^";]+)"?/i);
    const filename = match?.[1] || `${fallbackName.toLowerCase().replace(/[^a-z0-9]+/g, '-')}.csv`;
    return { blob: response.data, filename };
  },

  getRunStatus: async (projectId: string, runId: string) => {
    const response = await apiClient.get(`/projects/${projectId}/reports/runs/${runId}`);
    return response.data;
  },
});
