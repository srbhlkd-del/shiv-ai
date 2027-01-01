import { useCallback, useEffect, useState, type FormEvent } from "react";
import Answer from "../components/Answer";
import Quiz from "../components/Quiz";
import { ApiError, del, get, post, upload } from "../lib/api";
/* eslint-disable @typescript-eslint/no-explicit-any */
const ACCEPT = ".pdf,.docx,.pptx,.xlsx,.csv,.txt,.md,.png,.jpg,.jpeg,.webp,.tiff,.bmp";
const KINDS: [string, string][] = [["summary", "Summary"], ["notes", "Study notes"], ["key_points", "Key points"], ["explain_section", "Explain simply"], ["flashcards", "Flashcards"], ["mcq", "Quiz (MCQ)"]];

function Sources({ s }: { s: any[] }) {
  if (!s?.length) return null;
  return <div className="mt-2 text-xs space-y-1"><b>Sources</b>{s.map(x => (
    <details key={x.tag} className="rounded bg-slate-50 dark:bg-white/5 p-2"><summary className="cursor-pointer">[{x.tag}] {x.document_name}{x.page ? `, page ${x.page}` : ""}{x.section ? `, ${x.section}` : ""}</summary><p className="mt-1 whitespace-pre-wrap">{x.text}</p></details>))}</div>;
}
function Flashcards({ cards }: { cards: any[] }) {
  const [i, setI] = useState(0); const [flip, setFlip] = useState(false); const c = cards[i];
  return (<div className="card p-4 text-center" dir="auto"><p className="text-xs text-slate-500">Card {i + 1} of {cards.length} · {c.topic}</p>
    <button className="block w-full my-3 min-h-[100px] rounded-xl bg-slate-50 dark:bg-white/5 p-4 text-lg" onClick={() => setFlip(!flip)}>{flip ? c.back : c.front}</button>
    <div className="flex justify-between"><button className="btn-ghost" disabled={i === 0} onClick={() => { setI(i - 1); setFlip(false); }}>Previous</button>
      <button className="btn-ghost" onClick={() => setFlip(!flip)}>Flip</button><button className="btn-ghost" disabled={i === cards.length - 1} onClick={() => { setI(i + 1); setFlip(false); }}>Next</button></div></div>);
}

