// Source of truth: backend/languages.py -> shared/languages.json (run scripts/export_languages.py).
import data from "../../../shared/languages.json";
export interface Lang { code: string; name: string; native: string; bcp47: string; rtl: boolean; server_speech: boolean; ui: boolean }
export const LANGS = data as Lang[];
export const LANGUAGE_NAMES: string[] = LANGS.map(l => l.name);
export const findLang = (name: string): Lang => LANGS.find(l => l.name === name) ?? LANGS[0];
