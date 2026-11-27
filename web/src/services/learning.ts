import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useSpace } from "@/services/v0";
import { useSession } from "@/contexts/session";
import { useLocation } from "umi";
export type LearningKind = "career" | "exam";
export type Curriculum = {
  summary: string;
  assumptions: string[];
  skills: { name: string; criterion: string }[];
  stages: {
    title: string;
    objective: string;
    tasks: { title: string; minutes: number; acceptance: string }[];
    questions: { question: string; reference: string; study_material?: string;
      module?: string; question_type?: string; knowledge_point?: string; section?: string; study_only?: boolean;
      subject?: string; origin?: string; exam_name?: string;
      exam_notes?: { focus: string; principle: string; example: string; trap: string; connection: string; related_points?: string[] } | null;
      source_quotes?: { filename: string; quote: string }[] }[];
  }[];
};
export type LearningPlan = {
  id: string;
  kind: LearningKind;
  title: string;
  target_date: string;
  weekly_hours: number;
  version: number;
  status: string;
  profile: {
    goal: string;
    baseline: string;
    requirements: string;
    preferences: string;
    wizard_step: number;
  };
  curriculum: Curriculum | null;
  progress: {
    done?: string[];
    notes?: Record<string, string>;
    ratings?: Record<string, number>;
  };
  sources: { id: string; filename: string; text: string; status?: string; has_more?: boolean }[];
};
export type PlanRun = {
  append_count?: number | null;
  quick?: boolean;
  token_budget_warning?: string | null;
  stage_index?: number | null;
  chapter?: string | null;
  sections?: string[];
  id: string;
  status: string;
  result: Curriculum | null;
  error_message: string | null;
  plan_version: number;
  model: string;
};
export function useLearningPlans(kind?: LearningKind) {
  const { api, base, workspaceId } = useSpace();
  const cache = useQueryClient();
  const key = ["learning-plans", workspaceId, kind || "all"];
  const query = useQuery({
    queryKey: key,
    refetchOnWindowFocus: false,
    refetchInterval: query => query.state.data?.some(plan =>
      plan.sources.some(source => ["queued", "processing"].includes(source.status || ""))
    ) ? 3000 : false,
    queryFn: async () =>
      (
        await api.get<LearningPlan[]>(`${base}/learning-plans`, {
          params: kind ? { kind } : {},
        })
      ).data,
  });
  async function save(
    method: "post" | "put" | "delete",
    path: string,
    body?: unknown,
  ) {
    const { data } = await api.request<LearningPlan>({
      method,
      url: `${base}/learning-plans${path}`,
      data: body,
      timeout: body instanceof FormData ? 0 : 60000,
    });
    cache.setQueryData<LearningPlan[]>(key, (previous) => [
      data,
      ...(previous || []).filter((p) => p.id !== data.id),
    ]);
    await cache.invalidateQueries({
      queryKey: ["learning-plans", workspaceId],
    });
    return data;
  }
  return { ...query, plans: query.data || [], save, api, base, cache, workspaceId };
}

export function useCurrentLearningPlan(plans: LearningPlan[]) {
  const { userId, workspaceId } = useSession();
  const { search } = useLocation();
  const key = userId ? `praxis:current-plan:${userId}:${workspaceId}` : null;
  let saved: string | null = null;
  try {
    if (key) saved = localStorage.getItem(key);
  } catch {
    // The URL still carries the selection when storage is unavailable.
  }
  const requested = new URLSearchParams(search).get("plan");
  const plan = plans.find(item => item.id === requested)
    ?? plans.find(item => item.id === saved)
    ?? plans.find(item => item.status === "active")
    ?? plans[0];
  function remember(id: string) {
    try {
      if (key) localStorage.setItem(key, id);
    } catch {
      // Selection remains available in this page URL.
    }
  }
  return { plan, remember };
}
