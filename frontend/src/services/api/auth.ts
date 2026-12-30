import { apiClient, getActiveProjectId, setActiveProjectId } from './client';
import { UserRole, RolePermissions } from '../../types';

export interface AuthContextResponse {
  qems_user_id: string;
  qems_tenant_id?: string;
  external_tenant_id: string;
  user_name?: string;
  user_email?: string;
  accessible_projects: string[];
  roles: UserRole[];
  permissions: (keyof RolePermissions | string)[];
}

export const authApi = {
  getMe: async (): Promise<AuthContextResponse> => {
    const response = await apiClient.get('/auth/me');
    if (response.data?.accessible_projects?.[0] && !getActiveProjectId()) {
      setActiveProjectId(response.data.accessible_projects[0]);
    }
    return response.data;
  },
};
