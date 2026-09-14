import { createContext, useContext, useState, useEffect, useCallback } from "react";
import type { ReactNode } from "react";
import { login as apiLogin, logout as apiLogout, checkAuth as apiCheckAuth } from "@/api";

interface AuthContextType {
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (user: string, password: string) => Promise<boolean>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    apiCheckAuth().then((ok) => {
      setIsAuthenticated(ok);
      setIsLoading(false);
    });
  }, []);

  const login = useCallback(async (user: string, password: string) => {
    const ok = await apiLogin(user, password);
    setIsAuthenticated(ok);
    return ok;
  }, []);

  const logout = useCallback(async () => {
    await apiLogout();
    setIsAuthenticated(false);
  }, []);

  return (
    <AuthContext.Provider value={{ isAuthenticated, isLoading, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
