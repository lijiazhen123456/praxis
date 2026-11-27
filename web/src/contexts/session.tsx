import { createContext, useContext } from "react";
import type { WorkspaceSummary } from "@/services/identity";

export interface SessionValue {
  token: string;
  workspaceId: string;
  userId?: string;
  workspaces?: WorkspaceSummary[];
  refreshIdentity?: () => Promise<void>;
  onUnauthorized?: (credential: string) => void;
}
export const SessionContext = createContext<SessionValue | null>(null);
export function useSession(): SessionValue {
  const session = useContext(SessionContext);
  if (!session) throw new Error("页面必须位于已连接的应用布局中");
  return session;
}
