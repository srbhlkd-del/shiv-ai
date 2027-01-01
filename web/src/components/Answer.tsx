import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { post } from "../lib/api";
export default function Answer({ text, title, source }: { text: string; title?: string; source?: string }) {
  const [saved, setSaved] = useState(false); const [err, setErr] = useState("");
  async function save() {
    setErr("");
    try { await post("/saved", { kind: "answer", title: (title || text).replace(/\s+/g, " ").slice(0, 100), content: text.slice(0, 19000), ...(source ? { source } : {}) }); setSaved(true); }
    catch (x) { setErr(x instanceof Error ? x.message : "Could not save"); }
  }
  return (
    <div dir="auto" className="prose-chat">
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{text}</ReactMarkdown>
      <div className="mt-2 flex gap-3 text-xs text-brand">
        <button onClick={() => navigator.clipboard?.writeText(text)}>Copy</button>
        <button onClick={save} disabled={saved}>{saved ? "Saved ✓" : "Save answer"}</button>
        {err && <span className="text-red-600">{err}</span>}
      </div>
    </div>
  );
}
