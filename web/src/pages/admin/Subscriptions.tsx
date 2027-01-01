import { useState, type FormEvent } from "react";
import { del, get, post } from "../../lib/api";
import { useAdmin } from "../../components/admin/AdminLayout";
import { Badge, Err, errText, Page, Pager, Table, useLoad, when } from "../../components/admin/ui";
import { money } from "../../lib/money";
/* eslint-disable @typescript-eslint/no-explicit-any */
const LIMIT = 25; const TONE: Record<string, any> = { active: "green", trialing: "green", past_due: "amber", canceled: "slate", expired: "slate", paused: "amber", incomplete: "amber" };
export default function Subscriptions() {
  const { can } = useAdmin(); const [status, setStatus] = useState(""); const [plan, setPlan] = useState(""); const [offset, setOffset] = useState(0); const [msg, setMsg] = useState("");
  const l = useLoad<any>(async () => { const r = await get(`/admin/subscriptions?limit=${LIMIT}&offset=${offset}${status ? `&status=${status}` : ""}${plan ? `&plan=${plan}` : ""}`); return { rows: r.data.subscriptions, total: r.data.total, more: r.page?.has_more }; }, [status, plan, offset]);
  const [g, setG] = useState({ uid: "", plan: "pro", days: 30 }); const pay = useLoad<any>(async () => (await get("/admin/billing/payments?limit=15")).data.payments, []);
  const manage = can("billing.manage");
  async function act(fn: () => Promise<unknown>, ok: string) { setMsg(""); try { await fn(); setMsg(ok); l.reload(); } catch (x) { setMsg(errText(x)); } }
  const grant = (e: FormEvent) => { e.preventDefault(); act(() => post(`/admin/subscriptions/${g.uid.trim()}/grant`, { plan: g.plan, days: g.days }), "Plan granted."); };
  return (
    <Page title="Subscriptions" actions={<div className="flex gap-2"><select className="input !w-auto" aria-label="Status" value={status} onChange={e => { setStatus(e.target.value); setOffset(0); }}><option value="">Any status</option>{["active", "trialing", "past_due", "paused", "canceled", "expired", "incomplete"].map(s => <option key={s}>{s}</option>)}</select>
      <select className="input !w-auto" aria-label="Plan" value={plan} onChange={e => { setPlan(e.target.value); setOffset(0); }}><option value="">Any plan</option><option>pro</option><option>premium</option></select></div>}>
      <Err text={l.err} />{msg && <p role="status" className="text-sm">{msg}</p>}
      <Table cols={["User", "Plan", "Status", "Price", "Provider", "Period end", ""]} empty={l.loading ? "Loading…" : "No subscriptions."}
        rows={(l.data?.rows ?? []).map((s: any) => [<span><b>{s.email ?? s.user_id}</b><br /><span className="text-xs text-slate-500">{s.user_id}</span></span>, s.plan_id, <Badge tone={TONE[s.status]}>{s.status}</Badge>, s.amount_minor ? `${money(s.amount_minor, s.currency)} / ${s.interval}` : "—", s.provider, <span>{when(s.current_period_end)}{s.cancel_at_period_end && <Badge tone="amber">cancels</Badge>}</span>,
          manage ? (s.provider === "manual" ? <button className="text-xs text-red-600" onClick={() => confirm("Remove this staff-granted plan?") && act(() => del(`/admin/subscriptions/${s.user_id}/grant`), "Grant removed.")}>Revoke</button>
            : ["active", "trialing", "past_due"].includes(s.status) && !s.cancel_at_period_end ? <button className="text-xs text-red-600" onClick={() => confirm("Cancel this paying subscription at the end of the period?") && act(() => post(`/admin/subscriptions/${s.user_id}/cancel`, {}), "Cancellation scheduled.")}>Cancel</button> : null) : null])} />
      <Pager offset={offset} limit={LIMIT} more={!!l.data?.more} onChange={setOffset} />
      {manage && <form onSubmit={grant} className="card p-4 flex flex-wrap gap-2 items-end"><div className="w-full"><b>Grant a plan without payment</b> <span className="text-xs text-slate-500">(support cases; recorded in the audit log; not counted as revenue)</span></div>
        <input className="input flex-1 min-w-[260px]" required placeholder="User id" value={g.uid} onChange={e => setG({ ...g, uid: e.target.value })} />
        <select className="input !w-auto" aria-label="Plan to grant" value={g.plan} onChange={e => setG({ ...g, plan: e.target.value })}><option>pro</option><option>premium</option></select>
        <label className="text-sm">Days<input className="input !w-24" type="number" min={1} max={366} value={g.days} onChange={e => setG({ ...g, days: Number(e.target.value) })} /></label><button className="btn-primary">Grant</button></form>}
      <h2 className="font-bold">Recent payments</h2>
      <Table cols={["When", "Provider", "Amount", "Status", "Invoice"]} empty={pay.loading ? "Loading…" : "No payments yet."} rows={(pay.data ?? []).map((p: any) => [when(p.paid_at ?? p.created_at), p.provider, money(p.amount_minor, p.currency), <Badge tone={p.status === "paid" ? "green" : p.status === "failed" ? "red" : "slate"}>{p.status}</Badge>, p.invoice_number ?? "—"])} />
    </Page>);
}
