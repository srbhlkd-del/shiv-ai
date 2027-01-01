import { useState } from "react";
import { get, patch } from "../../lib/api";
import { Badge, Err, errText, Page, Pager, Table, useLoad, when } from "../../components/admin/ui";
/* eslint-disable @typescript-eslint/no-explicit-any */
const LIMIT = 25;
export default function Feedback() {
  const [status, setStatus] = useState("new"); const [kind, setKind] = useState(""); const [offset, setOffset] = useState(0); const [msg, setMsg] = useState("");
  const l = useLoad<any>(async () => { const r = await get(`/admin/feedback?limit=${LIMIT}&offset=${offset}${status ? `&status=${status}` : ""}${kind ? `&kind=${kind}` : ""}`); return { rows: r.data.feedback, more: r.page?.has_more }; }, [status, kind, offset]);
  async function mark(id: string, s: string) { setMsg(""); try { await patch(`/admin/feedback/${id}`, { status: s }); l.reload(); } catch (x) { setMsg(errText(x)); } }
  return (
    <Page title="Feedback" actions={<div className="flex gap-2"><select className="input !w-auto" aria-label="Status" value={status} onChange={e => { setStatus(e.target.value); setOffset(0); }}><option value="">All</option>{["new", "reviewed", "archived"].map(s => <option key={s}>{s}</option>)}</select>
      <select className="input !w-auto" aria-label="Kind" value={kind} onChange={e => { setKind(e.target.value); setOffset(0); }}><option value="">All kinds</option>{["rating", "bug", "idea", "other"].map(s => <option key={s}>{s}</option>)}</select></div>}>
      <Err text={l.err || msg} />
      <Table cols={["Kind", "Rating", "Message", "Page", "Date", "Status"]} empty={l.loading ? "Loading…" : "No feedback."}
        rows={(l.data?.rows ?? []).map((f: any) => [f.kind, f.rating ? "★".repeat(f.rating) : "—", <span dir="auto" className="whitespace-pre-wrap">{f.message ?? "—"}</span>, f.page ?? "—", when(f.created_at),
          <select className="input !py-1 !w-auto" aria-label="Set status" value={f.status} onChange={e => mark(f.id, e.target.value)}>{["new", "reviewed", "archived"].map(s => <option key={s}>{s}</option>)}</select>])} />
      <Pager offset={offset} limit={LIMIT} more={!!l.data?.more} onChange={setOffset} /><Badge>Feedback is not linked to a name here.</Badge>
    </Page>
  );
}
