import axios from 'axios';

import type { SessionValue } from '@/contexts/session';

export function createApi(session: SessionValue) {
  const api = axios.create({
    baseURL: '/api/v1',
    timeout: 10000,
    headers: {
      Authorization: `Bearer ${session.token}`,
    },
  });
  api.interceptors.response.use(undefined, error => {
    if (axios.isAxiosError(error) && error.response?.status === 401) {
      session.onUnauthorized?.(session.token);
    }
    return Promise.reject(error);
  });
  return api;
}
