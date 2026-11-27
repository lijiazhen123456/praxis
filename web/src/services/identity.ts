import axios from 'axios';

export interface WorkspaceSummary {
  id: string;
  name: string;
  role: string;
}

export interface MeResponse {
  id: string;
  display_name: string;
  workspaces: WorkspaceSummary[];
}

const api = axios.create({
  baseURL: '/api/v1',
  timeout: 5000,
});

export async function identityAction<T = unknown>(path: string, data?: object, token?: string, method = 'POST') {
  return (await api.request<T>({
    url: path, method, data, headers: token ? { Authorization: `Bearer ${token}` } : undefined,
  })).data;
}

export async function getMe(token: string): Promise<MeResponse> {
  const response = await api.get<MeResponse>('/me', {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });

  return response.data;
}

export async function getWorkspaceContext(
  token: string,
  workspaceId: string,
): Promise<WorkspaceSummary> {
  const response = await api.get<WorkspaceSummary>(
    `/workspaces/${workspaceId}/context`,
    {
      headers: {
        Authorization: `Bearer ${token}`,
      },
    },
  );

  return response.data;
}
