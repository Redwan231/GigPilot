"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { useRouter } from "next/navigation";
import { api, API_BASE, ApiError } from "@/lib/api/client";
import {
  setAccessToken,
  setOnExpire,
} from "@/lib/api/token-store";
import type { TokenResponse, UserPublic } from "@/lib/api/types";

interface AuthContextValue {
  user: UserPublic | null;
  /** True while the initial silent-refresh hydration is in flight. */
  loading: boolean;
  login: (email: string, password: string) => Promise<UserPublic>;
  signup: (email: string, password: string) => Promise<UserPublic>;
  logout: () => Promise<void>;
  /** Patch the cached user (e.g. after completing onboarding). */
  setUser: (u: UserPublic | null) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUserState] = useState<UserPublic | null>(null);
  const [loading, setLoading] = useState(true);
  const router = useRouter();
  const hydrated = useRef(false);

  const applyToken = useCallback((data: TokenResponse) => {
    setAccessToken(data.access_token);
    setUserState(data.user);
  }, []);

  // Register the expiry handler: clear state and bounce to /login?expired=1.
  useEffect(() => {
    setOnExpire(() => {
      setUserState(null);
      router.replace("/login?expired=1");
    });
    return () => setOnExpire(null);
  }, [router]);

  // On app load, attempt one silent refresh to hydrate the session (§3).
  useEffect(() => {
    if (hydrated.current) return;
    hydrated.current = true;
    (async () => {
      try {
        const res = await fetch(`${API_BASE}/auth/refresh`, {
          method: "POST",
          credentials: "include",
        });
        if (res.ok) {
          applyToken((await res.json()) as TokenResponse);
        } else {
          // Server already sends Set-Cookie to delete the stale cookie,
          // but also call logout to clear any remaining client state.
          await fetch(`${API_BASE}/auth/logout`, {
            method: "POST",
            credentials: "include",
          }).catch(() => {});
        }
      } catch {
        // treat as logged-out
      } finally {
        setLoading(false);
      }
    })();
  }, [applyToken]);

  const login = useCallback(
    async (email: string, password: string) => {
      const data = await api.post<TokenResponse>(
        "/auth/login",
        { email, password },
        { noAuth: true, skipAuthRetry: true },
      );
      applyToken(data);
      return data.user;
    },
    [applyToken],
  );

  const signup = useCallback(
    async (email: string, password: string) => {
      const data = await api.post<TokenResponse>(
        "/auth/signup",
        { email, password },
        { noAuth: true, skipAuthRetry: true },
      );
      applyToken(data);
      return data.user;
    },
    [applyToken],
  );

  const logout = useCallback(async () => {
    try {
      await api.post("/auth/logout", undefined, { skipAuthRetry: true });
    } catch (e) {
      if (!(e instanceof ApiError)) throw e;
      // ignore — we clear client state regardless
    }
    setAccessToken(null);
    setUserState(null);
    router.replace("/login");
  }, [router]);

  const setUser = useCallback((u: UserPublic | null) => setUserState(u), []);

  const value = useMemo<AuthContextValue>(
    () => ({ user, loading, login, signup, logout, setUser }),
    [user, loading, login, signup, logout, setUser],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
