import { useState, type FormEvent } from "react";
import { del, get, patch, post } from "../../lib/api";
import { useAdmin } from "../../components/admin/AdminLayout";
import { Badge, Err, errText, Page, Table, useLoad, when } from "../../components/admin/ui";
/* eslint-disable @typescript-eslint/no-explicit-any */
export default function Announcements() {
  const { can } = useAdmin(); const l = useLoad<any[]>(async () => (await get("/admin/announcements")).data.announcements, []);
  const [f, setF] = useState({ title: "", body: "", level: "info", ends: "" }); const [msg, setMsg] = useState("");
  const manage = can("announcements.manage");
  async function act(fn: () => Promise<unknown>) { setMsg(""); try { await fn(); l.reload(); } catch (x) { setMsg(errText(x)); } }
  const create = (e: FormEvent) => { e.preventDefault(); act(async () => { await post("/admin/announcements", { title: f.title, body: f.body, level: f.level, ...(f.ends ? { ends_at: new Date(f.ends).toISOString() } : {}) }); setF({ title: "", body: "", level: "info", ends: "" }); }); };
  return (
    <Page title="Announcements">
      {manage ? <form onSubmit={create} className="card p-4 grid gap-2 sm:grid-cols-2">
        <input className="input sm:col-span-2" required maxLength={120} placeholder="Title" value={f.title} onChange={e => setF({ ...f, title: e.target.value })} />
        <textarea className="input sm:col-span-2" required rows={2} maxLength={1000} placeholder="Message shown to all signed-in users (plain text)" value={f.body} onChange={e => setF({ ...f, body: e.target.value })} />
        <select className="input" aria-label="Level" value={f.level} onChange={e => setF({ ...f, level: e.target.value })}><option>info</option><option>warning</option><option>success</option></select>
        <label className="text-sm">Hide after (optional)<input className="input" type="datetime-local" value={f.ends} onChange={e => setF({ ...f, ends: e.target.value })} /></label>
        <button className="btn-primary w-fit">Publish now</button></form> : <p className="text-sm text-slate-500">Your role can view announcements but not change them.</p>}
      <Err text={l.err || msg} />
      <Table cols={["Title", "Level", "Status", "From", "Until", ""]} empty={l.loading ? "Loading…" : "No announcements."}
        rows={(l.data ?? []).map(a => [<div><b>{a.title}</b><p className="text-xs text-slate-500" dir="auto">{a.body}</p></div>, a.level, a.active ? <Badge tone="green">active</Badge> : <Badge>off</Badge>, when(a.starts_at), when(a.ends_at),
          manage ? <div className="flex gap-2"><button className="text-brand text-xs" onClick={() => act(() => patch(`/admin/announcements/${a.id}`, { active: !a.active }))}>{a.active ? "Turn off" : "Turn on"}</button><button className="text-red-600 text-xs" onClick={() => confirm("Delete this announcement?") && act(() => del(`/admin/announcements/${a.id}`))}>Delete</button></div> : null])} />
    </Page>
  );
}
