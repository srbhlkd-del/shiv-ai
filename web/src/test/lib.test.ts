import { describe, expect, it } from "vitest";
import { LANGS, findLang } from "../lib/languages";
import { stripForSpeech, suggestLanguage } from "../lib/voice";
import { SECTIONS } from "../lib/constants";

describe("language catalog", () => {
  it("has unique codes and the key Indian languages", () => {
    expect(new Set(LANGS.map(l => l.code)).size).toBe(LANGS.length);
    expect(findLang("Marathi").bcp47).toBe("mr-IN"); expect(findLang("Hindi").code).toBe("hi"); expect(LANGS.length).toBeGreaterThanOrEqual(35);
  });
  it("marks languages without server speech honestly", () => { expect(findLang("Odia").server_speech).toBe(false); expect(findLang("Hindi").server_speech).toBe(true); });
  it("marks right-to-left languages", () => { expect(findLang("Urdu").rtl && findLang("Arabic").rtl).toBe(true); expect(findLang("Hindi").rtl).toBe(false); });
});
describe("voice helpers", () => {
  it("suggests a language from script, never from short text", () => {
    expect(suggestLanguage("これは日本語の文章です")).toBe("Japanese"); expect(suggestLanguage("मुझे यह समझाइए")).toBe("Hindi"); expect(suggestLanguage("Please explain")).toBeNull(); expect(suggestLanguage("ok")).toBeNull();
  });
  it("removes markdown before speaking", () => {
    const s = stripForSpeech("## Title\n**Bold** `x^2` [link](http://a.b)\n```py\nprint(1)\n```\n- item"); expect(s).not.toMatch(/[#*`[\]]/); expect(s).toContain("Bold"); expect(s).toContain("code omitted");
  });
});
describe("sections", () => { it("every tool section has tasks and an endpoint", () => { for (const s of SECTIONS) { expect(s.endpoint.startsWith("/")).toBe(true); if (s.endpoint.includes("tools")) expect(s.tasks?.length).toBeGreaterThan(0); } }); });
