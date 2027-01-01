import { useState, type FormEvent } from "react";
import { ApiError, translate } from "../lib/api";
import { LANGUAGES } from "../lib/constants";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { findLang } from "../lib/languages";

export default function Translate() {
  const [text, setText] = useState(""); const [target, setTarget] = useState("Hindi");
  const [bi, setBi] = useState(false); const [out, setOut] = useState(""); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  async function go(e: FormEvent) {
    e.preventDefault(); setErr(""); setOut(""); setBusy(true);
    try { setOut(await translate(text, target, bi)); } catch (x) { setErr(x instanceof ApiError ? x.message : "Translation failed."); }
    finally { setBusy(false); }
  }
  return (
    <div className="mx-auto max-w-3xl px-4 py-8 space-y-4">
      <h1 className="text-2xl font-extrabold">Translate explanations</h1>
      <p className="text-sm text-slate-500">Math notation and technical terms are kept intact. Check important translations with a native speaker.</p>
      <form onSubmit={go} className="card p-4 space-y-3">
        <textarea className="input" rows={6} maxLength={4000} required placeholder="Paste an explanation…" value={text} onChange={e => setText(e.target.value)} />
        <div className="flex flex-wrap gap-3 items-center">
          <select className="input sm:w-64" value={target} onChange={e => setTarget(e.target.value)} aria-label="Target language">{LANGUAGES.map(l => <option key={l}>{l}</option>)}</select>
          <label className="text-sm flex gap-2 items-center"><input type="checkbox" checked={bi} onChange={e => setBi(e.target.checked)} />Bilingual (original + translation)</label>
          <button className="btn-primary ml-auto" disabled={busy}>{busy ? "Translating…" : "Translate"}</button>
        </div>
      </form>
      {err && <p role="alert" className="text-sm text-red-600">{err}</p>}
      {out && <div className="card p-4 prose-chat text-sm" dir={findLang(target).rtl ? "rtl" : "auto"}><ReactMarkdown remarkPlugins={[remarkGfm]}>{out}</ReactMarkdown></div>}
    </div>
  );
}
