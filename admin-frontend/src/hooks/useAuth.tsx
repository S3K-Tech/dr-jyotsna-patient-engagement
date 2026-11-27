import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { clearCampaignState } from "../lib/campaignState";
import { api } from "../services/api";

type Admin = {
  id: string;
  email: string;
  full_name: string;
  role: string;
  is_active?: boolean;
  permissions?: string[];
};

type AuthValue = {
  token: string | null;
  admin: Admin | null;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
};

const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [token, setToken] = useState<string | null>(() => sessionStorage.getItem("token"));
  const [admin, setAdmin] = useState<Admin | null>(null);

  useEffect(() => {
    if (!token) {
      return;
    }
    api<Admin>("/api/auth/me")
      .then(setAdmin)
      .catch(() => {
        sessionStorage.removeItem("token");
        setToken(null);
        setAdmin(null);
      });
  }, [token]);

  useEffect(() => {
    function refresh() {
      const current = sessionStorage.getItem("token");
      if (!current) return;
      api<Admin>("/api/auth/me")
        .then(setAdmin)
        .catch(() => {
          sessionStorage.removeItem("token");
          setToken(null);
          setAdmin(null);
        });
    }
    window.addEventListener("clinic-access-denied", refresh);
    return () => window.removeEventListener("clinic-access-denied", refresh);
  }, []);

  const value = useMemo<AuthValue>(
    () => ({
      token,
      admin,
      async login(email: string, password: string) {
        const result = await api<{ access_token: string }>("/api/auth/login", {
          method: "POST",
          body: JSON.stringify({ email, password }),
        });
        sessionStorage.setItem("token", result.access_token);
        setToken(result.access_token);
        const me = await api<Admin>("/api/auth/me");
        setAdmin(me);
      },
      logout() {
        sessionStorage.removeItem("token");
        clearCampaignState(sessionStorage);
        setToken(null);
        setAdmin(null);
      },
    }),
    [token, admin],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) {
    throw new Error("AuthProvider is missing");
  }
  return value;
}
