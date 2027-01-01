import { useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import AuthShell, { Msg } from "../components/AuthShell";
import { useAuth } from "../context/AuthContext";

export default function Register() {
  const { user, signUp, signInGoogle } = useAuth();
  const nav = useNavigate();
  const [name, setName] = useState(""); const [email, setEmail] = useState("");
  const [password, setPassword] = useState(""); const [agree, setAgree] = useState(false);
  const [err, setErr] = useState(""); const [done, setDone] = useState(false); const [busy, setBusy] = useState(false);
  if (user) return <Navigate to="/app" replace />;
  async function submit(e: FormEvent) {
    e.preventDefault(); setErr("");
    if (password.length < 8) return setErr("Password must be at least 8 characters.");
    if (!agree) return setErr("Please accept the Terms and Privacy Policy.");
    setBusy(true);
    try {
      const r = await signUp(email.trim(), password, name.trim());
      if (r.needsVerification) setDone(true); else nav("/app");
    } catch (x) { setErr(x instanceof Error ? x.message : "Sign up failed"); }
    finally { setBusy(false); }
  }
  if (done) return (
    <AuthShell title="Check your email">
      <Msg kind="ok">We sent a verification link to {email}. Open it to activate your account, then log in.</Msg>
      <Link to="/login" className="btn-primary w-full mt-4">Go to login</Link>
    </AuthShell>
  );
  return (
    <AuthShell title="Create your account" subtitle="Free to start. No card needed.">
      <form onSubmit={submit} className="space-y-4">
        {err && <Msg kind="error">{err}</Msg>}
        <input className="input" required maxLength={80} placeholder="Full name" autoComplete="name" value={name} onChange={e => setName(e.target.value)} />
        <input className="input" type="email" required placeholder="Email" autoComplete="email" value={email} onChange={e => setEmail(e.target.value)} />
        <input className="input" type="password" required minLength={8} placeholder="Password (min 8 characters)" autoComplete="new-password" value={password} onChange={e => setPassword(e.target.value)} />
        <label className="flex gap-2 text-sm"><input type="checkbox" checked={agree} onChange={e => setAgree(e.target.checked)} />
          <span>I agree to the <Link className="text-brand" to="/terms">Terms</Link> and <Link className="text-brand" to="/privacy">Privacy Policy</Link>. If I am under 18, a parent or guardian has agreed.</span></label>
        <button className="btn-primary w-full" disabled={busy}>{busy ? "Creating…" : "Sign up"}</button>
        <button type="button" className="btn-ghost w-full" onClick={() => signInGoogle().catch(x => setErr(x.message))}>Sign up with Google</button>
        <p className="text-sm text-center">Already have an account? <Link to="/login" className="text-brand">Log in</Link></p>
      </form>
    </AuthShell>
  );
}
