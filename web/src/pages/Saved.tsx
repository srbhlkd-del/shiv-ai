import { useEffect, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { ApiError, del, get, post } from "../lib/api";
/* eslint-disable @typescript-eslint/no-explicit-any */
export default function Saved() {
  const [items, setItems] = useState<any[] | null>(null); const [err, setErr] = useState(""); const [n, setN] = useState({ title: "", content: "", kind: "note" });
  const load = () => get("/saved").then(r => setItems(r.data.items)).catch(x => { setErr(x.message); setItems([]); });
  useEffect(() => { load(); }, []);
  async function add(e: React.FormEvent) { e.preventDefault(); setErr(""); try { await post("/saved", n); setN({ title: "", content: "", kind: "note" }); load(); } catch (x) { setErr(x instanceof ApiError ? x.message : "Failed"); } }
  async function remove(id: string) { try { await del(`/saved/${id}`); load(); } catch (x) { setErr(x instanceof Error ? x.message : "Failed"); } }
  return (
    <div className="mx-auto max-w-3xl px-4 py-6 space-y-4">
      <h1 className="text-2xl font-extrabold">Saved answers, notes and references</h1>
      <form onSubmit={add} className="card p-4 grid gap-2">
        <div className="flex gap-2"><select className="input !w-40" value={n.kind} onChange={e => setN({ ...n, kind: e.target.value })}><option value="note">Note</option><option value="reference">Reference</option></select>
          <input className="input flex-1" required maxLength={120} placeholder="Title" value={n.title} onChange={e => setN({ ...n, title: e.target.value })} /></div>
        <textarea className="input" required rows={3} maxLength={20000} placeholder="Content (for a reference: author, title, link — you add real sources yourself)" value={n.content} onChange={e => setN({ ...n, content: e.target.value })} />
        <button className="btn-primary w-fit">Add</button>
      </form>
      {err && <p role="alert" className="text-sm text-red-600">{err}</p>}
      {items === null ? <p className="text-slate-500">Loading…</p> : items.length === 0 ? <p className="text-slate-500">Nothing saved yet. Use "Save answer" under any AI answer.</p> :
        items.map(i => <div key={i.id} className="card p-4" dir="auto"><div className="flex justify-between"><b>{i.title}</b><span className="text-xs text-slate-500">{i.kind}{i.source ? ` · ${i.source}` : ""}</span></div>
          <div className="prose-chat text-sm"><ReactMarkdown remarkPlugins={[remarkGfm]}>{i.content}</ReactMarkdown></div><button className="text-xs text-red-600" onClick={() => remove(i.id)}>Delete</button></div>)}
    </div>);
}
