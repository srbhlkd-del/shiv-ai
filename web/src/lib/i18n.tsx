import { createContext, useContext, useState, type ReactNode } from "react";
// Hindi and Marathi strings are first drafts and need native-speaker review before launch.
const D = {
  en: { home: "Home", pricing: "Pricing", help: "Help", dashboard: "Dashboard", profile: "Profile", voice: "Voice", translate: "Translate",
    login: "Log in", signup: "Sign up free", logout: "Log out", hello: "Hello", sub: "What would you like to understand today?",
    ask: "Ask", placeholder: "Ask SHIV AI anything…", recent: "Recent conversations", usage: "Your usage",
    voiceTitle: "Voice Assistant", tap: "Tap the mic and speak", stop: "Stop", replay: "Replay", pause: "Pause", resume: "Resume", send: "Send" },
  hi: { home: "होम", pricing: "मूल्य", help: "सहायता", dashboard: "डैशबोर्ड", profile: "प्रोफ़ाइल", voice: "आवाज़", translate: "अनुवाद",
    login: "लॉग इन", signup: "मुफ़्त साइन अप", logout: "लॉग आउट", hello: "नमस्ते", sub: "आज आप क्या समझना चाहेंगे?",
    ask: "पूछें", placeholder: "शिव AI से कुछ भी पूछें…", recent: "हाल की बातचीत", usage: "आपका उपयोग",
    voiceTitle: "वॉइस असिस्टेंट", tap: "माइक दबाएँ और बोलें", stop: "रोकें", replay: "फिर सुनें", pause: "विराम", resume: "जारी रखें", send: "भेजें" },
  mr: { home: "मुख्यपृष्ठ", pricing: "किंमत", help: "मदत", dashboard: "डॅशबोर्ड", profile: "प्रोफाइल", voice: "आवाज", translate: "भाषांतर",
    login: "लॉग इन", signup: "मोफत साइन अप", logout: "लॉग आउट", hello: "नमस्कार", sub: "आज तुम्हाला काय समजून घ्यायचे आहे?",
    ask: "विचारा", placeholder: "शिव AI ला काहीही विचारा…", recent: "अलीकडील संभाषणे", usage: "तुमचा वापर",
    voiceTitle: "व्हॉइस असिस्टंट", tap: "माइक दाबा आणि बोला", stop: "थांबवा", replay: "पुन्हा ऐका", pause: "विराम", resume: "पुन्हा सुरू करा", send: "पाठवा" },
} as const;
export type UiLang = keyof typeof D;
export type Key = keyof typeof D.en;
export const UI_LANGS: { code: UiLang; label: string; locale: string }[] = [
  { code: "en", label: "English", locale: "en-IN" }, { code: "hi", label: "हिन्दी", locale: "hi-IN" }, { code: "mr", label: "मराठी", locale: "mr-IN" },
];
const Ctx = createContext<{ lang: UiLang; setLang: (l: UiLang) => void; t: (k: Key) => string; locale: string }>(
  { lang: "en", setLang: () => {}, t: k => D.en[k], locale: "en-IN" });
export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setL] = useState<UiLang>(() => {
    const v = localStorage.getItem("ui_lang") as UiLang | null;
    return v && v in D ? v : "en";
  });
  const setLang = (l: UiLang) => { localStorage.setItem("ui_lang", l); setL(l); document.documentElement.lang = l; };
  const locale = UI_LANGS.find(u => u.code === lang)!.locale;
  return <Ctx.Provider value={{ lang, setLang, locale, t: k => D[lang][k] ?? D.en[k] }}>{children}</Ctx.Provider>;
}
export const useI18n = () => useContext(Ctx);
