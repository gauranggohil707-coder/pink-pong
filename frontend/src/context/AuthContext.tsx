import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  getMe,
  loginUser,
  logoutUser,
  refreshSession,
  registerUser,
  setOnSessionExpired,
} from "../lib/api";
import type { User, UserRole } from "../types";

interface AuthContextValue {
  user: User | null;
  isLoading: boolean;
  sessionExpired: boolean;
  clearSessionExpired: () => void;
  login: (payload: {
    email: string;
    password: string;
    remember_me?: boolean;
  }) => Promise<User>;
  register: (payload: {
    email: string;
    password: string;
    full_name: string;
    business_name: string;
    role?: UserRole;
  }) => Promise<User>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [sessionExpired, setSessionExpired] = useState(false);

  const handleSessionExpired = useCallback(() => {
    setUser(null);
    setSessionExpired(true);
    queryClient.clear();
  }, [queryClient]);

  useEffect(() => {
    setOnSessionExpired(handleSessionExpired);
    return () => setOnSessionExpired(null);
  }, [handleSessionExpired]);

  useEffect(() => {
    let active = true;
    async function bootstrap() {
      try {
        const me = await getMe();
        if (active) {
          setUser(me);
        }
      } catch {
        try {
          const refreshed = await refreshSession();
          if (active) {
            setUser(refreshed.user);
          }
        } catch {
          if (active) {
            setUser(null);
          }
        }
      } finally {
        if (active) {
          setIsLoading(false);
        }
      }
    }
    void bootstrap();
    return () => {
      active = false;
    };
  }, []);

  const login = useCallback(
    async (payload: {
      email: string;
      password: string;
      remember_me?: boolean;
    }) => {
      const resp = await loginUser(payload);
      setSessionExpired(false);
      setUser(resp.user);
      queryClient.clear();
      return resp.user;
    },
    [queryClient]
  );

  const register = useCallback(
    async (payload: {
      email: string;
      password: string;
      full_name: string;
      business_name: string;
      role?: UserRole;
    }) => {
      const resp = await registerUser(payload);
      setSessionExpired(false);
      setUser(resp.user);
      queryClient.clear();
      return resp.user;
    },
    [queryClient]
  );

  const logout = useCallback(async () => {
    try {
      await logoutUser();
    } finally {
      setUser(null);
      setSessionExpired(false);
      queryClient.clear();
    }
  }, [queryClient]);

  const clearSessionExpired = useCallback(() => {
    setSessionExpired(false);
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        isLoading,
        sessionExpired,
        clearSessionExpired,
        login,
        register,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
