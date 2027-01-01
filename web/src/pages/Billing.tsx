import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ApiError, download, get, post, publicGet } from "../lib/api";
import { useI18n } from "../lib/i18n";
import { money } from "../lib/money";
/* eslint-disable @typescript-eslint/no-explicit-any */
const when = (s?: string | null, l = "en-IN") => (s ? new Date(s).toLocaleDateString(l, { dateStyle: "medium" }) : "—");
export default function Billing() {
  const { locale } = useI18n(); const [q, setQ] = useSearchParams(); const [b, setB] = useState<any>(null); const [pays, setPays] = useState<any[]>([]); const [plans, setPlans] = useState<any[]>([]);
  const [err, setErr] = useState(""); const [ok, setOk] = useState(""); const [busy, setBusy] = useState(false); const [waiting, setWaiting] = useState(false); const [timedOut, setTimedOut] = useState(false); const tries = useRef(0);
  const load = useCallback(async () => {
    try { const [s, p] = await Promise.all([get("/billing"), get("/billing/payments?limit=20")]); setB(s.data); setPays(p.data.payments); return s.data; }
    catch (x) { setErr(x instanceof ApiError ? x.message : "Could not load billing."); return null; }
  }, []);
  useEffect(() => { load(); publicGet("/plans").then(d => setPlans(d.plans)).catch(() => {}); }, [load]);
  // After checkout we ONLY wait for the server to report the plan (it changes when the signed webhook arrives).
  const returning = q.get("checkout") === "success" || q.get("checkout") === "processing";
  useEffect(() => {
    if (!returning || b?.active) { setWaiting(false); return; }
    setWaiting(true); const t = setInterval(async () => { tries.current += 1; const d = await load(); if (d?.active) { clearInterval(t); setWaiting(false); setQ({}, { replace: true }); } else if (tries.current >= 20) { clearInterval(t); setWaiting(false); setTimedOut(true); } }, 3000);
    return () => clearInterval(t);
  }, [returning, b?.active, load, setQ]);
  async function act(path: string, body: Record<string, unknown>, done: string) {
    setErr(""); setOk(""); setBusy(true);
    try { const { data } = await post(path, body); setOk(data.note || done); await load(); } catch (x) { setErr(x instanceof ApiError ? x.message : "Something went wrong."); } finally { setBusy(false); }
  }
  const sub = b?.subscription; const paid = b?.active;
  return (
    <div className="mx-auto max-w-3xl px-4 py-8 space-y-5">
      <h1 className="text-2xl font-extrabold">Billing</h1>
      {q.get("checkout") === "cancel" && <p role="status" className="text-sm text-slate-500">Checkout was cancelled. You have not been charged.</p>}
      {waiting && <p role="status" className="card p-3 text-sm animate-pulse">Waiting for the payment provider to confirm your payment… this usually takes a few seconds.</p>}
      {timedOut && !paid && <p role="status" className="card p-3 text-sm text-amber-700">We have not received the confirmation yet. If you were charged, your plan will appear shortly. If it does not, <Link className="text-brand" to="/app/support">contact support</Link> with your payment receipt.</p>}
      {err && <p role="alert" className="text-sm text-red-600">{err}</p>}{ok && <p role="status" className="text-sm text-emerald-600">{ok}</p>}
      {!b ? <p className="text-slate-500">Loading…</p> : <>
        <div className="card p-5 space-y-2">
          <div className="flex items-center justify-between flex-wrap gap-2"><div><p className="text-xs text-slate-500">Current plan</p><p className="text-2xl font-extrabold">{b.plan.name}</p></div>
            {!paid && <Link className="btn-primary" to="/pricing">See plans</Link>}</div>
          {sub && <p className="text-sm">Status: <b>{sub.status}</b>{sub.provider !== "manual" && sub.amount_minor ? <> · {money(sub.amount_minor, sub.currency, locale)} / {sub.interval}</> : null}<br />
            {sub.provider === "manual" ? "Granted by SHIV AI staff" : sub.cancel_at_period_end ? "Ends on" : "Renews on"} <b>{when(sub.current_period_end, locale)}</b>
            {sub.pending_plan_id && <><br />Changes to <b>{sub.pending_plan_id}</b> at the end of this period.</>}</p>}
          {b.renewal_notice && <p className="text-sm text-amber-700">Renews in {b.renewal_notice.days_left} day(s) for {money(b.renewal_notice.amount_minor, b.renewal_notice.currency, locale)}.</p>}
          <p className="text-sm text-slate-500">Today: {b.usage_today.requests} of {b.limits.daily_requests} AI requests · {b.usage_today.voice} of {b.limits.voice_daily} voice requests · up to {b.limits.max_documents} documents</p>
        </div>
        {paid && sub?.provider !== "manual" && (
          <div className="card p-5 space-y-3"><h2 className="font-bold">Manage subscription</h2>
            {!sub.cancel_at_period_end && <div className="flex flex-wrap gap-2 items-center"><label className="text-sm" htmlFor="chg">Change plan</label>
              <select id="chg" className="input !w-auto" defaultValue="" disabled={busy} onChange={e => { const [plan, interval] = e.target.value.split("|"); if (plan && confirm(plan === "free" ? "Cancel at the end of the period?" : `Switch to ${plan} (${interval})?`)) act("/billing/change", { plan, interval }, "Plan change requested."); e.target.value = ""; }}>
                <option value="" disabled>Choose…</option>{plans.flatMap(p => p.id === "free" ? [<option key="free" value="free|month">Free (cancel at period end)</option>] : p.prices.filter((x: any) => x.currency === sub.currency).map((x: any) => <option key={p.id + x.interval} value={`${p.id}|${x.interval}`} disabled={p.id === sub.plan_id && x.interval === sub.interval}>{p.name} · {money(x.amount_minor, x.currency, locale)} / {x.interval}</option>))}</select></div>}
            <div className="flex flex-wrap gap-2">
              {sub.cancel_at_period_end ? <button className="btn-ghost" disabled={busy} onClick={() => act("/billing/resume", {}, "Subscription resumed.")}>Resume subscription</button>
                : <button className="btn-ghost text-red-600" disabled={busy} onClick={() => confirm("Cancel at the end of the current period? You keep your plan until then.") && act("/billing/cancel", {}, "Cancellation scheduled.")}>Cancel subscription</button>}
              {b.can_manage_payment_method && <button className="btn-ghost" disabled={busy} onClick={async () => { try { const { data } = await post("/billing/portal", {}); window.location.assign(data.url); } catch (x) { setErr(x instanceof ApiError ? x.message : "Failed"); } }}>Update payment method</button>}
            </div></div>)}
        <div className="card p-5"><h2 className="font-bold mb-2">Payment history</h2>
          {pays.length === 0 ? <p className="text-sm text-slate-500">No payments yet.</p> : <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="text-left text-xs text-slate-500"><th className="p-1">Date</th><th>Description</th><th>Amount</th><th>Status</th><th /></tr></thead>
            <tbody>{pays.map(p => <tr key={p.id} className="border-t border-slate-200/70 dark:border-white/10"><td className="p-1">{when(p.paid_at ?? p.created_at, locale)}</td><td>{p.description}</td><td>{money(p.amount_minor, p.currency, locale)}</td><td>{p.status}</td>
              <td>{p.invoice_number && (p.status === "paid" || p.status === "refunded") && <button className="text-brand" onClick={() => download(`/billing/invoices/${p.id}`, `${p.invoice_number}.pdf`).catch(x => setErr(x.message))}>Invoice</button>}</td></tr>)}</tbody></table></div>}
        </div></>}
    </div>);
}
