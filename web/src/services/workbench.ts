import axios from 'axios';
import type { SessionValue } from '@/contexts/session';
import { createApi } from '@/services/http';

export interface RecordItem {
  id: string; title: string; description: string; status: string;
  target_date?: string | null; goal_id?: string | null;
  estimate_minutes?: number; remaining_minutes?: number;
  acceptance?: string[]; version: number; updated_at: string;
  project_id?: string | null; priority?: number; due_date?: string | null;
}
export interface Page { items: RecordItem[]; total: number }
export const statusLabels: Record<string, string> = {
  active: '进行中', paused: '已暂停', completed: '已完成', archived: '已归档',
  todo: '待开始', doing: '进行中', blocked: '已阻塞',
  pending_acceptance: '待验收', done: '已完成',
};
export function client(session: SessionValue, kind: 'goals' | 'tasks') {
  const api = createApi(session);
  api.defaults.baseURL = `/api/v1/workspaces/${session.workspaceId}/${kind}`;
  return api;
}
export function describeError(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const data = error.response?.data;
    if (data?.error?.message) {
      const fields = (data.error.fields || []).map((field: {field: string}) => field.field);
      return [data.error.message, fields.length ? `字段：${fields.join('、')}` : '',
        data.request_id ? `请求编号：${data.request_id}` : ''].filter(Boolean).join('；');
    }
  }
  return '请求失败，请检查连接后重试';
}
