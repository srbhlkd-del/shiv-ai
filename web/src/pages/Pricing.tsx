import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { ApiError, post, publicGet } from "../lib/api";
import { useI18n } from "../lib/i18n";
import { intervalLabel, money } from "../lib/money";
import { openRazorpay } from "../lib/razorpay";
/* eslint-disable @typescript-eslint/no-explicit-any */
const LIMIT_LABELS: [string, (v: any) => string][] = [["daily_requests", v => `${v} AI requests per day`], ["max_documents", v => `Up to ${v} documents`], ["max_file_mb", v => `Files up to ${v} MB`], ["voice_daily", v => `${v} server voice requests per day`], ["advanced_models", v => (v ? "Advanced AI models where available" : "Standard AI models")]];

export default function Pricing() {
  const { user } = useAuth(); const nav = useNavigate(); const { locale } = useI18n();
  const [data, setData] = useState<any>(null); const [err, setErr] = useState(""); const [interval, setIntervalV] = useState<"month" | "year">("month"); const [currency, setCurrency] = useState(""); const [busy, setBusy] = useState("");
  useEffect(() => { publicGet("/plans").then(d => { setData(d); setCurrency(d.currencies[0] ?? ""); }).catch(x => setErr(x instanceof ApiError ? x.message : "Could not load plans.")); }, []);
  const hasYear = useMemo(() => !!data?.plans.some((p: any) => p.prices.some((x: any) => x.interval === "year" && x.currency === currency)), [data, currency]);
  async function choose(plan: any) {
    setErr("");
    if (!user) return nav("/register", { state: { plan: plan.id } });
    setBusy(plan.id);
    try {
      const { data: r } = await post("/billing/checkout", { plan: plan.id, interval, currency });
      if (r.provider === "stripe") window.location.assign(r.checkout_url);
      else await openRazorpay(r, () => nav("/app/billing?checkout=processing"), () => setBusy(""));
    } catch (x) { setErr(x instanceof ApiError ? (x.code === "already_subscribed" ? "You already have a subscription. Open Billing to change it." : x.message) : x instanceof Error ? x.message : "Could not start checkout."); setBusy(""); }
  }
  return (
    <div className="mx-auto max-w-5xl px-4 py-12">
      <h1 className="text-3xl font-extrabold text-center">Plans</h1>
      <p className="text-center text-slate-500 mt-2">Start free. Upgrade when you need more. Cancel any time; you keep your plan until the period you paid for ends.</p>
      {data && !data.payments_enabled && <p className="text-center text-amber-600 mt-3 text-sm">Online payments are not enabled on this server yet.</p>}
      {err && <p role="alert" className="text-center text-red-600 mt-4">{err}</p>}
      {data && data.currencies.length > 0 && (
        <div className="mt-6 flex flex-wrap justify-center gap-3 items-center">
          <div role="group" aria-label="Billing period" className="inline-flex rounded-xl border border-slate-300 dark:border-slate-600 overflow-hidden">
            {(["month", "year"] as const).map(i => <button key={i} aria-pressed={interval === i} disabled={i === "year" && !hasYear} onClick={() => setIntervalV(i)} className={`px-4 py-1.5 text-sm ${interval === i ? "bg-brand text-white" : ""} disabled:opacity-40`}>{i === "month" ? "Monthly" : "Yearly"}</button>)}</div>
          <select className="input !w-auto" aria-label="Currency" value={currency} onChange={e => { setCurrency(e.target.value); setIntervalV("month"); }}>{data.currencies.map((c: string) => <option key={c}>{c}</option>)}</select>
        </div>)}
      <div className="mt-8 grid gap-4 md:grid-cols-3">{(data?.plans ?? []).map((p: any) => {
        const price = p.prices.find((x: any) => x.interval === interval && x.currency === currency);
        return (<div key={p.id} className="card p-6 flex flex-col"><h2 className="text-xl font-bold">{p.name}</h2><p className="text-sm text-slate-500">{p.description}</p>
          <p className="mt-3 text-3xl font-extrabold">{p.id === "free" ? "Free" : price ? <>{money(price.amount_minor, price.currency, locale)}<span className="text-sm font-normal text-slate-500"> / {intervalLabel(price.interval)}</span></> : <span className="text-base font-normal text-slate-500">Price not available</span>}</p>
          <ul className="mt-4 space-y-1 text-sm list-disc pl-5 flex-1">{LIMIT_LABELS.filter(([k]) => p.limits[k] !== undefined && p.limits[k] !== null).map(([k, f]) => <li key={k}>{f(p.limits[k])}</li>)}{p.features.map((f: string) => <li key={f}>{f}</li>)}</ul>
          {p.id === "free" ? <Link to={user ? "/app" : "/register"} className="btn-ghost w-full mt-6">{user ? "Go to dashboard" : "Get started free"}</Link>
            : <button className="btn-primary w-full mt-6" disabled={!price || !data.payments_enabled || busy === p.id} onClick={() => choose(p)}>{busy === p.id ? "Opening checkout…" : !user ? "Sign up to subscribe" : price ? `Choose ${p.name}` : "Not available"}</button>}
        </div>);
      })}</div>
      <p className="text-xs text-slate-500 text-center mt-6">Payments are handled by Stripe and Razorpay. SHIV AI never sees your card number. Your plan activates when the payment provider confirms the payment.</p>
    </div>);
}
