import { useQuery } from "@tanstack/react-query";
import { useSpace } from "@/services/v0";

export type GeneratedSpec = {
  title: string;
  summary: string;
  sections: { id: string; title: string; description: string; tool: "records" | "checklist" | "resources" }[];
};
export type GeneratedEvent = {
  at: string; action?: string; release?: string; type?: string; name?: string; decision?: string;
  status?: string; tokens?: number; elapsed_ms?: number; failed_criteria?: number[];
  error?: string; error_code?: string; errors?: { path: (string | number)[]; type: string }[]; review?: string[];
};
export type GeneratedModule = {
  id: string; version: number; status: "active" | "disabled" | "deleted"; release: string;
  releases: Record<string, { spec: GeneratedSpec; published_at: string }>; events: GeneratedEvent[];
};

export function generatedModuleKey(workspaceId: string, userId?: string) {
  return ["generated-modules", workspaceId, userId];
}

export function generatedModulePath(id: string) {
  return `/modules/${encodeURIComponent(id)}`;
}

export function useGeneratedModules(includeDeleted = false) {
  const { api, base, workspaceId, userId } = useSpace();
  return useQuery({
    queryKey: [...generatedModuleKey(workspaceId, userId), includeDeleted],
    enabled: !!workspaceId && !!userId,
    staleTime: 30_000,
    retry: false,
    queryFn: async () => (await api.get<GeneratedModule[]>(base + "/generated-modules", {
      params: { include_deleted: includeDeleted },
    })).data,
  });
}

export function activeGeneratedModules(items: GeneratedModule[] | undefined) {
  return (items ?? []).flatMap(module => {
    const spec = module.releases[module.release]?.spec;
    return module.status === "active" && spec ? [{ module, spec, path: generatedModulePath(module.id) }] : [];
  });
}
