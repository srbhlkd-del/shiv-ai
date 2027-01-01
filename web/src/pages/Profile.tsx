import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Msg } from "../components/AuthShell";
import { useAuth } from "../context/AuthContext";
import { ApiError, del, download, get, patch } from "../lib/api";
import { LANGUAGES, MODES, STYLES } from "../lib/constants";
import { LANGS } from "../lib/languages";

export default function Profile() {
  const { user, signOut } = useAuth(); const nav = useNavigate();
  const [name, setName] = useState(""); const [language, setLanguage] = useState("auto"); const [mode, setMode] = useState("student"); const [style, setStyle] = useState("teacher");
  const [msg, setMsg] = useState<{ k: "ok" | "error"; t: string } | null>(null); const [loaded, setLoaded] = useState(false); const [confirmText, setConfirmText] = useState("");
  useEffect(() => {
    get("/profile").then(({ data }) => { setName(data.full_name ?? ""); setMode(data.teaching_mode); setStyle(data.teaching_style); setLanguage(data.language === "auto" ? "auto" : LANGS.find(l => l.code === data.language)?.name ?? "auto"); setLoaded(true); })
      .catch(x => setMsg({ k: "error", t: x.message }));
  }, []);
  async function save(e: FormEvent) {
    e.preventDefault(); setMsg(null);
    try {
      const code = language === "auto" ? "auto" : LANGS.find(l => l.name === language)?.code ?? "auto";
      await patch("/profile", { full_name: name.trim() || undefined, language: code, teaching_mode: mode, teaching_style: style });
      localStorage.setItem("language", language); localStorage.setItem("mode", mode); setMsg({ k: "ok", t: "Saved." });
    } catch (x) { setMsg({ k: "error", t: x instanceof ApiError ? x.message : "Could not save." }); }
  }
  async function removeAccount() {
    try { await del("/account", { confirm: "DELETE" }); await signOut(); nav("/"); } catch (x) { setMsg({ k: "error", t: x instanceof ApiError ? x.message : "Could not delete the account." }); }
  }
  return (
    <div className="mx-auto max-w-lg px-4 py-10 space-y-6">
      <h1 className="text-2xl font-extrabold">Profile and Settings</h1>
      <form onSubmit={save} className="card p-6 space-y-4">
        {msg && <Msg kind={msg.k}>{msg.t}</Msg>}
        <div><label className="text-sm font-medium">Email</label><input className="input" value={user?.email ?? ""} disabled /></div>
        <div><label className="text-sm font-medium" htmlFor="fn">Full name</label><input id="fn" className="input" maxLength={80} value={name} onChange={e => setName(e.target.value)} /></div>
        <div><label className="text-sm font-medium" htmlFor="lg">Answer language</label><select id="lg" className="input" value={language} onChange={e => setLanguage(e.target.value)}><option value="auto">Same as my question</option>{LANGUAGES.map(l => <option key={l}>{l}</option>)}</select></div>
        <div><label className="text-sm font-medium" htmlFor="md">Learning level</label><select id="md" className="input" value={mode} onChange={e => setMode(e.target.value)}>{MODES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></div>
        <div><label className="text-sm font-medium" htmlFor="st">Teaching style</label><select id="st" className="input" value={style} onChange={e => setStyle(e.target.value)}>{STYLES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></div>
        <button className="btn-primary w-full" disabled={!loaded}>Save changes</button>
      </form>
      <div className="card p-6 space-y-3">
        <h2 className="font-bold">Your data</h2>
        <button className="btn-ghost w-full" onClick={() => download("/account/export", "shiv-ai-data-export.json").catch(x => setMsg({ k: "error", t: x.message }))}>Download all my data (JSON)</button>
        <details><summary className="cursor-pointer text-red-600 text-sm font-semibold">Delete my account</summary>
          <p className="text-sm mt-2">This permanently deletes your account, conversations, documents and quiz history. It cannot be undone. Type <b>DELETE</b> to confirm.</p>
          <input className="input mt-2" value={confirmText} onChange={e => setConfirmText(e.target.value)} aria-label="Type DELETE" />
          <button className="btn mt-2 bg-red-600 text-white w-full" disabled={confirmText !== "DELETE"} onClick={removeAccount}>Permanently delete</button></details>
      </div>
    </div>);
}
