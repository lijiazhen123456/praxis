import { useMemo } from 'react';
import { useSession } from '@/contexts/session';
import { createApi } from '@/services/http';

export function useSpace() {
  const session = useSession();
  const api = useMemo(() => createApi(session), [session.token, session.workspaceId]);
  return { ...session, api, base: `/workspaces/${session.workspaceId}` };
}

export async function downloadBlob(api: ReturnType<typeof createApi>, url: string, name: string) {
  const { data } = await api.get(url, { responseType: 'blob' });
  const link = document.createElement('a');
  const objectUrl = URL.createObjectURL(data);
  link.href = objectUrl; link.download = name; link.click();
  setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
}

export function monday(timezone = 'Asia/Shanghai') {
  const local = new Intl.DateTimeFormat('sv-SE', { timeZone: timezone }).format(new Date());
  const day = new Date(`${local}T12:00:00Z`);
  day.setUTCDate(day.getUTCDate() - (day.getUTCDay() + 6) % 7);
  return day.toISOString().slice(0, 10);
}

export async function allTasks(api: ReturnType<typeof createApi>, base: string) {
  const items: any[] = [];
  let page = 1;
  while (true) {
    const { data } = await api.get(`${base}/tasks`, { params: { page, page_size: 100 } });
    items.push(...data.items);
    if (!data.items.length || items.length >= data.total) return items;
    page += 1;
  }
}
