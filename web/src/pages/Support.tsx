import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ApiError, get, post } from "../lib/api";
/* eslint-disable @typescript-eslint/no-explicit-any */
export default function Support() {
  const [tab, setTab] = useState<"requests" | "new" | "feedback">("requests");
  const [list, setList] = useState<any[] | null>(null); const [open, setOpen] = useState<any>(null); const [err, setErr] = useState(""); const [ok, setOk] = useState("");
  const [n, setN] = useState({ subject: "", message: "" }); const [reply, setReply] = useState(""); const [fb, setFb] = useState({ kind: "rating", rating: 0, message: "" });
  const load = useCallback(() => get("/support?limit=50").then(r => setList(r.data.requests)).catch(x => { setErr(x.message); setList([]); }), []);
  useEffect(() => { load(); }, [load]);
  const fail = (x: unknown) => setErr(x instanceof ApiError ? x.message : "Something went wrong.");
  const show = async (id: string) => { setErr(""); try { setOpen((await get(`/support/${id}`)).data); } catch (x) { fail(x); } };
  async function create(e: FormEvent) { e.preventDefault(); setErr(""); setOk(""); try { const { data } = await post("/support", n); setN({ subject: "", message: "" }); setTab("requests"); await load(); show(data.id); setOk("Your request was sent. We will reply here."); } catch (x) { fail(x); } }
  async function send(e: FormEvent) { e.preventDefault(); setErr(""); try { await post(`/support/${open.id}/reply`, { message: reply }); setReply(""); show(open.id); load(); } catch (x) { fail(x); } }
  async function feedback(e: FormEvent) { e.preventDefault(); setErr(""); setOk(""); try { await post("/feedback", { kind: fb.kind, ...(fb.rating ? { rating: fb.rating } : {}), ...(fb.message.trim() ? { message: fb.message.trim() } : {}), page: window.location.pathname }); setFb({ kind: "rating", rating: 0, message: "" }); setOk("Thank you for your feedback."); } catch (x) { fail(x); } }
  return (
    <div className="mx-auto max-w-3xl px-4 py-6 space-y-4">
      <h1 className="text-2xl font-extrabold">Help and feedback</h1>
      <div className="flex gap-2" role="tablist">{([["requests", "My requests"], ["new", "Contact support"], ["feedback", "Send feedback"]] as const).map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} className={`btn !py-1.5 ${tab === k ? "bg-brand text-white" : "btn-ghost"}`} onClick={() => { setTab(k); setErr(""); setOk(""); }}>{l}</button>)}</div>
      {err && <p role="alert" className="text-sm text-red-600">{err}</p>}{ok && <p role="status" className="text-sm text-emerald-600">{ok}</p>}
      {tab === "new" && <form onSubmit={create} className="card p-4 space-y-3"><input className="input" required minLength={3} maxLength={150} placeholder="Subject" value={n.subject} onChange={e => setN({ ...n, subject: e.target.value })} />
        <textarea className="input" required rows={5} maxLength={5000} placeholder="Describe the problem. Do not include passwords." value={n.message} onChange={e => setN({ ...n, message: e.target.value })} /><button className="btn-primary">Send</button>
        <p className="text-xs text-slate-500">Support staff can read this message and your account email. They cannot read your conversations or documents.</p></form>}
      {tab === "feedback" && <form onSubmit={feedback} className="card p-4 space-y-3"><select className="input" aria-label="Type" value={fb.kind} onChange={e => setFb({ ...fb, kind: e.target.value })}><option value="rating">Rate SHIV AI</option><option value="bug">Report a problem</option><option value="idea">Suggest an idea</option><option value="other">Other</option></select>
        <div role="radiogroup" aria-label="Rating" className="flex gap-1">{[1, 2, 3, 4, 5].map(i => <button type="button" key={i} role="radio" aria-checked={fb.rating === i} aria-label={`${i} star${i > 1 ? "s" : ""}`} className={`text-2xl ${i <= fb.rating ? "text-amber-500" : "text-slate-300"}`} onClick={() => setFb({ ...fb, rating: fb.rating === i ? 0 : i })}>★</button>)}</div>
        <textarea className="input" rows={4} maxLength={3000} placeholder="Tell us more (optional if you gave a rating)" value={fb.message} onChange={e => setFb({ ...fb, message: e.target.value })} /><button className="btn-primary" disabled={!fb.rating && !fb.message.trim()}>Send feedback</button></form>}
      {tab === "requests" && <div className="grid gap-4 md:grid-cols-[240px_1fr]">
        <div className="card p-2 space-y-1">{list === null ? <p className="p-2 text-sm text-slate-500">Loading…</p> : list.length === 0 ? <p className="p-2 text-sm text-slate-500">No requests yet.</p> : list.map(r => <button key={r.id} onClick={() => show(r.id)} className={`block w-full text-left rounded-lg px-2 py-1.5 text-sm hover:bg-slate-100 dark:hover:bg-white/10 ${open?.id === r.id ? "bg-slate-100 dark:bg-white/10" : ""}`}><span className="font-medium">{r.subject}</span><br /><span className="text-xs text-slate-500">{r.status}</span></button>)}</div>
        <div className="card p-4 text-sm space-y-3">{!open ? <p className="text-slate-500">Select a request.</p> : <><h2 className="font-bold">{open.subject} <span className="text-xs font-normal text-slate-500">({open.status})</span></h2>
          {open.messages.map((m: any) => <div key={m.id} dir="auto" className={`rounded-lg p-2 whitespace-pre-wrap ${m.is_staff ? "bg-brand/10" : "bg-slate-100 dark:bg-white/10"}`}><p className="text-xs text-slate-500">{m.is_staff ? "SHIV AI support" : "You"} · {new Date(m.created_at).toLocaleString()}</p>{m.body}</div>)}
          {open.status !== "closed" ? <form onSubmit={send} className="space-y-2"><textarea className="input" rows={3} required maxLength={5000} placeholder="Reply" value={reply} onChange={e => setReply(e.target.value)} /><button className="btn-primary">Send reply</button></form> : <p className="text-slate-500">This request is closed. Please open a new one if you still need help.</p>}</>}</div></div>}
    </div>);
}
