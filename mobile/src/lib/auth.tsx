import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api, Session, setToken, setUnauthorizedHandler, User } from './api';
import { getItem, removeItem, setItem } from './storage';

const KEY = 'myfitpro.session';

type AuthState = {
  ready: boolean;
  user: User | null;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (p: { name: string; email: string; password: string; security_answer: string; agree_terms: boolean }) => Promise<void>;
  signOut: () => Promise<void>;
};

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [ready, setReady] = useState(false);
  const [user, setUser] = useState<User | null>(null);

  const save = useCallback(async (s: Session) => {
    setToken(s.token);
    setUser(s.user);
    await setItem(KEY, JSON.stringify(s));
  }, []);

  const signOut = useCallback(async () => {
    setToken(null);
    setUser(null);
    await removeItem(KEY);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      void signOut();
    });
    (async () => {
      try {
        const raw = await getItem(KEY);
        if (raw) {
          const s = JSON.parse(raw) as Session;
          setToken(s.token);
          setUser(s.user);
        }
      } catch {
        await removeItem(KEY);
      } finally {
        setReady(true);
      }
    })();
    return () => setUnauthorizedHandler(null);
  }, [signOut]);

  const value = useMemo<AuthState>(() => ({
    ready,
    user,
    signIn: async (email, password) => save(await api.post<Session>('/auth/login', { email: email.trim(), password })),
    signUp: async (p) => save(await api.post<Session>('/auth/signup', { ...p, email: p.email.trim() })),
    signOut,
  }), [ready, user, save, signOut]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
