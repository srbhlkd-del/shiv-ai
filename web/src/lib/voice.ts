import type { Personality } from "./api";

/* eslint-disable @typescript-eslint/no-explicit-any */
export function getRecognitionCtor(): any | null {
  const w = window as any;
  return w.SpeechRecognition || w.webkitSpeechRecognition || null;
}
export const browserTtsSupported = () => "speechSynthesis" in window;

export function stripForSpeech(md: string): string {
  return md.replace(/```[\s\S]*?```/g, " code omitted. ").replace(/`([^`]*)`/g, "$1")
    .replace(/!\[[^\]]*\]\([^)]*\)/g, "").replace(/\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/^#{1,6}\s*/gm, "").replace(/[*_~>|]/g, "").replace(/^\s*[-+]\s+/gm, "").replace(/\s+/g, " ").trim();
}
function chunks(text: string, max = 180): string[] {
  const parts = text.match(/[^.!?।。！？\n]+[.!?।。！？]*/g) ?? [text];
  const out: string[] = []; let cur = "";
  for (const p of parts) {
    if ((cur + p).length > max && cur) { out.push(cur.trim()); cur = ""; }
    cur += p + " ";
  }
  if (cur.trim()) out.push(cur.trim());
  return out;
}
const FEMALE = /female|woman|zira|heera|samantha|susan|hazel|aria|jenny|neerja|swara|kalpana|veena/i;
const MALE = /\bmale\b|david|mark|ravi|hemant|prabhat|madhur|guy|james/i;
export function pickVoice(bcp47: string, gender: string): SpeechSynthesisVoice | null {
  const base = bcp47.split("-")[0].toLowerCase();
  const all = speechSynthesis.getVoices().filter(v => v.lang.toLowerCase().startsWith(base));
  if (!all.length) return null;
  const re = gender === "male" ? MALE : FEMALE;
  return all.find(v => re.test(v.name)) ?? all.find(v => v.lang.toLowerCase() === bcp47.toLowerCase()) ?? all[0];
}
export const hasBrowserVoice = (bcp47: string) =>
  browserTtsSupported() && speechSynthesis.getVoices().some(v => v.lang.toLowerCase().startsWith(bcp47.split("-")[0].toLowerCase()));

export function speakBrowser(text: string, bcp47: string, p: Personality, speed: number, onEnd: () => void) {
  speechSynthesis.cancel();
  const list = chunks(text);
  let i = 0, cancelled = false;
  const voice = pickVoice(bcp47, p.browser.gender);
  const next = () => {
    if (cancelled || i >= list.length) { if (!cancelled) onEnd(); return; }
    const u = new SpeechSynthesisUtterance(list[i++]);
    u.lang = bcp47; if (voice) u.voice = voice;
    u.pitch = p.browser.pitch; u.rate = Math.max(0.5, Math.min(2, p.browser.rate * speed));
    u.onend = next; u.onerror = () => { if (!cancelled) { cancelled = true; onEnd(); } };
    speechSynthesis.speak(u);
  };
  next();
  return { cancel: () => { cancelled = true; speechSynthesis.cancel(); },
           pause: () => speechSynthesis.pause(), resume: () => speechSynthesis.resume() };
}

export function recorderMime(): string {
  for (const m of ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"])
    if (typeof MediaRecorder !== "undefined" && MediaRecorder.isTypeSupported(m)) return m;
  return "";
}

// Lightweight script check to SUGGEST a language. Same-script languages (e.g. Hindi/Marathi) can't be told apart.
export function suggestLanguage(text: string): string | null {
  const t = text.replace(/[\s\d\p{P}]/gu, "");
  if (t.length < 3) return null;
  const share = (re: RegExp) => (t.match(re)?.length ?? 0) / t.length;
  if (share(/[\u3040-\u30ff]/g) > 0.2) return "Japanese";
  if (share(/[\uac00-\ud7af]/g) > 0.3) return "Korean";
  if (share(/[\u4e00-\u9fff]/g) > 0.3) return "Chinese (Simplified)";
  if (share(/[\u0600-\u06ff]/g) > 0.3) return "Arabic";
  if (share(/[\u0e00-\u0e7f]/g) > 0.3) return "Thai";
  if (share(/[\u0400-\u04ff]/g) > 0.3) return "Russian";
  if (share(/[\u0900-\u097f]/g) > 0.3) return "Hindi";
  if (share(/[\u0980-\u09ff]/g) > 0.3) return "Bengali";
  if (share(/[\u0b80-\u0bff]/g) > 0.3) return "Tamil";
  if (share(/[\u0c00-\u0c7f]/g) > 0.3) return "Telugu";
  return null;
}
