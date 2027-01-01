import { supabase } from "./supabase";
const BASE = ((import.meta.env.VITE_API_URL as string) || "http://localhost:5000").replace(/\/$/, "");
const PREFIX = (import.meta.env.VITE_API_PREFIX as string) || "/v1";

export class ApiError extends Error {
  constructor(public status: number, message: string, public code?: string) { super(message); }
}
export interface Page { limit: number; offset?: number; has_more: boolean }
/* eslint-disable @typescript-eslint/no-explicit-any */
type Body = Record<string, unknown> | FormData | undefined;

async function raw(method: string, path: string, body?: Body): Promise<Response> {
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  if (!token) throw new ApiError(401, "Please log in again.", "missing_token");
  const isForm = body instanceof FormData;
  let res: Response;
  try {
    res = await fetch(`${BASE}${PREFIX}${path}`, {
      method, headers: { Authorization: `Bearer ${token}`, ...(body && !isForm ? { "Content-Type": "application/json" } : {}) },
      body: body ? (isForm ? body : JSON.stringify(body)) : undefined,
    });
  } catch { throw new ApiError(0, "Cannot reach the SHIV AI server. Check your internet connection.", "network"); }
  if (!res.ok) {
    const j = await res.json().catch(() => ({}));
    const e = j?.error; let msg: string = e?.message || "Something went wrong.";
    if (e?.details?.length) msg += " (" + e.details.slice(0, 2).map((d: any) => `${d.field}: ${d.message}`).join("; ") + ")";
    if (res.status === 401) msg = "Your session expired. Please log in again.";
    throw new ApiError(res.status, msg, e?.code);
  }
  return res;
}
async function json(method: string, path: string, body?: Body): Promise<{ data: any; page?: Page }> {
  const j = await (await raw(method, path, body)).json();
  return { data: j.data, page: j.pagination };
}
export const get = (p: string) => json("GET", p);
export const post = (p: string, b?: Body) => json("POST", p, b ?? {});
export const patch = (p: string, b: Body) => json("PATCH", p, b);
export const put = (p: string, b: Body) => json("PUT", p, b);
export const del = (p: string, b?: Body) => json("DELETE", p, b);
export const upload = (p: string, f: FormData) => json("POST", p, f);
export async function blob(method: string, path: string, body?: Body): Promise<Blob> { return (await raw(method, path, body)).blob(); }
export async function download(path: string, filename: string) {
  const b = await blob("GET", path); const url = URL.createObjectURL(b); const a = document.createElement("a");
  a.href = url; a.download = filename; a.click(); URL.revokeObjectURL(url);
}

// ---- typed helpers used by several pages ----
export interface AskPayload { message: string; mode?: string; style?: string; language?: string; second_language?: string; voice?: boolean; conversation_id?: string | null }
export interface AskResult { answer: string; conversation_id: string }
export async function ask(endpoint: string, payload: AskPayload): Promise<AskResult> {
  const { data } = await post(`/${endpoint}`, { ...payload }); return { answer: data.answer, conversation_id: data.conversation_id };
}
export interface Personality { id: string; label: string; description: string; speed: number; browser: { gender: string; pitch: number; rate: number } }
export interface VoiceConfig { server_stt: boolean; server_tts: boolean; personalities: Personality[]; notice: string; moderation_mode: string }
export const voiceConfig = async (): Promise<VoiceConfig> => (await get("/voice/config")).data;
export async function transcribe(b: Blob, language: string): Promise<string> {
  const f = new FormData(); f.append("audio", b, "speech"); f.append("language", language); return (await upload("/voice/transcribe", f)).data.text;
}
export const speakServer = (text: string, personality: string, language: string, speed: number) => blob("POST", "/voice/speak", { text, personality, language, speed });
export const translate = async (text: string, target_language: string, bilingual: boolean): Promise<string> => (await post("/translate", { text, target_language, bilingual })).data.translation;

export async function publicGet(path: string): Promise<any> {   // no login needed (plan list)
  let res: Response;
  try { res = await fetch(`${BASE}${PREFIX}${path}`); } catch { throw new ApiError(0, "Cannot reach the SHIV AI server.", "network"); }
  const j = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(res.status, j?.error?.message || "Something went wrong.", j?.error?.code);
  return j.data;
}
