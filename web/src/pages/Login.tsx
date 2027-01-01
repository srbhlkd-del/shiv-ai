import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import AuthShell, { Msg } from "../components/AuthShell";
import { useAuth } from "../context/AuthContext";

export default function Login() {
  const { user, signIn, signInGoogle } = useAuth();
  const nav = useNavigate();
  const from = (useLocation().state as { from?: string } | null)?.from ?? "/app";
  const [email, setEmail] = useState(""); const [password, setPassword] = useState("");
  const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  if (user) return <Navigate to="/app" replace />;
  async function submit(e: FormEvent) {
    e.preventDefault(); setErr(""); setBusy(true);
    try { await signIn(email.trim(), password); nav(from, { replace: true }); }
    catch (x) { setErr(x instanceof Error ? x.message : "Login failed"); }
    finally { setBusy(false); }
  }
  return (
    <AuthShell title="Welcome back" subtitle="Log in to continue learning.">
      <form onSubmit={submit} className="space-y-4">
        {err && <Msg kind="error">{err}</Msg>}
        <input className="input" type="email" required placeholder="Email" autoComplete="email" value={email} onChange={e => setEmail(e.target.value)} />
        <input className="input" type="password" required placeholder="Password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} />
        <button className="btn-primary w-full" disabled={busy}>{busy ? "Logging in…" : "Log in"}</button>
        <button type="button" className="btn-ghost w-full" onClick={() => signInGoogle().catch(x => setErr(x.message))}>Continue with Google</button>
        <div className="flex justify-between text-sm">
          <Link to="/forgot-password" className="text-brand">Forgot password?</Link>
          <Link to="/register" className="text-brand">Create account</Link>
        </div>
      </form>
    </AuthShell>
  );
}
