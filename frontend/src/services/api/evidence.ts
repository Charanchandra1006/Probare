import type { AxiosInstance } from 'axios';


export const evidenceApi = (apiClient: AxiosInstance, projectId: string) => ({
  upload: async (eventId: string, file: File, title?: string, description?: string) => {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('title', title || file.name);
    if (description) {
      formData.append('description', description);
    }
    
    const response = await apiClient.post(`/projects/${projectId}/quality-events/${eventId}/evidence`, formData);
    return response.data;
  },
  
  getEvidenceList: async (eventId: string) => {
    const response = await apiClient.get(`/projects/${projectId}/quality-events/${eventId}/evidence`);
    return response.data;
  },

  getDownloadUrl: async (eventId: string, evidenceId: string, inline = false): Promise<string> => {
    const response = await apiClient.get(
      `/projects/${projectId}/quality-events/${eventId}/evidence/${evidenceId}/download`,
      { params: inline ? { inline: true } : undefined }
    );
    return response.data.download_url;
  },
});
