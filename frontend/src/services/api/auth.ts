import type { AxiosInstance } from 'axios';
import { UserRole, RolePermissions } from '../../types';

export interface AuthContextResponse {
  qems_user_id: string;
  qems_tenant_id: string;
  external_subject: string;
  project_roles: Record<string, UserRole>;
  can_create_project: boolean;
  external_tenant_id: string;
  user_name?: string;
  user_email?: string;
  accessible_projects: string[];
  roles: UserRole[];
  permissions: (keyof RolePermissions | string)[];
}

export const authApi = (apiClient: AxiosInstance) => ({
  getMe: async (): Promise<AuthContextResponse> => {
    const response = await apiClient.get('/auth/me');
    return response.data;
  },
});
