import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { ApiError, ask, speakServer, transcribe, voiceConfig, type Personality, type VoiceConfig } from "../lib/api";
import { LANGUAGES, MODES, STYLES } from "../lib/constants";
import { findLang } from "../lib/languages";
import { useI18n } from "../lib/i18n";
import { browserTtsSupported, getRecognitionCtor, hasBrowserVoice, recorderMime, speakBrowser, stripForSpeech, suggestLanguage } from "../lib/voice";

type Phase = "idle" | "listening" | "transcribing" | "thinking" | "speaking" | "paused";
interface Turn { role: "user" | "assistant"; content: string }
type Engine = "browser" | "server";
/* eslint-disable @typescript-eslint/no-explicit-any */

export default function Voice() {
  const { t } = useI18n();
  const [cfg, setCfg] = useState<VoiceConfig | null>(null);
  const [engine, setEngine] = useState<Engine>("browser");
  const [pid, setPid] = useState("friendly_teacher");
  const [style, setStyle] = useState("teacher");
  const [mode, setMode] = useState(localStorage.getItem("mode") || "student");
  const [language, setLanguage] = useState(localStorage.getItem("language") || "English");
  const [speed, setSpeed] = useState(1);
  const [speakAnswers, setSpeakAnswers] = useState(true);
  const [phase, setPhase] = useState<Phase>("idle");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [convId, setConvId] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [err, setErr] = useState(""); const [note, setNote] = useState("");
  const [, bump] = useState(0);
  const rec = useRef<any>(null); const media = useRef<{ r: MediaRecorder; s: MediaStream; chunks: Blob[] } | null>(null);
  const audio = useRef<HTMLAudioElement | null>(null); const audioUrl = useRef<string | null>(null);
  const synth = useRef<ReturnType<typeof speakBrowser> | null>(null);
  const lastText = useRef(""); const turnsRef = useRef<Turn[]>([]); turnsRef.current = turns;
  const lang = findLang(language);
  const personality = (cfg?.personalities.find(p => p.id === pid) ?? FALLBACK[0]) as Personality;

  useEffect(() => { voiceConfig().then(setCfg).catch(() => setCfg(null)); }, []);
  useEffect(() => {
    if (!browserTtsSupported()) return;
    const f = () => bump(n => n + 1);
    speechSynthesis.addEventListener("voiceschanged", f);
    return () => { speechSynthesis.removeEventListener("voiceschanged", f); stopSpeaking(); };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const stopSpeaking = useCallback(() => {
    synth.current?.cancel(); synth.current = null;
    if (browserTtsSupported()) speechSynthesis.cancel();
    if (audio.current) { audio.current.pause(); audio.current.currentTime = 0; }
    setPhase(p => (p === "speaking" || p === "paused" ? "idle" : p));
  }, []);

  const playBlob = useCallback((blob: Blob) => {
    if (audioUrl.current) URL.revokeObjectURL(audioUrl.current);
    audioUrl.current = URL.createObjectURL(blob);
    const a = new Audio(audioUrl.current); audio.current = a;
    a.onended = () => setPhase("idle"); a.onerror = () => { setErr("Could not play audio."); setPhase("idle"); };
    setPhase("speaking"); a.play().catch(() => { setErr("Tap Replay to play audio."); setPhase("idle"); });
  }, []);

  const speak = useCallback(async (md: string) => {
    const clean = stripForSpeech(md).slice(0, 1500);
    lastText.current = clean; if (!clean) return;
    const useServer = engine === "server" && lang.server_speech && cfg?.server_tts;
    if (engine === "server" && !useServer) setNote(`Server voice is not available for ${language}; using browser voice.`);
    if (useServer) {
      try { setPhase("thinking"); playBlob(await speakServer(clean, pid, language, speed)); return; }
      catch (x) { setNote(`Server voice failed (${x instanceof Error ? x.message : "error"}); using browser voice.`); }
    }
    if (!browserTtsSupported()) { setErr("This browser cannot speak. Read the text answer instead."); setPhase("idle"); return; }
    if (!hasBrowserVoice(lang.bcp47)) setNote(`No ${language} voice found on this device. Install one in your device settings, or read the text.`);
    setPhase("speaking");
    synth.current = speakBrowser(clean, lang.bcp47, personality, speed, () => setPhase("idle"));
  }, [engine, lang, cfg, language, pid, speed, personality, playBlob]);

  const handleUser = useCallback(async (said: string) => {
    const msg = said.trim(); if (!msg) { setPhase("idle"); return; }
    const hint = suggestLanguage(msg);
    if (hint && hint !== language && findLang(hint).code !== lang.code) setNote(`This looks like ${hint}. Change the language if you want the answer in ${hint}.`);
    const prior = turnsRef.current;
    setTurns([...prior, { role: "user", content: msg }]); setPhase("thinking"); setErr("");
    try {
      const r = await ask("teacher", { message: msg, mode, style, language, voice: true, conversation_id: convId });
      setConvId(r.conversation_id); setTurns(x => [...x, { role: "assistant", content: r.answer }]);
      if (speakAnswers) await speak(r.answer); else setPhase("idle");
    } catch (x) { setErr(x instanceof ApiError ? x.message : "Something went wrong."); setPhase("idle"); }
  }, [mode, style, language, convId, speakAnswers, speak, lang.code]);

  async function startListening() {
    stopSpeaking(); setErr(""); setNote("");
    if (engine === "browser") {
      const SR = getRecognitionCtor();
      if (!SR) { setErr("Speech recognition is not supported in this browser (Chrome or Edge work best). Type instead, or switch to server voice."); return; }
      const r = new SR(); rec.current = r; r.lang = lang.bcp47; r.interimResults = true; r.continuous = false;
      let finalText = "";
      r.onresult = (e: any) => { let s = ""; for (let i = 0; i < e.results.length; i++) s += e.results[i][0].transcript; finalText = s; setText(s); };
      r.onerror = (e: any) => {
        const m: Record<string, string> = { "not-allowed": "Microphone permission was denied.", "no-speech": "I did not hear anything. Try again.",
          "language-not-supported": `${language} is not supported by this browser's speech recognition. Type instead.`, network: "Speech service unreachable." };
        setErr(m[e.error] ?? "Speech recognition failed."); setPhase("idle");
      };
      r.onend = () => { rec.current = null; setPhase(p => { if (p === "listening") { setText(""); handleUser(finalText); return "thinking"; } return p; }); };
      setPhase("listening"); try { r.start(); } catch { setPhase("idle"); }
    } else {
      if (!cfg?.server_stt) { setErr("Server speech-to-text is not configured."); return; }
      if (!lang.server_speech) { setErr(`Server speech recognition is not available for ${language}. Use browser voice or type.`); return; }
      try {
        const s = await navigator.mediaDevices.getUserMedia({ audio: true });
        const mime = recorderMime(); const r = new MediaRecorder(s, mime ? { mimeType: mime } : undefined);
        const m = { r, s, chunks: [] as Blob[] }; media.current = m;
        r.ondataavailable = e => { if (e.data.size) m.chunks.push(e.data); };
        r.onstop = async () => {
          s.getTracks().forEach(tr => tr.stop());
          const blob = new Blob(m.chunks, { type: r.mimeType }); media.current = null; setPhase("transcribing");
          try { handleUser(await transcribe(blob, language)); } catch (x) { setErr(x instanceof ApiError ? x.message : "Transcription failed."); setPhase("idle"); }
        };
        r.start(); setPhase("listening");
      } catch { setErr("Microphone permission was denied or no microphone found."); setPhase("idle"); }
    }
  }
  function stopListening() { rec.current?.stop(); if (media.current && media.current.r.state !== "inactive") media.current.r.stop(); }
  function pause() { if (audio.current && !audio.current.paused) audio.current.pause(); else synth.current?.pause(); setPhase("paused"); }
  function resume() { if (audio.current && audio.current.paused && audio.current.currentTime > 0) audio.current.play(); else synth.current?.resume(); setPhase("speaking"); }
  function replay() {
    stopSpeaking();
    if (engine === "server" && audio.current && audioUrl.current) { audio.current.currentTime = 0; setPhase("speaking"); audio.current.play().catch(() => setPhase("idle")); }
    else if (lastText.current) { setPhase("speaking"); synth.current = speakBrowser(lastText.current, lang.bcp47, personality, speed, () => setPhase("idle")); }
  }
  function submitText(e: FormEvent) { e.preventDefault(); const v = text; setText(""); stopSpeaking(); handleUser(v); }

  const busy = phase === "thinking" || phase === "transcribing";
  const sel = "input";
  return (
    <div className="mx-auto max-w-4xl px-4 py-6 space-y-4">
      <h1 className="text-2xl font-extrabold">{t("voiceTitle")}</h1>
      <div className="card p-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <label className="text-sm">Voice engine
          <select className={sel} value={engine} onChange={e => setEngine(e.target.value as Engine)}>
            <option value="browser">Browser voice (on this device)</option>
            <option value="server" disabled={!cfg?.server_tts && !cfg?.server_stt}>Server voice (higher consistency)</option>
          </select></label>
        <label className="text-sm">Language
          <select className={sel} value={language} onChange={e => { setLanguage(e.target.value); localStorage.setItem("language", e.target.value); }}>
            {LANGUAGES.map(l => <option key={l}>{l}</option>)}</select></label>
        <label className="text-sm">Voice personality
          <select className={sel} value={pid} onChange={e => setPid(e.target.value)}>{(cfg?.personalities ?? FALLBACK).map(p => <option key={p.id} value={p.id}>{p.label}</option>)}</select></label>
        <label className="text-sm">Teaching style
          <select className={sel} value={style} onChange={e => setStyle(e.target.value)}>{STYLES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
        <label className="text-sm">Level
          <select className={sel} value={mode} onChange={e => setMode(e.target.value)}>{MODES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
        <label className="text-sm">Speed: {speed.toFixed(2)}×
          <input type="range" min={0.5} max={2} step={0.05} value={speed} onChange={e => setSpeed(Number(e.target.value))} className="w-full" /></label>
      </div>
      <div className="text-xs text-slate-500 space-y-1">
        <p>{personality.description} Voices are synthetic. Browser voices differ by device.</p>
        <p>{language}: browser listening {getRecognitionCtor() ? "may work (depends on browser)" : "not supported here"} · browser speaking {hasBrowserVoice(lang.bcp47) ? "voice found" : "no voice found"} · server voice {lang.server_speech ? "listed by provider (not yet tested by us)" : "not available"}.</p>
        <p>Privacy: browser listening in Chrome/Edge may send audio to the browser vendor's speech service. Server voice sends audio to our AI provider. SHIV AI does not store recordings.</p>
      </div>
      <div className="card p-4 h-80 overflow-y-auto space-y-3" aria-live="polite">
        {turns.length === 0 && <p className="text-sm text-slate-500">{t("tap")}</p>}
        {turns.map((m, i) => <div key={i} dir="auto" className={`text-sm rounded-2xl px-4 py-2 max-w-[90%] whitespace-pre-wrap ${m.role === "user" ? "ml-auto bg-gradient-to-r from-brand to-violet text-white" : "bg-slate-100 dark:bg-white/10"}`}>{m.content}</div>)}
        {busy && <p className="text-sm animate-pulse text-slate-500">{phase === "transcribing" ? "Transcribing…" : "Thinking…"}</p>}
      </div>
      {err && <p role="alert" className="text-sm text-red-600">{err}</p>}
      {note && <p className="text-sm text-amber-600">{note}</p>}
      <div className="flex flex-wrap items-center gap-2">
        {phase === "listening"
          ? <button className="btn bg-red-600 text-white" onClick={stopListening}>⏹ {t("stop")}</button>
          : <button className="btn-primary" onClick={startListening} disabled={busy}>🎙️ {t("tap")}</button>}
        {phase === "speaking" && <button className="btn-ghost" onClick={pause}>⏸ {t("pause")}</button>}
        {phase === "paused" && <button className="btn-ghost" onClick={resume}>▶ {t("resume")}</button>}
        {(phase === "speaking" || phase === "paused") && <button className="btn-ghost" onClick={stopSpeaking}>✋ {t("stop")}</button>}
        <button className="btn-ghost" onClick={replay} disabled={!lastText.current}>🔁 {t("replay")}</button>
        <label className="text-sm flex items-center gap-1 ml-auto"><input type="checkbox" checked={speakAnswers} onChange={e => setSpeakAnswers(e.target.checked)} /> Speak answers</label>
      </div>
      <form onSubmit={submitText} className="flex gap-2">
        <input className="input flex-1" maxLength={4000} value={text} onChange={e => setText(e.target.value)} placeholder={t("placeholder")} />
        <button className="btn-primary" disabled={busy || !text.trim()}>{t("send")}</button>
      </form>
    </div>
  );
}
const FALLBACK: Personality[] = [{ id: "friendly_teacher", label: "Friendly Teacher Voice", description: "Warm and clear.", speed: 0.95, browser: { gender: "female", pitch: 1.05, rate: 0.95 } }];
