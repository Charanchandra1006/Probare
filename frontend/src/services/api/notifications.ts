import type { AxiosInstance } from 'axios';
import { NotificationItem } from '../../types';

export const notificationsApi = (apiClient: AxiosInstance, projectId: string) => ({
  getNotifications: async (): Promise<NotificationItem[]> => {
    const response = await apiClient.get('/notifications', { params: { project_id: projectId } });
    return response.data;
  },
  
  markRead: async (id: string): Promise<any> => {
    const response = await apiClient.post(`/notifications/${id}/read`, undefined, { params: { project_id: projectId } });
    return response.data;
  },
  
  markAllRead: async (): Promise<any> => {
    const response = await apiClient.post('/notifications/read-all', undefined, { params: { project_id: projectId } });
    return response.data;
  },
});
