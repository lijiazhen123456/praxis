import axios from 'axios';

import type { SessionValue } from '@/contexts/session';

export function createApi(session: SessionValue) {
  return axios.create({
    baseURL: '/api/v1',
    timeout: 10000,
    headers: {
      Authorization: `Bearer ${session.token}`,
    },
  });
}