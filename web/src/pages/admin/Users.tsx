import { useState } from "react";
import { get, patch } from "../../lib/api";
import { useAdmin } from "../../components/admin/AdminLayout";
import { Badge, Err, errText, fmt, Page, Pager, Table, useLoad, when } from "../../components/admin/ui";
/* eslint-disable @typescript-eslint/no-explicit-any */
const ROLES = ["user", "support", "admin", "super_admin"]; const LIMIT = 25;
export default function Users() {
  const { can, me } = useAdmin(); const [q, setQ] = useState(""); const [role, setRole] = useState(""); const [susp, setSusp] = useState(""); const [offset, setOffset] = useState(0); const [sel, setSel] = useState<string | null>(null); const [msg, setMsg] = useState("");
  const qs = `/admin/users?limit=${LIMIT}&offset=${offset}${q.trim() ? `&q=${encodeURIComponent(q.trim())}` : ""}${role ? `&role=${role}` : ""}${susp ? `&suspended=${susp}` : ""}`;
  const list = useLoad<any>(async () => { const r = await get(qs); return { ...r.data, more: r.page?.has_more }; }, [qs]);
  const detail = useLoad<any>(async () => (sel ? (await get(`/admin/users/${sel}`)).data : null), [sel]);
  async function act(fn: () => Promise<unknown>, ok: string) { setMsg(""); try { await fn(); setMsg(ok); list.reload(); detail.reload(); } catch (x) { setMsg(errText(x)); } }
  const u = detail.data;
  return (
    <Page title="Users">
      <div className="card p-3 flex flex-wrap gap-2">
        <input className="input flex-1 min-w-[200px]" type="search" placeholder="Search email, name or user id" value={q} onChange={e => { setQ(e.target.value); setOffset(0); }} aria-label="Search users" />
        <select className="input !w-auto" aria-label="Role" value={role} onChange={e => { setRole(e.target.value); setOffset(0); }}><option value="">All roles</option>{ROLES.map(r => <option key={r}>{r}</option>)}</select>
        <select className="input !w-auto" aria-label="Status" value={susp} onChange={e => { setSusp(e.target.value); setOffset(0); }}><option value="">Any status</option><option value="false">Active</option><option value="true">Suspended</option></select>
      </div>
      <Err text={list.err} />{msg && <p role="status" className="text-sm">{msg}</p>}
      <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
        <div className="space-y-2">
          <Table cols={["User", "Role", "Status", "30-day requests", "Joined"]} empty={list.loading ? "Loading…" : "No users match."}
            rows={(list.data?.users ?? []).map((x: any) => [<button className="text-left text-brand" onClick={() => setSel(x.id)}>{x.email ?? x.id}<br /><span className="text-xs text-slate-500">{x.full_name ?? ""}</span></button>, x.role, x.is_suspended ? <Badge tone="red">suspended</Badge> : <Badge tone="green">active</Badge>, fmt(x.requests_30d), when(x.created_at)])} />
          <div className="flex justify-between items-center"><Pager offset={offset} limit={LIMIT} more={!!list.data?.more} onChange={setOffset} /><span className="text-xs text-slate-500">{list.data?.total ?? 0} users</span></div>
        </div>
        <aside className="card p-4 text-sm space-y-2 h-fit" aria-live="polite">
          {!sel ? <p className="text-slate-500">Select a user. Conversations and documents are never shown to staff.</p> : detail.loading ? <p>Loading…</p> : u && <>
            <h2 className="font-bold break-all">{u.email}</h2><p className="text-xs text-slate-500 break-all">{u.id}</p>
            <p>Name: {u.full_name ?? "—"}<br />Role: <b>{u.role}</b> {u.is_suspended && <Badge tone="red">suspended</Badge>}<br />Last sign-in: {when(u.last_sign_in_at)}</p>
            <p>Conversations: {u.counts?.conversations ?? 0} · Documents: {u.counts?.documents ?? 0}<br />Quiz attempts: {u.counts?.quiz_attempts ?? 0} · Open support: {u.counts?.support_open ?? 0}<br />30-day requests: {fmt(u.usage_30d?.totals?.requests)} · tokens: {fmt(u.usage_30d?.totals?.tokens)}</p>
            {u.id !== me.id && can("users.suspend") && <button className={`btn w-full ${u.is_suspended ? "btn-ghost" : "bg-red-600 text-white"}`} onClick={() => {
              const reason = u.is_suspended ? undefined : prompt("Reason for suspension (recorded in the audit log)") ?? null; if (reason === null) return;
              act(() => patch(`/admin/users/${u.id}/suspension`, { suspended: !u.is_suspended, ...(reason ? { reason } : {}) }), u.is_suspended ? "User unsuspended." : "User suspended."); }}>{u.is_suspended ? "Unsuspend" : "Suspend"}</button>}
            {u.id !== me.id && can("roles.manage") && <label className="block">Change role<select className="input mt-1" value={u.role} onChange={e => confirm(`Change role to ${e.target.value}?`) && act(() => patch(`/admin/users/${u.id}/role`, { role: e.target.value }), "Role changed.")}>{ROLES.map(r => <option key={r}>{r}</option>)}</select></label>}
            {u.id === me.id && <p className="text-xs text-slate-500">This is your own account.</p>}
          </>}
        </aside>
      </div>
    </Page>
  );
}
