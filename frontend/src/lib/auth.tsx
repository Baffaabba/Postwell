import { createContext, ReactNode, useContext, useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { get, store } from "./api";
import type { Session, WorkspaceBrief } from "./types";

interface AuthState {
  session: Session | null;
  loading: boolean;
  workspace: WorkspaceBrief | null;
  setSession: (s: Session | null) => void;
  switchWorkspace: (id: number) => void;
  refresh: () => Promise<void>;
  can: (role: "viewer" | "editor" | "admin" | "owner") => boolean;
}

const Ctx = createContext<AuthState>(null as unknown as AuthState);
const RANK = { viewer: 0, editor: 1, admin: 2, owner: 3 };

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [session, setSessionState] = useState<Session | null>(null);
  const [loading, setLoading] = useState(!!store.token);
  const [wsId, setWsId] = useState(store.workspace);

  const setSession = (s: Session | null) => {
    setSessionState(s);
    store.token = s?.access_token || "";
    if (s) {
      const keep = s.workspaces.find((w) => w.id === store.workspace) || s.workspaces[0];
      store.workspace = keep?.id || 0;
      setWsId(store.workspace);
    } else {
      store.workspace = 0;
      qc.clear();
    }
  };

  const refresh = async () => {
    try { setSession(await get<Session>("/api/auth/me")); } catch { setSession(null); }
    setLoading(false);
  };

  useEffect(() => { if (store.token) refresh(); }, []); // eslint-disable-line

  const workspace = session?.workspaces.find((w) => w.id === wsId) || null;
  const switchWorkspace = (id: number) => { store.workspace = id; setWsId(id); qc.clear(); };
  const can = (role: keyof typeof RANK) => !!workspace && RANK[workspace.role] >= RANK[role];

  return <Ctx.Provider value={{ session, loading, workspace, setSession, switchWorkspace, refresh, can }}>{children}</Ctx.Provider>;
}

export const useAuth = () => useContext(Ctx);
