import { useCallback, useEffect, useState, type ReactNode } from "react";
import { ApiError } from "../../lib/api";
/* eslint-disable @typescript-eslint/no-explicit-any */
export function useLoad<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null); const [err, setErr] = useState(""); const [loading, setLoading] = useState(true);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(async () => { setLoading(true); setErr(""); try { setData(await fn()); } catch (x) { setErr(x instanceof ApiError ? x.message : "Failed to load."); } finally { setLoading(false); } }, deps);
  useEffect(() => { run(); }, [run]);
  return { data, err, loading, reload: run };
}
export const errText = (x: unknown) => (x instanceof ApiError ? x.message : "Something went wrong.");
export function Page({ title, children, actions }: { title: string; children: ReactNode; actions?: ReactNode }) {
  return <div className="space-y-4"><div className="flex items-center justify-between gap-3 flex-wrap"><h1 className="text-2xl font-extrabold">{title}</h1>{actions}</div>{children}</div>;
}
export const Err = ({ text }: { text?: string }) => text ? <p role="alert" className="text-sm text-red-600">{text}</p> : null;
export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return <div className="card p-4"><p className="text-xs text-slate-500">{label}</p><p className="text-2xl font-extrabold">{value}</p>{hint && <p className="text-xs text-slate-500">{hint}</p>}</div>;
}
export function Table({ cols, rows, empty = "Nothing here." }: { cols: string[]; rows: ReactNode[][]; empty?: string }) {
  return <div className="card overflow-x-auto"><table className="w-full text-sm"><thead><tr className="text-left text-xs text-slate-500">{cols.map(c => <th key={c} className="p-2 font-medium">{c}</th>)}</tr></thead>
    <tbody>{rows.length === 0 ? <tr><td className="p-3 text-slate-500" colSpan={cols.length}>{empty}</td></tr> : rows.map((r, i) => <tr key={i} className="border-t border-slate-200/70 dark:border-white/10">{r.map((c, k) => <td key={k} className="p-2 align-top">{c}</td>)}</tr>)}</tbody></table></div>;
}
export function Pager({ offset, limit, more, onChange }: { offset: number; limit: number; more: boolean; onChange: (o: number) => void }) {
  return <div className="flex gap-2 items-center text-sm"><button className="btn-ghost !py-1" disabled={offset === 0} onClick={() => onChange(Math.max(0, offset - limit))}>Previous</button>
    <span className="text-slate-500">{offset + 1}+</span><button className="btn-ghost !py-1" disabled={!more} onClick={() => onChange(offset + limit)}>Next</button></div>;
}
export function Bars({ data, label }: { data: { key: string; value: number }[]; label: string }) {
  const max = Math.max(1, ...data.map(d => d.value));
  if (!data.length) return <p className="text-sm text-slate-500">No data in this period.</p>;
  return <figure><div className="flex items-end gap-1 h-28" role="img" aria-label={label}>{data.map(d => <div key={d.key} title={`${d.key}: ${d.value}`} className="flex-1 min-w-[4px] bg-gradient-to-t from-brand to-violet rounded-t" style={{ height: `${Math.max(3, (d.value / max) * 100)}%` }} />)}</div>
    <figcaption className="text-xs text-slate-500 mt-1">{label} (max {max})</figcaption></figure>;
}
export const fmt = (n: unknown, locale = "en-IN") => (n === null || n === undefined ? "—" : Number(n).toLocaleString(locale));
export const when = (s?: string | null) => (s ? new Date(s).toLocaleString() : "—");
export function Badge({ children, tone = "slate" }: { children: ReactNode; tone?: "slate" | "green" | "red" | "amber" }) {
  const c = { slate: "bg-slate-100 text-slate-700 dark:bg-white/10 dark:text-slate-200", green: "bg-emerald-100 text-emerald-800", red: "bg-red-100 text-red-800", amber: "bg-amber-100 text-amber-800" }[tone];
  return <span className={`rounded px-1.5 py-0.5 text-xs font-medium ${c}`}>{children}</span>;
}
