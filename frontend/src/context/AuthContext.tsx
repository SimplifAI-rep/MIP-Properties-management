import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { api, getAdminToken, setAdminToken } from '../api/client';

type AuthContextValue = {
  isAdmin: boolean;
  configured: boolean;
  ready: boolean;
  isSignedIn: boolean;
  username: string | null;
  email: string | null;
  login: (password: string) => Promise<void>;
  logout: () => void;
  refresh: () => Promise<void>;
  signIn: (username: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
  refreshUser: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [isAdmin, setIsAdmin] = useState(false);
  const [configured, setConfigured] = useState(false);
  const [ready, setReady] = useState(false);
  const [isSignedIn, setIsSignedIn] = useState(false);
  const [username, setUsername] = useState<string | null>(null);
  const [email, setEmail] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const session = await api.getAdminSession();
      setConfigured(session.configured);
      setIsAdmin(session.authenticated);
      if (!session.authenticated && getAdminToken()) {
        setAdminToken(null);
      }
    } catch {
      setIsAdmin(false);
    }
  }, []);

  const refreshUser = useCallback(async () => {
    try {
      const session = await api.getUserSession();
      setIsSignedIn(session.authenticated);
      setUsername(session.username);
      setEmail(session.email);
    } catch {
      setIsSignedIn(false);
      setUsername(null);
      setEmail(null);
    }
  }, []);

  useEffect(() => {
    void (async () => {
      await Promise.all([refresh(), refreshUser()]);
      setReady(true);
    })();
  }, [refresh, refreshUser]);

  const login = useCallback(
    async (password: string) => {
      const result = await api.adminLogin(password);
      setAdminToken(result.token);
      setIsAdmin(true);
      setConfigured(true);
    },
    [],
  );

  const logout = useCallback(() => {
    setAdminToken(null);
    setIsAdmin(false);
  }, []);

  const signIn = useCallback(async (nextUsername: string, password: string) => {
    const result = await api.userLogin(nextUsername, password);
    setIsSignedIn(result.authenticated);
    setUsername(result.username);
    setEmail(result.email);
  }, []);

  const signOut = useCallback(async () => {
    try {
      await api.userLogout();
    } finally {
      setIsSignedIn(false);
      setUsername(null);
      setEmail(null);
    }
  }, []);

  const value = useMemo(
    () => ({
      isAdmin,
      configured,
      ready,
      isSignedIn,
      username,
      email,
      login,
      logout,
      refresh,
      signIn,
      signOut,
      refreshUser,
    }),
    [
      isAdmin,
      configured,
      ready,
      isSignedIn,
      username,
      email,
      login,
      logout,
      refresh,
      signIn,
      signOut,
      refreshUser,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within AuthProvider');
  }
  return ctx;
}
