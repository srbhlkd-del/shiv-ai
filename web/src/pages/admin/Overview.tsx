import { useState } from "react";
import { Navigate } from "react-router-dom";
import { get } from "../../lib/api";
import { useAdmin } from "../../components/admin/AdminLayout";
import { useI18n } from "../../lib/i18n";
import { money } from "../../lib/money";
import { Bars, Err, fmt, Page, Stat, Table, useLoad } from "../../components/admin/ui";
/* eslint-disable @typescript-eslint/no-explicit-any */
export default function Overview() {
  const { can } = useAdmin();
  if (!can("analytics.read")) return <Navigate to="/admin/support" replace />;
  return <OverviewBody />;
}
function OverviewBody() {
  const { locale } = useI18n(); const [days, setDays] = useState(30);
  const { data: d, err, loading } = useLoad<any>(async () => (await get(`/admin/overview?days=${days}`)).data, [days]);
  const n = (x: unknown) => fmt(x, locale);
  return (
    <Page title="Overview" actions={<select aria-label="Period" className="input !w-auto" value={days} onChange={e => setDays(Number(e.target.value))}>{[7, 30, 90, 365].map(x => <option key={x} value={x}>Last {x} days</option>)}</select>}>
      <Err text={err} />{loading && !d && <p className="text-slate-500">Loading…</p>}
      {d && <>
        <div className="grid gap-3 grid-cols-2 lg:grid-cols-4">
          <Stat label="Total users" value={n(d.users.total)} /><Stat label="New in period" value={n(d.users.new_in_period)} />
          <Stat label="Active today / 7d / 30d" value={`${n(d.users.active_1d)} / ${n(d.users.active_7d)} / ${n(d.users.active_30d)}`} /><Stat label="Suspended" value={n(d.users.suspended)} />
          <Stat label="AI requests" value={n(d.usage.requests)} hint="in period" /><Stat label="Tokens used" value={n(d.usage.tokens)} hint="in period" />
          <Stat label="Support open / in progress" value={`${n(d.support.open)} / ${n(d.support.in_progress)}`} /><Stat label="New feedback" value={n(d.feedback.new)} hint={d.feedback.average_rating ? `average rating ${d.feedback.average_rating}` : "no ratings yet"} />
        </div>
        <div className="grid gap-4 md:grid-cols-2">
          <div className="card p-4"><h2 className="font-bold mb-2">Registrations per day</h2><Bars label="new users" data={d.registrations_by_day.map((r: any) => ({ key: r.day, value: Number(r.count) }))} /></div>
          <div className="card p-4"><h2 className="font-bold mb-2">AI requests per day</h2><Bars label="requests" data={d.usage.by_day.map((r: any) => ({ key: r.day, value: Number(r.requests) }))} /></div>
        </div>
        <div className="grid gap-4 md:grid-cols-2">
          <div><h2 className="font-bold mb-2">Usage by feature</h2><Table cols={["Feature", "Requests", "Tokens"]} rows={d.usage.by_feature.map((r: any) => [r.feature, n(r.requests), n(r.tokens)])} empty="No usage yet." /></div>
          <div><h2 className="font-bold mb-2">Usage by provider and model</h2><Table cols={["Provider", "Model", "Requests", "Tokens"]} rows={d.usage.by_provider.map((r: any) => [r.provider, r.model || "—", n(r.requests), n(r.tokens)])} empty="No usage yet." /></div>
        </div>
        <div className="grid gap-3 grid-cols-2 lg:grid-cols-5">{Object.entries(d.content).map(([k, v]) => <Stat key={k} label={k.replace("_", " ")} value={n(v)} />)}</div>
        <div className="card p-4 text-sm"><b>Users by role:</b> {Object.entries(d.users.by_role).map(([k, v]) => `${k}: ${v}`).join(" · ") || "—"}</div>
        {d.billing && <div className="card p-4 text-sm space-y-2"><h2 className="font-bold">Subscriptions and revenue</h2>
          <p>Paying/active subscribers: <b>{n(d.billing.subscribers.active_total)}</b> ({Object.entries(d.billing.subscribers.by_plan).map(([k, v]) => `${k}: ${v}`).join(", ") || "none"}) · past due: {n(d.billing.subscribers.past_due)} · staff grants: {n(d.billing.subscribers.manual_grants)} · new: {n(d.billing.subscribers.new_in_period)} · cancelled: {n(d.billing.subscribers.canceled_in_period)}</p>
          <p>Revenue in period: {d.billing.revenue_by_currency.length ? d.billing.revenue_by_currency.map((r: any) => `${money(r.paid_minor, r.currency, locale)} (${r.payments} payments${r.refunded_minor ? `, refunded ${money(r.refunded_minor, r.currency, locale)}` : ""})`).join(" · ") : "none yet"}</p>
          <p>Monthly recurring revenue: {d.billing.mrr_by_currency.length ? d.billing.mrr_by_currency.map((r: any) => money(r.mrr_minor, r.currency, locale)).join(" · ") : "none yet"} · failed payments: {n(d.billing.failed_payments_in_period)}</p>
          <p className="text-xs text-slate-500">Each currency is shown separately and is never converted. Figures come from provider-confirmed payments only.</p></div>}
      </>}
    </Page>
  );
}
