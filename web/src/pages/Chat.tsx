import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { NavLink, useLocation, useParams } from "react-router-dom";
import Answer from "../components/Answer";
import { ApiError, del, download, get, patch, post } from "../lib/api";
import { LANGUAGES, MODES, SECTIONS, STYLES, type Section } from "../lib/constants";

interface Msg { role: "user" | "assistant"; content: string; note?: string }
interface Conv { id: string; title: string; section: string }
const OPS: Record<string, string[]> = {
  solve: ["expression"], simplify: ["expression"], expand: ["expression"], factor: ["expression"], evaluate: ["expression"], differentiate: ["expression", "variable"],
  integrate: ["expression", "variable", "lower", "upper"], limit: ["expression", "variable", "point"], laplace: ["expression"], inverse_laplace: ["expression"],
  dsolve: ["expression"], newton: ["expression", "x0"], bisection: ["expression", "a", "b"], trapezoid: ["expression", "a", "b", "n"], simpson: ["expression", "a", "b", "n"], euler: ["expression", "a", "b", "y0", "n"],
};
const HELP: Record<string, string> = { expression: "Expression, e.g. x^2-5x+6=0", variable: "Variable (one letter)", lower: "Lower bound (optional)", upper: "Upper bound (optional)", point: "Point, e.g. 0 or oo", x0: "Start x0", a: "a", b: "b", n: "n steps", y0: "y(a)" };

