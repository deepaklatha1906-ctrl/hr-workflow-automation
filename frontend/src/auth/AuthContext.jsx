import { createContext, useCallback, useEffect, useMemo, useState } from "react";

import { authApi } from "../api/endpoints";
import {
  getStoredSession,
  setUnauthorizedHandler,
  storeSession,
} from "../api/client";

export const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [session, setSession] = useState(() => getStoredSession());
  const [booting, setBooting] = useState(Boolean(getStoredSession()?.access_token));

  const logout = useCallback(() => {
    storeSession(null);
    setSession(null);
    setBooting(false);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(logout);
    return () => setUnauthorizedHandler(null);
  }, [logout]);

  useEffect(() => {
    let cancelled = false;
    const token = getStoredSession()?.access_token;
    if (!token) {
      setBooting(false);
      return undefined;
    }

    authApi
      .me()
      .then((user) => {
        if (cancelled) return;
        const next = { access_token: token, user };
        storeSession(next);
        setSession(next);
      })
      .catch(() => {
        if (!cancelled) logout();
      })
      .finally(() => {
        if (!cancelled) setBooting(false);
      });

    return () => {
      cancelled = true;
    };
  }, [logout]);

  const login = useCallback(async (email, password) => {
    const payload = await authApi.login(email, password);
    const next = { access_token: payload.access_token, user: payload.user };
    storeSession(next);
    setSession(next);
    setBooting(false);
    return payload.user;
  }, []);

  const value = useMemo(
    () => ({
      user: session?.user ?? null,
      token: session?.access_token ?? null,
      booting,
      isAuthenticated: Boolean(session?.access_token),
      login,
      logout,
    }),
    [session, booting, login, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
