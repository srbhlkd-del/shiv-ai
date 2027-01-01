import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import type { Session, User } from "@supabase/supabase-js";
import { supabase } from "../lib/supabase";
import { get } from "../lib/api";

interface AuthCtx {
  user: User | null; session: Session | null; loading: boolean; role: string | null;
  signUp: (email: string, password: string, name: string) => Promise<{ needsVerification: boolean }>;
  signIn: (email: string, password: string) => Promise<void>;
  signInGoogle: () => Promise<void>;
  signOut: () => Promise<void>;
  sendReset: (email: string) => Promise<void>;
  setNewPassword: (password: string) => Promise<void>;
}
const Ctx = createContext<AuthCtx | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [loading, setLoading] = useState(true);
  const [role, setRole] = useState<string | null>(null);
  useEffect(() => {
    supabase.auth.getSession().then(({ data }) => { setSession(data.session); setLoading(false); });
    const { data: sub } = supabase.auth.onAuthStateChange((_e, s) => setSession(s));
    return () => sub.subscription.unsubscribe();
  }, []);
  const uid = session?.user?.id;
  useEffect(() => {   // the role is shown only to adjust the menu; the server checks it again on every admin call
    if (!uid) { setRole(null); return; }
    let live = true; get("/profile").then(r => { if (live) setRole(r.data.role); }).catch(() => { if (live) setRole(null); });
    return () => { live = false; };
  }, [uid]);
  const origin = window.location.origin;
  const value: AuthCtx = {
    user: session?.user ?? null, session, loading, role,
    async signUp(email, password, name) {
      const { data, error } = await supabase.auth.signUp({
        email, password, options: { data: { full_name: name }, emailRedirectTo: `${origin}/app` },
      });
      if (error) throw error;
      return { needsVerification: !data.session };
    },
    async signIn(email, password) {
      const { error } = await supabase.auth.signInWithPassword({ email, password });
      if (error) throw error;
    },
    async signInGoogle() {
      const { error } = await supabase.auth.signInWithOAuth({ provider: "google", options: { redirectTo: `${origin}/app` } });
      if (error) throw error;
    },
    async signOut() { await supabase.auth.signOut(); },
    async sendReset(email) {
      const { error } = await supabase.auth.resetPasswordForEmail(email, { redirectTo: `${origin}/reset-password` });
      if (error) throw error;
    },
    async setNewPassword(password) {
      const { error } = await supabase.auth.updateUser({ password });
      if (error) throw error;
    },
  };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
export function useAuth() {
  const c = useContext(Ctx);
  if (!c) throw new Error("useAuth outside AuthProvider");
  return c;
}
