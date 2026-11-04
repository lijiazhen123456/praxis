import { createApi } from '@/services/http';
import type { SessionValue } from '@/contexts/session';
import type { Page, RecordItem } from '@/services/workbench';

export interface Project {
  id: string; goal_id: string | null; title: string;
  business_problem: string; value_hypothesis: string; acceptance: string;
}

export async function allGoals(session: SessionValue, signal?: AbortSignal) {
  const result: RecordItem[] = [];
  const api = createApi(session);
  let page = 1;
  while (true) {
    const { data } = await api.get<Page>(`/workspaces/${session.workspaceId}/goals`, {
      params: { page, page_size: 100 }, signal,
    });
    result.push(...data.items);
    if (!data.items.length || result.length >= data.total) return result;
    page += 1;
  }
}
