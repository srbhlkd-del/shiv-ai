import { get } from "../../lib/api";
import SettingsEditor from "../../components/admin/SettingsEditor";
import { Badge, Err, fmt, Page, Table, useLoad } from "../../components/admin/ui";
/* eslint-disable @typescript-eslint/no-explicit-any */
export default function AiVoice() {
  const h = useLoad<any>(async () => (await get("/admin/providers/health")).data, []); const d = h.data;
  return (
    <Page title="AI models and voice">
      <Err text={h.err} />
      {d && <><div className="grid gap-3 sm:grid-cols-3"><div className="card p-4 text-sm"><b>Database</b><br />{d.database ? <Badge tone="green">reachable</Badge> : <Badge tone="red">down</Badge>}</div>
        <div className="card p-4 text-sm"><b>Embeddings</b><br />{d.embeddings.provider ?? "not configured"}<br /><span className="text-xs text-slate-500 break-all">{d.embeddings.model}</span></div>
        <div className="card p-4 text-sm"><b>Voice</b><br />STT: {d.voice.stt_configured ? "configured" : "not configured"} ({d.voice.stt_enabled ? "on" : "off"})<br />TTS: {d.voice.tts_configured ? "configured" : "not configured"} ({d.voice.tts_enabled ? "on" : "off"})</div></div>
        <h2 className="font-bold">Chat providers (this server process)</h2>
        <Table cols={["Provider", "Model", "Enabled", "Healthy", "OK", "Failed", "Last error", "Latency"]} empty="No AI provider is configured. Add an API key to .env."
          rows={Object.entries(d.ai).map(([n, x]: any) => [n, x.model ?? "—", x.enabled === false ? <Badge tone="amber">disabled</Badge> : <Badge tone="green">yes</Badge>, x.available ? <Badge tone="green">yes</Badge> : <Badge tone="red">cooling down</Badge>, fmt(x.ok), fmt(x.failed), x.last_error ?? "—", x.last_latency_ms ? `${x.last_latency_ms} ms` : "—"])} />
        <p className="text-xs text-slate-500">Health counters live in this server process and reset on restart.</p></>}
      <h2 className="font-bold">Model and voice settings</h2>
      <SettingsEditor keys={k => k.startsWith("ai.") || k.startsWith("voice.")} />
    </Page>
  );
}
