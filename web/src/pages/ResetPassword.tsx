import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import AuthShell, { Msg } from "../components/AuthShell";
import { useAuth } from "../context/AuthContext";
export default function ResetPassword() {
  const { user, loading, setNewPassword } = useAuth();
  const nav = useNavigate();
  const [pw, setPw] = useState(""); const [err, setErr] = useState(""); const [ok, setOk] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault(); setErr("");
    if (pw.length < 8) return setErr("Password must be at least 8 characters.");
    try { await setNewPassword(pw); setOk(true); setTimeout(() => nav("/app"), 1500); }
    catch (x) { setErr(x instanceof Error ? x.message : "Failed"); }
  }
  if (loading) return <AuthShell title="Reset password"><p>Checking your link…</p></AuthShell>;
  if (!user) return <AuthShell title="Link expired"><Msg kind="error">This reset link is invalid or expired.</Msg><Link className="btn-primary w-full mt-4" to="/forgot-password">Request a new link</Link></AuthShell>;
  return (
    <AuthShell title="Choose a new password">
      {ok ? <Msg kind="ok">Password updated. Redirecting…</Msg> : (
        <form onSubmit={submit} className="space-y-4">
          {err && <Msg kind="error">{err}</Msg>}
          <input className="input" type="password" required minLength={8} autoComplete="new-password" placeholder="New password" value={pw} onChange={e => setPw(e.target.value)} />
          <button className="btn-primary w-full">Update password</button>
        </form>)}
    </AuthShell>
  );
}
