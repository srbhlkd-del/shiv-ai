import { useState } from "react";
import { get, patch } from "../../lib/api";
import { useAdmin } from "../../components/admin/AdminLayout";
import { Badge, Err, errText, Page, Table, useLoad } from "../../components/admin/ui";
/* eslint-disable @typescript-eslint/no-explicit-any */
export default function Languages() {
  const { can } = useAdmin(); const l = useLoad<any>(async () => (await get("/admin/languages")).data, []); const [msg, setMsg] = useState("");
  async function toggle(code: string, enabled: boolean) { setMsg(""); try { await patch(`/admin/languages/${code}`, { enabled }); l.reload(); } catch (x) { setMsg(errText(x)); } }
  return (
    <Page title="Languages"><Err text={l.err || msg} />
      <p className="text-sm text-slate-500">{l.data?.notice} Disabling a language stops new chats, translations and voice in it. Existing data is not deleted.</p>
      <Table cols={["Language", "Code", "Server voice (provider-documented)", "Interface translated", "Enabled"]} empty={l.loading ? "Loading…" : "No languages."}
        rows={(l.data?.languages ?? []).map((x: any) => [<span dir="auto">{x.name} <span className="text-slate-500">{x.native}</span></span>, x.code, x.server_speech ? <Badge tone="green">listed</Badge> : <Badge>text only</Badge>, x.ui ? "yes (draft)" : "no",
          <label className="flex gap-1 items-center"><input type="checkbox" aria-label={`Enable ${x.name}`} checked={x.enabled} disabled={!can("languages.manage") || x.code === "en"} onChange={e => toggle(x.code, e.target.checked)} />{x.enabled ? "on" : "off"}</label>])} />
    </Page>
  );
}
