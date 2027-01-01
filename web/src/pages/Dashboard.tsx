import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { get } from "../lib/api";
import { LANGUAGES, SECTIONS } from "../lib/constants";
import { useI18n } from "../lib/i18n";
/* eslint-disable @typescript-eslint/no-explicit-any */
export default function Dashboard() {
  const { user } = useAuth(); const nav = useNavigate(); const { t, locale } = useI18n();
  const [q, setQ] = useState(""); const [convs, setConvs] = useState<any[] | null>(null); const [usage, setUsage] = useState<any>(null); const [weak, setWeak] = useState<any[]>([]); const [err, setErr] = useState("");
  const [plan, setPlan] = useState("Free");
  const [language, setLanguage] = useState(localStorage.getItem("language") || "auto");
  const name = (user?.user_metadata?.full_name as string | undefined) || user?.email?.split("@")[0];
  useEffect(() => {
    get("/conversations?limit=5").then(r => setConvs(r.data.conversations)).catch(x => { setErr(x.message); setConvs([]); });
    get("/usage?days=30").then(r => setUsage(r.data)).catch(() => setUsage(null));
    get("/billing").then(r => setPlan(r.data.plan.name)).catch(() => {});
    get("/study/weak-topics").then(r => setWeak(r.data.weak)).catch(() => setWeak([]));
  }, []);
  function go(e: FormEvent) { e.preventDefault(); if (!q.trim()) return; localStorage.setItem("language", language); nav("/app/chat/teacher", { state: { initial: q.trim() } }); }
  return (
    <div className="mx-auto max-w-5xl px-4 py-8 space-y-6">
      <div><h1 className="text-2xl sm:text-3xl font-extrabold">{t("hello")}, {name} 👋</h1><p className="text-slate-500">{t("sub")}</p></div>
      <form onSubmit={go} className="card p-4 flex flex-col sm:flex-row gap-3">
        <input className="input flex-1" placeholder={t("placeholder")} maxLength={4000} value={q} onChange={e => setQ(e.target.value)} aria-label="Question" />
        <select className="input sm:w-48" value={language} onChange={e => setLanguage(e.target.value)} aria-label="Language"><option value="auto">Same as my question</option>{LANGUAGES.map(l => <option key={l}>{l}</option>)}</select>
        <button className="btn-primary">{t("ask")}</button><Link to="/app/voice" className="btn-ghost">🎙️ {t("voice")}</Link>
      </form>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[...SECTIONS.map(s => ({ to: `/app/chat/${s.id}`, title: s.label, text: s.hint.split(".")[0] })), { to: "/app/documents", title: "Document AI", text: "Upload files, ask questions, make notes and quizzes" }, { to: "/app/quiz", title: "Quizzes", text: "Practice and find weak topics" }, { to: "/app/translate", title: t("translate"), text: "Translate explanations, keep math intact" }, { to: "/app/saved", title: "Saved", text: "Your saved answers and notes" }]
          .map(c => <Link key={c.to} to={c.to} className="card p-4 hover:border-brand transition"><h3 className="font-bold">{c.title}</h3><p className="text-sm text-slate-500 mt-1">{c.text}</p></Link>)}
      </div>
      <div className="grid gap-4 md:grid-cols-3">
        <div className="card p-5 md:col-span-2"><h2 className="font-bold mb-3">{t("recent")}</h2>
          {err && <p className="text-sm text-red-600">{err}</p>}
          {convs === null ? <p className="text-sm text-slate-500">Loading…</p> : convs.length === 0 ? <p className="text-sm text-slate-500">No conversations yet. Ask your first question above.</p> :
            <ul className="divide-y divide-slate-200/70 dark:divide-white/10">{convs.map(c => <li key={c.id}><Link className="block py-2 hover:text-brand" to={`/app/chat/${["teacher", "math", "explain", "coding", "study", "writing", "research"].includes(c.section) ? c.section : "teacher"}`} state={{ open: c.id }}><span className="font-medium">{c.title}</span> <span className="text-xs text-slate-500">· {new Date(c.updated_at).toLocaleDateString(locale)}</span></Link></li>)}</ul>}</div>
        <div className="card p-5 space-y-2"><h2 className="font-bold">{t("usage")}</h2>
          {usage ? <><p className="text-sm">Today: <b>{usage.today.requests}</b> of {usage.today.daily_limit} AI requests</p><p className="text-sm">Last 30 days: <b>{usage.totals.requests}</b> requests</p><p className="text-sm">Tokens: <b>{Number(usage.totals.tokens).toLocaleString(locale)}</b></p></> : <p className="text-sm text-slate-500">Usage is unavailable right now.</p>}
          <p className="text-sm">Plan: <b>{plan}</b> · <Link to={plan === "Free" ? "/pricing" : "/app/billing"} className="text-brand">{plan === "Free" ? "Upgrade" : "Manage"}</Link></p>
          {weak.length > 0 && <div className="pt-2 border-t border-slate-200/70 dark:border-white/10"><p className="text-sm font-semibold">Weak topics</p>{weak.slice(0, 3).map(w => <p key={w.topic} className="text-sm">⚠️ {w.topic} ({w.percent}%)</p>)}<Link to="/app/quiz" className="text-sm text-brand">Practice</Link></div>}</div>
      </div>
    </div>);
}
