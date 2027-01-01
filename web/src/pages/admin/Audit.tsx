import { useState } from "react";
import { get } from "../../lib/api";
import { Err, Page, Pager, Table, useLoad, when } from "../../components/admin/ui";
/* eslint-disable @typescript-eslint/no-explicit-any */
const ACTIONS = ["user_suspended", "user_unsuspended", "role_changed", "setting_changed", "setting_reset", "announcement_created", "announcement_updated", "announcement_deleted", "support_updated", "account_deleted"]; const LIMIT = 50;
export default function Audit() {
  const [action, setAction] = useState(""); const [offset, setOffset] = useState(0);
  const l = useLoad<any>(async () => { const r = await get(`/admin/audit?limit=${LIMIT}&offset=${offset}${action ? `&action=${action}` : ""}`); return { rows: r.data.entries, more: r.page?.has_more }; }, [action, offset]);
  return (
    <Page title="Audit log" actions={<select className="input !w-auto" aria-label="Action" value={action} onChange={e => { setAction(e.target.value); setOffset(0); }}><option value="">All actions</option>{ACTIONS.map(a => <option key={a}>{a}</option>)}</select>}>
      <Err text={l.err} /><p className="text-sm text-slate-500">Read-only record of administrative actions. Entries cannot be edited or deleted from the dashboard.</p>
      <Table cols={["When", "Action", "By", "Target", "Details"]} empty={l.loading ? "Loading…" : "No entries."}
        rows={(l.data?.rows ?? []).map((e: any) => [when(e.created_at), <b>{e.action}</b>, <span className="text-xs break-all">{e.actor_id ?? "—"}</span>, <span className="text-xs break-all">{e.target_id ?? "—"}</span>, <code className="text-xs break-all">{JSON.stringify(e.details)}</code>])} />
      <Pager offset={offset} limit={LIMIT} more={!!l.data?.more} onChange={setOffset} />
    </Page>
  );
}
