import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import AuthShell, { Msg } from "../components/AuthShell";
import { useAuth } from "../context/AuthContext";
export default function ForgotPassword() {
  const { sendReset } = useAuth();
  const [email, setEmail] = useState(""); const [sent, setSent] = useState(false); const [err, setErr] = useState("");
  async function submit(e: FormEvent) {
    e.preventDefault(); setErr("");
    try { await sendReset(email.trim()); setSent(true); } catch (x) { setErr(x instanceof Error ? x.message : "Failed"); }
  }
  return (
    <AuthShell title="Reset password" subtitle="We will email you a reset link.">
      {sent ? <Msg kind="ok">If an account exists for {email}, a reset link is on its way.</Msg> : (
        <form onSubmit={submit} className="space-y-4">
          {err && <Msg kind="error">{err}</Msg>}
          <input className="input" type="email" required placeholder="Email" value={email} onChange={e => setEmail(e.target.value)} />
          <button className="btn-primary w-full">Send reset link</button>
        </form>)}
      <p className="mt-4 text-sm text-center"><Link to="/login" className="text-brand">Back to login</Link></p>
    </AuthShell>
  );
}
