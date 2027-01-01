import { useState, type FormEvent } from "react";
import { get, patch, post } from "../../lib/api";
import { useAdmin } from "../../components/admin/AdminLayout";
import { Badge, Err, errText, Page, Pager, Table, useLoad, when } from "../../components/admin/ui";
/* eslint-disable @typescript-eslint/no-explicit-any */
const LIMIT = 25; const TONE: Record<string, any> = { open: "amber", in_progress: "slate", resolved: "green", closed: "slate" };
export default function Support() {
  const { me } = useAdmin(); const [status, setStatus] = useState("open"); const [offset, setOffset] = useState(0); const [sel, setSel] = useState<string | null>(null); const [reply, setReply] = useState(""); const [msg, setMsg] = useState("");
  const list = useLoad<any>(async () => { const r = await get(`/admin/support?limit=${LIMIT}&offset=${offset}${status ? `&status=${status}` : ""}`); return { rows: r.data.requests, more: r.page?.has_more }; }, [status, offset]);
  const one = useLoad<any>(async () => (sel ? (await get(`/admin/support/${sel}`)).data : null), [sel]);
  async function act(fn: () => Promise<unknown>) { setMsg(""); try { await fn(); list.reload(); one.reload(); } catch (x) { setMsg(errText(x)); } }
  async function send(e: FormEvent) { e.preventDefault(); if (!reply.trim()) return; await act(async () => { await post(`/admin/support/${sel}/reply`, { message: reply.trim() }); setReply(""); }); }
  const r = one.data;
  return (
    <Page title="Support requests" actions={<select className="input !w-auto" aria-label="Status filter" value={status} onChange={e => { setStatus(e.target.value); setOffset(0); }}><option value="">All</option>{["open", "in_progress", "resolved", "closed"].map(s => <option key={s}>{s}</option>)}</select>}>
      <Err text={list.err || msg} />
      <div className="grid gap-4 lg:grid-cols-[1fr_420px]">
        <div className="space-y-2"><Table cols={["Subject", "User", "Status", "Priority", "Updated"]} empty={list.loading ? "Loading…" : "No requests."}
          rows={(list.data?.rows ?? []).map((x: any) => [<button className="text-left text-brand" onClick={() => setSel(x.id)}>{x.subject}</button>, x.user_name ?? x.user_id.slice(0, 8), <Badge tone={TONE[x.status]}>{x.status}</Badge>, x.priority, when(x.updated_at)])} />
          <Pager offset={offset} limit={LIMIT} more={!!list.data?.more} onChange={setOffset} /></div>
        <aside className="card p-4 text-sm space-y-3 h-fit">
          {!r ? <p className="text-slate-500">Select a request.</p> : <>
            <h2 className="font-bold">{r.subject}</h2>
            <div className="flex flex-wrap gap-2 items-center">
              <select className="input !w-auto !py-1" aria-label="Status" value={r.status} onChange={e => act(() => patch(`/admin/support/${r.id}`, { status: e.target.value }))}>{["open", "in_progress", "resolved", "closed"].map(s => <option key={s}>{s}</option>)}</select>
              <select className="input !w-auto !py-1" aria-label="Priority" value={r.priority} onChange={e => act(() => patch(`/admin/support/${r.id}`, { priority: e.target.value }))}>{["low", "normal", "high"].map(s => <option key={s}>{s}</option>)}</select>
              {r.assigned_to !== me.id && <button className="btn-ghost !py-1" onClick={() => act(() => patch(`/admin/support/${r.id}`, { assigned_to: me.id }))}>Assign to me</button>}
            </div>
            <div className="space-y-2 max-h-80 overflow-y-auto">{r.messages.map((m: any) => <div key={m.id} className={`rounded-lg p-2 whitespace-pre-wrap ${m.is_staff ? "bg-brand/10" : "bg-slate-100 dark:bg-white/10"}`} dir="auto"><p className="text-xs text-slate-500">{m.is_staff ? "Staff" : "User"} · {when(m.created_at)}</p>{m.body}</div>)}</div>
            {r.status !== "closed" ? <form onSubmit={send} className="space-y-2"><textarea className="input" rows={3} maxLength={5000} placeholder="Write a reply…" value={reply} onChange={e => setReply(e.target.value)} /><button className="btn-primary w-full" disabled={!reply.trim()}>Send reply</button></form> : <p className="text-slate-500">Closed. Reopen it by changing the status.</p>}
          </>}
        </aside>
      </div>
    </Page>
  );
}
