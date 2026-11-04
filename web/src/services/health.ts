import axios from 'axios';

export interface HealthResponse {
  status: 'ok';
  service: string;
  environment: string;
}

const api = axios.create({
  baseURL: '/api',
  timeout: 5000,
});

export async function getHealth(): Promise<HealthResponse> {
  const response = await api.get<HealthResponse>('/health/live');

  return response.data;
}