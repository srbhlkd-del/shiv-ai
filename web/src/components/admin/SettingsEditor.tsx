import { useState } from "react";
import { del, get, put } from "../../lib/api";
import { useAdmin } from "./AdminLayout";
import { Badge, Err, errText, Table, useLoad } from "./ui";
/* eslint-disable @typescript-eslint/no-explicit-any */
const PROVIDERS = ["openai", "gemini"];
function Input({ s, value, setValue, disabled }: { s: any; value: any; setValue: (v: any) => void; disabled: boolean }) {
  if (s.type === "bool") return <input type="checkbox" aria-label={s.key} checked={!!value} disabled={disabled} onChange={e => setValue(e.target.checked)} />;
  if (s.type === "int") return <input className="input !w-32" type="number" aria-label={s.key} min={1} max={100000} value={value} disabled={disabled} onChange={e => setValue(Number(e.target.value))} />;
  if (s.type === "mod") return <select className="input !w-auto" aria-label={s.key} value={value} disabled={disabled} onChange={e => setValue(e.target.value)}>{["off", "fail_open", "fail_closed"].map(x => <option key={x}>{x}</option>)}</select>;
  if (s.type === "providers") return <div className="flex flex-wrap gap-3 items-center" aria-label={s.key}>{PROVIDERS.map(p => <label key={p} className="flex gap-1"><input type="checkbox" disabled={disabled} checked={value.includes(p)} onChange={e => setValue(e.target.checked ? [...value, p] : value.filter((x: string) => x !== p))} />{p}</label>)}
    {value.length === 2 && <button type="button" className="btn-ghost !py-0.5 text-xs" disabled={disabled} onClick={() => setValue([...value].reverse())}>Order: {value.join(" → ")} (swap)</button>}</div>;
  if (s.type === "langs") return <span className="text-sm">{value.length ? value.join(", ") : "none"} (change on the Languages page)</span>;
  return <input className="input" aria-label={s.key} value={value} disabled={disabled} onChange={e => setValue(e.target.value)} />;
}
export default function SettingsEditor({ keys }: { keys: (k: string) => boolean }) {
  const { can } = useAdmin(); const writable = can("settings.write"); const l = useLoad<any>(async () => (await get("/admin/settings")).data.settings, []);
  const [draft, setDraft] = useState<Record<string, any>>({}); const [msg, setMsg] = useState("");
  async function run(fn: () => Promise<unknown>, ok: string, key: string) { setMsg(""); try { await fn(); setMsg(ok); setDraft(d => { const n = { ...d }; delete n[key]; return n; }); l.reload(); } catch (x) { setMsg(errText(x)); } }
  const rows = (l.data ?? []).filter((s: any) => keys(s.key));
  return (<div className="space-y-2"><Err text={l.err} />{msg && <p role="status" className="text-sm">{msg}</p>}{!writable && <p className="text-sm text-slate-500">Read-only: only a super admin can change settings.</p>}
    <Table cols={["Setting", "Value", "Default", ""]} empty={l.loading ? "Loading…" : "No settings."}
      rows={rows.map((s: any) => { const v = s.key in draft ? draft[s.key] : s.value; return [<div><b>{s.key}</b> {s.overridden && <Badge tone="amber">changed</Badge>}<p className="text-xs text-slate-500">{s.description}</p></div>,
        <Input s={s} value={v} setValue={x => setDraft({ ...draft, [s.key]: x })} disabled={!writable || s.type === "langs"} />, <span className="text-xs text-slate-500">{JSON.stringify(s.default)}</span>,
        writable && s.type !== "langs" ? <div className="flex gap-2"><button className="btn-primary !py-1" disabled={!(s.key in draft)} onClick={() => run(() => put(`/admin/settings/${s.key}`, { value: draft[s.key] }), `Saved ${s.key}.`, s.key)}>Save</button>
          {s.overridden && <button className="btn-ghost !py-1" onClick={() => confirm(`Reset ${s.key} to the default?`) && run(() => del(`/admin/settings/${s.key}`), `Reset ${s.key}.`, s.key)}>Reset</button>}</div> : null]; })} /></div>);
}
