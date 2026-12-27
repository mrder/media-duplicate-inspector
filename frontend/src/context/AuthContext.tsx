import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, ApiError } from "../api/client";
import type { User } from "../api/types";

interface AuthState {
  user: User | null;
  loading: boolean;
  setupRequired: boolean;
  refresh: () => Promise<void>;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  completeSetup: (token: string, username: string, password: string) => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [setupRequired, setSetupRequired] = useState(false);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const me = await api.get<User>("/auth/me");
      setUser(me);
      setSetupRequired(false);
    } catch (err) {
      setUser(null);
      if (err instanceof ApiError && err.status === 401) {
        const health = await api.get<{ detail: { setup_complete: boolean } }>("/health");
        setSetupRequired(!health.detail.setup_complete);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const login = useCallback(async (username: string, password: string) => {
    const loggedIn = await api.post<User>("/auth/login", { username, password });
    setUser(loggedIn);
    setSetupRequired(false);
  }, []);

  const logout = useCallback(async () => {
    await api.post("/auth/logout");
    setUser(null);
  }, []);

  const completeSetup = useCallback(async (token: string, username: string, password: string) => {
    const created = await api.post<User>("/auth/setup", { token, username, password });
    setUser(created);
    setSetupRequired(false);
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading, setupRequired, refresh, login, logout, completeSetup }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth muss innerhalb von AuthProvider verwendet werden");
  return ctx;
}
