import { useState, type FormEvent } from "react";
import { del, get, patch, post } from "../../lib/api";
import { useAdmin } from "../../components/admin/AdminLayout";
import { Badge, Err, errText, Page, Table, useLoad } from "../../components/admin/ui";
import { money } from "../../lib/money";
/* eslint-disable @typescript-eslint/no-explicit-any */
const KEYS: [string, string, "int" | "bool"][] = [["daily_requests", "AI requests per day", "int"], ["max_documents", "Max documents", "int"], ["max_file_mb", "Max file size (MB)", "int"], ["voice_daily", "Server voice requests per day", "int"], ["advanced_models", "Advanced models", "bool"]];
export default function BillingPlans() {
  const { can } = useAdmin(); const edit = can("billing.manage"); const l = useLoad<any>(async () => (await get("/admin/billing/plans")).data, []); const [msg, setMsg] = useState(""); const [draft, setDraft] = useState<Record<string, any>>({});
  const [np, setNp] = useState({ plan: "pro", interval: "month", currency: "INR", amount: "", provider: "razorpay" });
  async function act(fn: () => Promise<unknown>, ok: string) { setMsg(""); try { await fn(); setMsg(ok); setDraft({}); l.reload(); } catch (x) { setMsg(errText(x)); } }
  const d = l.data; const paid = (d?.plans ?? []).filter((p: any) => p.id !== "free");
  const addPrice = (e: FormEvent) => { e.preventDefault(); const major = Number(np.amount); if (!(major > 0)) return setMsg("Enter an amount greater than zero."); if (!confirm(`Create a ${np.currency} ${major} / ${np.interval} price for ${np.plan} at ${np.provider}? It is created at the provider and used for NEW checkouts.`)) return;
    act(() => post("/admin/billing/prices", { plan: np.plan, interval: np.interval, currency: np.currency, amount_minor: Math.round(major * 100), provider: np.provider }), "Price created."); };
  return (
    <Page title="Pricing and plans"><Err text={l.err} />{msg && <p role="status" className="text-sm">{msg}</p>}
      {d && <><p className="text-sm text-slate-500">Providers configured on the server: <b>{d.providers_configured.join(", ") || "none"}</b>. {!edit && "Read-only: only a super admin can change plans and prices."}</p>
        <h2 className="font-bold">Plan limits</h2>
        <div className="grid gap-3 md:grid-cols-3">{d.plans.map((p: any) => (
          <div key={p.id} className="card p-4 text-sm space-y-2"><div className="flex justify-between"><b>{p.name}</b>{!p.active && <Badge tone="red">inactive</Badge>}</div>
            {KEYS.map(([k, label, t]) => { const v = draft[p.id] && k in draft[p.id] ? draft[p.id][k] : p.limits[k];
              return <label key={k} className="flex items-center justify-between gap-2">{label}{t === "bool" ? <input type="checkbox" aria-label={`${p.id} ${k}`} disabled={!edit} checked={!!v} onChange={e => setDraft({ ...draft, [p.id]: { ...(draft[p.id] ?? {}), [k]: e.target.checked } })} />
                : <input className="input !w-24 !py-1" type="number" aria-label={`${p.id} ${k}`} disabled={!edit} placeholder={p.id === "free" && k === "daily_requests" ? "setting" : ""} value={v ?? ""} onChange={e => setDraft({ ...draft, [p.id]: { ...(draft[p.id] ?? {}), [k]: e.target.value === "" ? null : Number(e.target.value) } })} />}</label>; })}
            {edit && <div className="flex gap-2"><button className="btn-primary !py-1" disabled={!draft[p.id]} onClick={() => act(() => patch(`/admin/billing/plans/${p.id}`, { limits: draft[p.id] }), `Saved ${p.name}.`)}>Save limits</button>
              {p.id !== "free" && <button className="btn-ghost !py-1" onClick={() => act(() => patch(`/admin/billing/plans/${p.id}`, { active: !p.active }), p.active ? "Plan hidden." : "Plan shown.")}>{p.active ? "Hide plan" : "Show plan"}</button>}</div>}
            {p.id === "free" && <p className="text-xs text-slate-500">Leave "AI requests per day" empty to use the System settings value.</p>}</div>))}</div>
        <h2 className="font-bold">Prices</h2>
        <Table cols={["Plan", "Period", "Price", "Provider", "Status", ""]} empty="No prices set yet. Plans cannot be bought until you add a price." rows={d.prices.map((p: any) => [p.plan_id, p.interval, money(p.amount_minor, p.currency), p.provider, p.active ? <Badge tone="green">active</Badge> : <Badge>retired</Badge>,
          edit && p.active ? <button className="text-xs text-red-600" onClick={() => confirm("Stop offering this price? Existing subscribers keep it.") && act(() => del(`/admin/billing/prices/${p.id}`), "Price retired.")}>Retire</button> : null])} />
        {edit && <form onSubmit={addPrice} className="card p-4 flex flex-wrap gap-2 items-end"><div className="w-full"><b>Set a price</b> <span className="text-xs text-slate-500">Prices cannot be edited at the providers: a new price replaces the active one for new checkouts.</span></div>
          <select className="input !w-auto" aria-label="Plan" value={np.plan} onChange={e => setNp({ ...np, plan: e.target.value })}>{paid.map((p: any) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
          <select className="input !w-auto" aria-label="Period" value={np.interval} onChange={e => setNp({ ...np, interval: e.target.value })}><option value="month">monthly</option><option value="year">yearly</option></select>
          <select className="input !w-auto" aria-label="Currency" value={np.currency} onChange={e => setNp({ ...np, currency: e.target.value })}>{d.currencies.map((c: string) => <option key={c}>{c}</option>)}</select>
          <input className="input !w-32" aria-label="Amount" inputMode="decimal" placeholder="Amount" value={np.amount} onChange={e => setNp({ ...np, amount: e.target.value })} />
          <select className="input !w-auto" aria-label="Provider" value={np.provider} onChange={e => setNp({ ...np, provider: e.target.value })}>{["razorpay", "stripe"].map(p => <option key={p} disabled={!d.providers_configured.includes(p)}>{p}</option>)}</select><button className="btn-primary">Create price</button></form>}</>}
    </Page>);
}