export default function Chat() {
  const { section: param } = useParams();
  const def = SECTIONS.find(s => s.id === param) ?? SECTIONS[0];
  const section = def.id as Section;
  const state = useLocation().state as { initial?: string; open?: string } | null;
  const [msgs, setMsgs] = useState<Msg[]>([]); const [input, setInput] = useState(""); const [code, setCode] = useState(""); const [progLang, setProgLang] = useState("");
  const [busy, setBusy] = useState(false); const [err, setErr] = useState(""); const [convId, setConvId] = useState<string | null>(null);
  const [convs, setConvs] = useState<Conv[]>([]); const [q, setQ] = useState(""); const [notice, setNotice] = useState("");
  const [mode, setMode] = useState(localStorage.getItem("mode") || "student"); const [style, setStyle] = useState("teacher"); const [language, setLanguage] = useState(localStorage.getItem("language") || "auto");
  const [task, setTask] = useState(def.tasks?.[0][0] ?? ""); const [op, setOp] = useState(""); const [f, setF] = useState<Record<string, string>>({});
  const bottom = useRef<HTMLDivElement>(null); const started = useRef(false);

  const loadList = useCallback(async () => {
    try {
      const { data } = q.trim() ? await get(`/conversations/search?q=${encodeURIComponent(q.trim())}`) : await get(`/conversations?section=${section}&limit=30`);
      setConvs((q.trim() ? data.results : data.conversations) as Conv[]);
    } catch { setConvs([]); }
  }, [section, q]);
  const openConv = useCallback(async (id: string) => {
    setErr(""); setNotice("");
    try { const { data } = await get(`/conversations/${id}/messages?limit=100`); setMsgs(data.messages); setConvId(id); }
    catch (x) { setErr(x instanceof ApiError ? x.message : "Could not load the conversation."); }
  }, []);

  const send = useCallback(async (text: string) => {
    const clean = text.trim(); if (!clean || busy) return;
    setErr(""); setNotice(""); setBusy(true); setMsgs(m => [...m, { role: "user", content: clean }]); setInput("");
    try {
      const common = { mode, style, language, conversation_id: convId };
      let body: Record<string, unknown>;
      if (section === "explain") { const steps = clean.split("\n").map(x => x.trim()).filter(Boolean); body = { steps, mode, style, language, conversation_id: convId }; }
      else if (section === "math") { body = { message: clean, ...common }; if (op) { body.operation = op; for (const k of OPS[op]) if (f[k]?.trim()) body[k] = k === "n" ? Number(f[k]) : f[k].trim(); } }
      else if (def.tasks) { body = { message: clean, task, ...common }; if (code.trim()) body.code = code; if (progLang.trim()) body.programming_language = progLang.trim(); }
      else body = { message: clean, ...common };
      const { data } = await post(def.endpoint, body);
      setMsgs(m => [...m, { role: "assistant", content: data.answer_markdown ?? data.answer, note: data.disclaimer ?? data.notice }]);
      setConvId(data.conversation_id); loadList();
    } catch (x) { setErr(x instanceof ApiError ? x.message : "Something went wrong."); } finally { setBusy(false); }
  }, [busy, mode, style, language, convId, section, op, f, def, task, code, progLang, loadList]);

  useEffect(() => { setMsgs([]); setConvId(null); setErr(""); setNotice(""); setQ(""); setTask(def.tasks?.[0][0] ?? ""); setOp(""); started.current = false; }, [section]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { const t = setTimeout(loadList, q ? 300 : 0); return () => clearTimeout(t); }, [loadList, q]);
  useEffect(() => {
    if (started.current) return;
    if (state?.open) { started.current = true; openConv(state.open); } else if (state?.initial) { started.current = true; send(state.initial); }
  }, [state, openConv, send]);
  useEffect(() => { bottom.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs, busy]);

  async function rename(c: Conv) { const t = prompt("New title", c.title); if (!t?.trim()) return; try { await patch(`/conversations/${c.id}`, { title: t.trim() }); loadList(); } catch (x) { setErr(x instanceof Error ? x.message : "Failed"); } }
  async function remove(c: Conv) { if (!confirm(`Delete "${c.title}"?`)) return; try { await del(`/conversations/${c.id}`); if (c.id === convId) { setMsgs([]); setConvId(null); } loadList(); } catch (x) { setErr(x instanceof Error ? x.message : "Failed"); } }
  async function clearAll() { if (!confirm("Delete ALL your conversations? This cannot be undone.")) return; try { const { data } = await del("/conversations?confirm=yes"); setNotice(`Deleted ${data.deleted} conversations.`); setMsgs([]); setConvId(null); loadList(); } catch (x) { setErr(x instanceof Error ? x.message : "Failed"); } }
  const submit = (e: FormEvent) => { e.preventDefault(); send(input); };

  return (
    <div className="mx-auto max-w-6xl px-4 py-4 grid gap-4 lg:grid-cols-[250px_1fr]">
      <aside className="card p-3 h-fit lg:sticky lg:top-20 space-y-2">
        <button className="btn-primary w-full" onClick={() => { setMsgs([]); setConvId(null); setErr(""); }}>＋ New chat</button>
        <input className="input" type="search" placeholder="Search all chats…" value={q} onChange={e => setQ(e.target.value)} aria-label="Search conversations" />
        <div className="max-h-64 lg:max-h-[50vh] overflow-y-auto space-y-1">
          {convs.length === 0 && <p className="text-xs text-slate-500 px-1">{q ? "No matches." : "No saved chats yet."}</p>}
          {convs.map(c => (
            <div key={c.id} className={`group flex items-center rounded-lg hover:bg-slate-100 dark:hover:bg-white/10 ${c.id === convId ? "bg-slate-100 dark:bg-white/10" : ""}`}>
              <button onClick={() => openConv(c.id)} className="flex-1 text-left truncate px-2 py-1.5 text-sm">{c.title}</button>
              <button aria-label="Rename" title="Rename" className="px-1 text-xs" onClick={() => rename(c)}>✏️</button>
              <button aria-label="Delete" title="Delete" className="px-1 text-xs" onClick={() => remove(c)}>🗑️</button>
            </div>))}
        </div>
        <div className="flex gap-2 text-xs">
          <button className="btn-ghost !py-1 flex-1" disabled={!convId} onClick={() => convId && download(`/conversations/${convId}/export?format=md`, "conversation.md")}>Export</button>
          <button className="btn-ghost !py-1 flex-1 text-red-600" onClick={clearAll}>Clear all</button>
        </div>
      </aside>
      <section className="flex flex-col min-h-[75vh]">
        <div className="flex flex-wrap gap-2 mb-3" role="tablist">
          {SECTIONS.map(s => <NavLink key={s.id} to={`/app/chat/${s.id}`} className={({ isActive }) => `btn !py-1.5 ${isActive ? "bg-brand text-white" : "btn-ghost"}`}>{s.label}</NavLink>)}
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 mb-3">
          <select aria-label="Level" className="input" value={mode} onChange={e => setMode(e.target.value)}>{MODES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
          <select aria-label="Style" className="input" value={style} onChange={e => setStyle(e.target.value)}>{STYLES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
          <select aria-label="Language" className="input" value={language} onChange={e => { setLanguage(e.target.value); localStorage.setItem("language", e.target.value); }}>
            <option value="auto">Same as my question</option>{LANGUAGES.map(l => <option key={l}>{l}</option>)}</select>
        </div>
        {def.tasks && <select aria-label="Task" className="input mb-3" value={task} onChange={e => setTask(e.target.value)}>{def.tasks.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>}
        {section === "math" && (
          <details className="card p-3 mb-3 text-sm"><summary className="cursor-pointer font-semibold">Exact computation with SymPy (optional)</summary>
            <div className="grid gap-2 sm:grid-cols-2 mt-2">
              <select className="input sm:col-span-2" aria-label="Operation" value={op} onChange={e => setOp(e.target.value)}><option value="">AI only (no exact computation)</option>{Object.keys(OPS).map(o => <option key={o}>{o}</option>)}</select>
              {op && OPS[op].map(k => <input key={k} className={`input ${k === "expression" ? "sm:col-span-2" : ""}`} placeholder={HELP[k]} value={f[k] ?? ""} onChange={e => setF({ ...f, [k]: e.target.value })} />)}
              {op && <p className="text-xs text-slate-500 sm:col-span-2">Powers: x^2. Products: 2*x. Trig in radians. log(x) is base 10, ln(x) is natural. For y' + 2y = x use the dsolve operation.</p>}
            </div></details>)}
        {def.id === "coding" && (
          <div className="grid gap-2 mb-3"><input className="input" placeholder="Programming language (optional)" maxLength={30} value={progLang} onChange={e => setProgLang(e.target.value)} />
            <textarea className="input font-mono text-xs" rows={5} maxLength={12000} placeholder="Paste code here (optional). It is never executed." value={code} onChange={e => setCode(e.target.value)} /></div>)}
        <div className="card flex-1 p-4 overflow-y-auto space-y-4" aria-live="polite">
          {msgs.length === 0 && <p className="text-slate-500 text-sm">{def.hint}</p>}
          {msgs.map((m, i) => (
            <div key={i} className={m.role === "user" ? "flex justify-end" : "flex"}>
              <div dir="auto" className={`max-w-[94%] rounded-2xl px-4 py-2.5 text-sm ${m.role === "user" ? "bg-gradient-to-r from-brand to-violet text-white whitespace-pre-wrap" : "bg-slate-100 dark:bg-white/10"}`}>
                {m.role === "user" ? m.content : <><Answer text={m.content} title={msgs[i - 1]?.content} source={def.label} />{m.note && <p className="mt-2 text-xs text-slate-500">{m.note}</p>}</>}
              </div>
            </div>))}
          {busy && <p className="text-sm text-slate-500 animate-pulse">SHIV AI is thinking…</p>}
          {err && <p role="alert" className="text-sm text-red-600">{err}</p>}{notice && <p className="text-sm text-emerald-600">{notice}</p>}
          <div ref={bottom} />
        </div>
        <form onSubmit={submit} className="mt-3 flex gap-2 items-end">
          <textarea className="input flex-1 resize-none" rows={section === "explain" ? 4 : 2} maxLength={4000} placeholder={def.hint} value={input} onChange={e => setInput(e.target.value)}
            onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey && section !== "explain") { e.preventDefault(); send(input); } }} />
          <button className="btn-primary" disabled={busy || !input.trim()}>Send</button>
        </form>
        <p className="mt-1 text-xs text-slate-500">AI can make mistakes. Check important answers.</p>
      </section>
    </div>
  );
}