export default function Documents() {
  const [docs, setDocs] = useState<any[]>([]); const [sel, setSel] = useState<string[]>([]); const [busy, setBusy] = useState(""); const [err, setErr] = useState(""); const [info, setInfo] = useState("");
  const [q, setQ] = useState(""); const [out, setOut] = useState<any>(null); const [pages, setPages] = useState({ from: "", to: "" });
  const load = useCallback(async () => { try { setDocs((await get("/documents?limit=50")).data.documents); } catch (x) { setErr(x instanceof Error ? x.message : "Could not load documents"); } }, []);
  useEffect(() => { load(); }, [load]);
  const fail = (x: unknown) => setErr(x instanceof ApiError ? x.message : "Something went wrong.");

  async function onFile(file?: File) {
    if (!file) return; setErr(""); setInfo(""); setBusy("Uploading and reading the document…");
    try { const f = new FormData(); f.append("file", file); const { data } = await upload("/documents", f); setInfo(`"${data.name}" is ready (${data.chunk_count} sections).` + (data.meta?.warnings?.length ? " Note: " + data.meta.warnings.join(" ") : "")); setSel([data.id]); load(); }
    catch (x) { fail(x); } finally { setBusy(""); }
  }
  async function remove(d: any) { if (!confirm(`Delete "${d.name}"?`)) return; try { await del(`/documents/${d.id}`); setSel(s => s.filter(i => i !== d.id)); load(); } catch (x) { fail(x); } }
  const toggle = (id: string) => setSel(s => s.includes(id) ? s.filter(i => i !== id) : s.length < 5 ? [...s, id] : s);
  async function run(label: string, fn: () => Promise<any>) { setErr(""); setOut(null); setBusy(label); try { setOut(await fn()); } catch (x) { fail(x); } finally { setBusy(""); } }
  const ask = (e: FormEvent) => { e.preventDefault(); if (q.trim() && sel.length) run("Searching the document…", async () => ({ t: "ask", ...(await post("/documents/ask", { question: q.trim(), doc_ids: sel })).data })); };
  const gen = (kind: string) => run("Working…", async () => {
    const body: Record<string, unknown> = { kind, count: 5 }; if (pages.from) body.page_from = Number(pages.from); if (pages.to) body.page_to = Number(pages.to);
    return { t: kind, ...(await post(`/documents/${sel[0]}/generate`, body)).data };
  });
  const search = () => run("Searching…", async () => ({ t: "search", ...(await get(`/documents/search?q=${encodeURIComponent(q.trim())}&doc_ids=${sel.join(",")}`)).data }));
  const tables = () => run("Reading tables…", async () => ({ t: "tables", ...(await get(`/documents/${sel[0]}/tables`)).data }));
  const compare = () => run("Comparing…", async () => ({ t: "ask", ...(await post("/documents/compare", { doc_ids: sel.slice(0, 4), aspect: q.trim() || undefined })).data }));

  return (
    <div className="mx-auto max-w-6xl px-4 py-6 grid gap-4 lg:grid-cols-[320px_1fr]">
      <aside className="space-y-3">
        <label className="card p-4 block text-center cursor-pointer hover:border-brand">
          <input type="file" className="sr-only" accept={ACCEPT} onChange={e => { onFile(e.target.files?.[0]); e.target.value = ""; }} disabled={!!busy} />
          <span className="font-semibold">📄 Upload a document</span><span className="block text-xs text-slate-500 mt-1">PDF, Word, PowerPoint, Excel, CSV, text, or an image (OCR). Max 15 MB.</span></label>
        <div className="card p-2 max-h-[55vh] overflow-y-auto">
          {docs.length === 0 && <p className="text-sm text-slate-500 p-2">No documents yet.</p>}
          {docs.map(d => (
            <div key={d.id} className={`flex items-center gap-2 p-2 rounded-lg ${sel.includes(d.id) ? "bg-brand/10" : ""}`}>
              <input type="checkbox" aria-label={`Select ${d.name}`} checked={sel.includes(d.id)} onChange={() => toggle(d.id)} disabled={d.status !== "ready"} />
              <div className="flex-1 min-w-0"><p className="text-sm font-medium truncate">{d.name}</p><p className="text-xs text-slate-500">{d.ext.toUpperCase()}{d.pages ? ` · ${d.pages} pages` : ""} · {d.status}{d.status === "failed" ? `: ${d.error ?? ""}` : ""}</p></div>
              <button aria-label={`Delete ${d.name}`} onClick={() => remove(d)}>🗑️</button></div>))}
        </div>
        <p className="text-xs text-slate-500">Select up to 5 documents to ask questions across them.</p>
      </aside>
      <section className="space-y-3">
        <h1 className="text-2xl font-extrabold">Document AI</h1>
        {info && <p className="text-sm text-emerald-600">{info}</p>}{err && <p role="alert" className="text-sm text-red-600">{err}</p>}{busy && <p className="text-sm animate-pulse text-slate-500">{busy}</p>}
        <form onSubmit={ask} className="card p-3 flex flex-col sm:flex-row gap-2">
          <input className="input flex-1" maxLength={2000} placeholder={sel.length ? "Ask a question about the selected document(s)…" : "Select a document first"} value={q} onChange={e => setQ(e.target.value)} disabled={!sel.length} />
          <button className="btn-primary" disabled={!sel.length || !q.trim() || !!busy}>Ask</button>
          <button type="button" className="btn-ghost" disabled={!sel.length || !q.trim() || !!busy} onClick={search}>Search</button>
        </form>
        <div className="card p-3 space-y-2">
          <div className="flex flex-wrap gap-2">{KINDS.map(([k, l]) => <button key={k} className="btn-ghost !py-1.5" disabled={sel.length !== 1 || !!busy} onClick={() => gen(k)}>{l}</button>)}
            <button className="btn-ghost !py-1.5" disabled={sel.length !== 1 || !!busy} onClick={tables}>Tables</button>
            <button className="btn-ghost !py-1.5" disabled={sel.length < 2 || !!busy} onClick={compare}>Compare selected</button></div>
          <div className="flex items-center gap-2 text-xs">Pages: <input className="input !w-20 !py-1" inputMode="numeric" placeholder="from" value={pages.from} onChange={e => setPages({ ...pages, from: e.target.value.replace(/\D/g, "") })} />–<input className="input !w-20 !py-1" inputMode="numeric" placeholder="to" value={pages.to} onChange={e => setPages({ ...pages, to: e.target.value.replace(/\D/g, "") })} />
            <span className="text-slate-500">(optional focus for summaries and notes; for Compare, the box above is the topic)</span></div>
        </div>
        {out && (out.t === "ask" || ["summary", "notes", "key_points", "explain_section"].includes(out.t)) && (
          <div className="card p-4 text-sm"><Answer text={out.answer} title={q || out.kind} source="Document AI" />
            {out.grounded === false && <p className="mt-2 text-xs text-amber-600">{out.note || "No valid citations were found. Treat this answer with caution."}</p>}
            {out.note && out.grounded !== false && <p className="mt-2 text-xs text-slate-500">{out.note}</p>}<Sources s={out.sources} /></div>)}
        {out?.t === "flashcards" && <Flashcards cards={out.cards} />}
        {out?.t === "mcq" && <Quiz quiz={out} />}
        {out?.t === "search" && <div className="card p-4 space-y-2 text-sm">{out.results.length === 0 ? "No matches." : out.results.map((r: any, i: number) => <div key={i}><b>{r.document_name}</b>{r.page ? `, page ${r.page}` : ""}{r.section ? `, ${r.section}` : ""}<p className="text-slate-600 dark:text-slate-300 whitespace-pre-wrap">{r.snippet}</p></div>)}</div>}
        {out?.t === "tables" && <div className="space-y-2">{out.tables.length === 0 ? <p className="text-sm">No tables found.</p> : out.tables.map((t: any, i: number) => <div key={i} className="card p-3 overflow-x-auto"><p className="text-xs text-slate-500">{t.section}{t.page ? ` · page ${t.page}` : ""}</p><pre className="text-xs">{t.markdown}</pre></div>)}</div>}
        <p className="text-xs text-slate-500">Answers use only your document's text. Charts and pictures are not interpreted (images are read with OCR, which can make mistakes). Scanned PDFs are not supported yet.</p>
      </section>
    </div>
  );
}
