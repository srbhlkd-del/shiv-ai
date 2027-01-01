import { afterEach, describe, expect, it, vi } from "vitest";
vi.mock("../lib/supabase", () => ({ supabase: { auth: { getSession: vi.fn() } } }));
import { supabase } from "../lib/supabase";
import { ApiError, get, post } from "../lib/api";

const session = (t: string | null) => vi.mocked(supabase.auth.getSession).mockResolvedValue({ data: { session: t ? { access_token: t } : null } } as never);
const respond = (status: number, body: unknown) => vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: status < 400, status, json: async () => body, blob: async () => new Blob(["x"]) }));
afterEach(() => vi.unstubAllGlobals());

describe("api client", () => {
  it("sends the bearer token and unwraps data and pagination", async () => {
    session("tok"); respond(200, { ok: true, data: { a: 1 }, pagination: { limit: 5, has_more: true } });
    const r = await get("/x"); expect(r.data).toEqual({ a: 1 }); expect(r.page?.has_more).toBe(true);
    const [url, init] = vi.mocked(fetch).mock.calls[0]; expect(String(url)).toContain("/v1/x"); expect((init as RequestInit).headers).toMatchObject({ Authorization: "Bearer tok" });
  });
  it("refuses to call without a session", async () => { session(null); await expect(get("/x")).rejects.toMatchObject({ status: 401, code: "missing_token" }); });
  it("shows validation details", async () => {
    session("t"); respond(422, { ok: false, error: { code: "validation_error", message: "Some fields are invalid.", details: [{ field: "mode", message: "bad" }] } });
    await expect(post("/x", {})).rejects.toThrow(/mode: bad/);
  });
  it("maps a 401 to a re-login message", async () => { session("t"); respond(401, { ok: false, error: { code: "token_expired", message: "x" } }); await expect(get("/x")).rejects.toThrow(/session expired/i); });
  it("explains network failures", async () => { session("t"); vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("fail"))); await expect(get("/x")).rejects.toMatchObject({ status: 0, code: "network" }); });
  it("keeps the server error code", async () => {
    session("t"); respond(429, { ok: false, error: { code: "daily_limit_reached", message: "limit" } });
    const e = await post("/x", {}).catch(x => x); expect(e).toBeInstanceOf(ApiError); expect(e.code).toBe("daily_limit_reached");
  });
});
