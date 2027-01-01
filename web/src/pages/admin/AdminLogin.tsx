import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import AuthShell, { Msg } from "../../components/AuthShell";
import { useAuth } from "../../context/AuthContext";
import { ApiError, get } from "../../lib/api";

export default function AdminLogin() {
  const { user, signIn, signOut } = useAuth(); const nav = useNavigate();
  const denied = (useLocation().state as { denied?: boolean } | null)?.denied;
  const [email, setEmail] = useState(""); const [password, setPassword] = useState(""); const [err, setErr] = useState(denied ? "This account does not have staff access." : ""); const [busy, setBusy] = useState(false);
  if (user && !denied) return <Navigate to="/admin" replace />;
  async function submit(e: FormEvent) {
    e.preventDefault(); setErr(""); setBusy(true);
    try {
      await signIn(email.trim(), password);
      try { await get("/admin/me"); nav("/admin", { replace: true }); }
      catch (x) { await signOut(); setErr(x instanceof ApiError && x.status === 403 ? "This account does not have staff access." : "Could not verify staff access. Try again."); }
    } catch (x) { setErr(x instanceof Error ? x.message : "Login failed"); } finally { setBusy(false); }
  }
  return (
    <AuthShell title="Staff sign in" subtitle="For SHIV AI staff only. Every action is recorded in the audit log.">
      <form onSubmit={submit} className="space-y-4">
        {err && <Msg kind="error">{err}</Msg>}
        <input className="input" type="email" required placeholder="Staff email" autoComplete="username" value={email} onChange={e => setEmail(e.target.value)} />
        <input className="input" type="password" required placeholder="Password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} />
        <button className="btn-primary w-full" disabled={busy}>{busy ? "Checking…" : "Sign in"}</button>
        <p className="text-sm text-center"><Link to="/" className="text-brand">Back to SHIV AI</Link></p>
      </form>
    </AuthShell>
  );
}
