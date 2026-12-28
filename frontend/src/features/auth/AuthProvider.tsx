import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { api } from "@/lib/api";
import type {
  LoginRequest,
  RegisterRequest,
  User,
} from "@/lib/api/types";

export interface AuthContextValue {
  /** The signed-in user, or `null` when anonymous or the session expired. */
  user: User | null;
  /** `true` until the initial `GET /auth/me` request settles. */
  isLoading: boolean;
  login: (input: LoginRequest) => Promise<User>;
  register: (input: RegisterRequest) => Promise<User>;
  logout: () => Promise<void>;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const startedRef = useRef(false);

  useEffect(() => {
    if (startedRef.current) {
      return;
    }
    startedRef.current = true;

    // 401 (and any other failure) means we cannot establish a session; treat
    // the visitor as anonymous so public pages keep rendering.
    api.auth
      .me()
      .then((me) => setUser(me))
      .catch(() => setUser(null))
      .finally(() => setIsLoading(false));
  }, []);

  const login = useCallback(async (input: LoginRequest) => {
    const nextUser = await api.auth.login(input);
    setUser(nextUser);
    return nextUser;
  }, []);

  const register = useCallback(async (input: RegisterRequest) => {
    const nextUser = await api.auth.register(input);
    setUser(nextUser);
    return nextUser;
  }, []);

  const logout = useCallback(async () => {
    await api.auth.logout();
    setUser(null);
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({ user, isLoading, login, register, logout }),
    [user, isLoading, login, register, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}
