import { createContext, useContext } from 'react';

export interface SessionValue { token: string; workspaceId: string; refreshIdentity?: () => Promise<void> }
export const SessionContext = createContext<SessionValue | null>(null);
export function useSession(): SessionValue {
  const session = useContext(SessionContext);
  if (!session) throw new Error('页面必须位于已连接的应用布局中');
  return session;
}
