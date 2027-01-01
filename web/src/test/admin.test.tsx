import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";

const auth = vi.hoisted(() => ({ value: { user: { id: "u" } as unknown, loading: false, role: "admin", signIn: vi.fn(), signOut: vi.fn() } }));
vi.mock("../context/AuthContext", () => ({ useAuth: () => auth.value }));
vi.mock("../lib/supabase", () => ({ supabase: {}, supabaseConfigured: true }));
const api = vi.hoisted(() => {
  class ApiErr extends Error { status: number; constructor(status: number, m: string) { super(m); this.status = status; } }
  return { get: vi.fn(), post: vi.fn(), patch: vi.fn(), put: vi.fn(), del: vi.fn(), ApiErr };
});
const ApiErr = api.ApiErr;
vi.mock("../lib/api", () => ({ get: api.get, post: api.post, patch: api.patch, put: api.put, del: api.del, ApiError: api.ApiErr }));

import AdminLayout from "../components/admin/AdminLayout";
import AdminLogin from "../pages/admin/AdminLogin";
import Overview from "../pages/admin/Overview";
import Users from "../pages/admin/Users";
import AdminSettings from "../pages/admin/Settings";
import { I18nProvider } from "../lib/i18n";

const PERMS = {
  support: ["users.read", "support.manage", "feedback.manage", "announcements.read"],
  admin: ["users.read", "support.manage", "feedback.manage", "announcements.read", "analytics.read", "users.suspend", "announcements.manage", "audit.read", "providers.read", "settings.read", "languages.read", "subscriptions.read"],
};
const PERMS_SUPER = [...PERMS.admin, "roles.manage", "settings.write", "models.manage", "languages.manage", "voice.manage"];
const meFor = (role: string, perms: string[]) => ({ data: { id: "me", role, email: `${role}@x.test`, permissions: perms } });

const USERS = { data: { users: [{ id: "t1", email: "kid@x.test", full_name: "Kid", role: "user", is_suspended: false, requests_30d: 4, created_at: "2025-01-01T00:00:00Z" }], total: 1 }, page: { has_more: false } };
const DETAIL = { data: { id: "t1", email: "kid@x.test", full_name: "Kid", role: "user", is_suspended: false, counts: { conversations: 2 }, usage_30d: { totals: { requests: 4, tokens: 90 } } } };
const SETTINGS = { data: { settings: [{ key: "free_daily_requests", type: "int", description: "Daily limit", default: 100, value: 100, overridden: false }, { key: "maintenance_mode", type: "bool", description: "Maintenance", default: false, value: false, overridden: false }] } };

function mockApi(role: string, perms: string[]) {
  api.get.mockImplementation(async (p: string) => {
    if (p === "/admin/me") return meFor(role, perms);
    if (p.startsWith("/admin/users/t1")) return DETAIL;
    if (p.startsWith("/admin/users")) return USERS;
    if (p === "/admin/settings") return SETTINGS;
    if (p === "/admin/subscriptions") return { data: { available: false, note: "Arrives with ZIP 6." } };
    if (p.startsWith("/admin/overview")) return { data: { users: { total: 12, new_in_period: 3, active_1d: 1, active_7d: 2, active_30d: 5, suspended: 0, by_role: { user: 11, admin: 1 } }, registrations_by_day: [{ day: "2025-01-01", count: 3 }], usage: { requests: 40, tokens: 9000, by_day: [], by_feature: [], by_provider: [] }, content: { conversations: 5 }, support: { open: 2, in_progress: 1 }, feedback: { new: 4, average_rating: null }, billing: { subscribers: { active_total: 2, by_plan: { pro: 2 }, past_due: 0, manual_grants: 0, new_in_period: 1, canceled_in_period: 0 }, revenue_by_currency: [{ currency: "INR", paid_minor: 99800, payments: 2, refunded_minor: 0 }, { currency: "USD", paid_minor: 900, payments: 1, refunded_minor: 0 }], mrr_by_currency: [{ currency: "INR", mrr_minor: 49900 }], failed_payments_in_period: 1 } } };
    return { data: {} };
  });
}
const app = (path: string) => render(<I18nProvider><MemoryRouter initialEntries={[path]}><Routes>
  <Route path="/admin/login" element={<AdminLogin />} /><Route path="/admin" element={<AdminLayout />}><Route index element={<Overview />} /><Route path="users" element={<Users />} /><Route path="settings" element={<AdminSettings />} /><Route path="support" element={<p>support page</p>} /></Route>
  <Route path="/app" element={<p>user app</p>} /></Routes></MemoryRouter></I18nProvider>);
beforeEach(() => { vi.clearAllMocks(); auth.value.user = { id: "u" }; });

describe("admin area access", () => {
  it("sends a normal user (403 from the server) to the staff login with a message", async () => {
    api.get.mockRejectedValue(new ApiErr(403, "forbidden")); app("/admin/users");
    await waitFor(() => expect(screen.getByText("Staff sign in")).toBeTruthy()); expect(screen.getByRole("alert").textContent).toContain("does not have staff access");
  });
  it("sends anonymous visitors to the staff login", async () => { auth.value.user = null; app("/admin"); await waitFor(() => expect(screen.getByText("Staff sign in")).toBeTruthy()); expect(api.get).not.toHaveBeenCalled(); });
  it("shows an error, not an admin screen, when the server is unreachable", async () => { api.get.mockRejectedValue(new ApiErr(0, "network")); app("/admin"); await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("not reachable")); });
  it("menu is built from the server's permission list: support", async () => {
    mockApi("support", PERMS.support); app("/admin/users"); await waitFor(() => expect(screen.getByRole("navigation", { name: "Admin" })).toBeTruthy());
    const nav = screen.getByRole("navigation", { name: "Admin" }).textContent!; expect(nav).toContain("Users"); expect(nav).toContain("Support"); expect(nav).not.toContain("Overview"); expect(nav).not.toContain("Audit"); expect(nav).not.toContain("Settings");
  });
  it("menu for admin shows analytics and audit", async () => {
    mockApi("admin", PERMS.admin); app("/admin/users"); await waitFor(() => expect(screen.getByRole("navigation", { name: "Admin" })).toBeTruthy());
    const nav = screen.getByRole("navigation", { name: "Admin" }).textContent!; for (const x of ["Overview", "Audit log", "Settings", "Languages", "AI and voice"]) expect(nav).toContain(x);
  });
  it("support staff opening the overview are moved to a page they may use", async () => { mockApi("support", PERMS.support); app("/admin"); await waitFor(() => expect(screen.getByText("support page")).toBeTruthy()); });
});
describe("staff login", () => {
  it("signs out an account that the server says is not staff", async () => {
    auth.value.user = null; auth.value.signIn.mockResolvedValue(undefined); api.get.mockRejectedValue(new ApiErr(403, "no"));
    app("/admin/login"); fireEvent.change(screen.getByPlaceholderText("Staff email"), { target: { value: "a@b.co" } }); fireEvent.change(screen.getByPlaceholderText("Password"), { target: { value: "secret123" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(auth.value.signOut).toHaveBeenCalled()); expect(screen.getByRole("alert").textContent).toContain("does not have staff access");
  });
});
describe("overview", () => {
  it("shows real subscriber and revenue figures, one currency at a time and never added together", async () => {
    mockApi("admin", PERMS.admin); app("/admin");
    await waitFor(() => expect(screen.getByText("Total users")).toBeTruthy()); const t = screen.getByText(/Revenue in period/).textContent!;
    expect(t).toContain("₹998.00"); expect(t).toContain("$9.00"); expect(screen.getByText(/Paying\/active subscribers/).textContent).toContain("pro: 2"); expect(screen.getByText(/never converted/)).toBeTruthy();
  });
});
describe("users", () => {
  it("support staff can look but not suspend or change roles", async () => {
    mockApi("support", PERMS.support); app("/admin/users"); fireEvent.click(await screen.findByText("kid@x.test"));
    await waitFor(() => expect(screen.getByText(/Conversations: 2/)).toBeTruthy()); expect(screen.queryByRole("button", { name: "Suspend" })).toBeNull(); expect(screen.queryByText("Change role")).toBeNull();
  });
  it("admin can suspend with a reason", async () => {
    mockApi("admin", PERMS.admin); vi.spyOn(window, "prompt").mockReturnValue("spam"); api.patch.mockResolvedValue({ data: {} });
    app("/admin/users"); fireEvent.click(await screen.findByText("kid@x.test")); fireEvent.click(await screen.findByRole("button", { name: "Suspend" }));
    await waitFor(() => expect(api.patch).toHaveBeenCalledWith("/admin/users/t1/suspension", { suspended: true, reason: "spam" })); expect(screen.queryByText("Change role")).toBeNull();
  });
  it("does not suspend when the reason prompt is cancelled", async () => {
    mockApi("admin", PERMS.admin); vi.spyOn(window, "prompt").mockReturnValue(null); app("/admin/users"); fireEvent.click(await screen.findByText("kid@x.test")); fireEvent.click(await screen.findByRole("button", { name: "Suspend" }));
    expect(api.patch).not.toHaveBeenCalled();
  });
  it("only a super admin sees role controls", async () => {
    mockApi("super_admin", PERMS_SUPER); app("/admin/users"); fireEvent.click(await screen.findByText("kid@x.test")); await waitFor(() => expect(screen.getByText("Change role")).toBeTruthy());
  });
  it("sends the search text to the server", async () => {
    mockApi("support", PERMS.support); app("/admin/users"); await screen.findByText("kid@x.test"); fireEvent.change(screen.getByLabelText("Search users"), { target: { value: "kid" } });
    await waitFor(() => expect(api.get.mock.calls.some(c => String(c[0]).includes("q=kid"))).toBe(true));
  });
});
describe("settings", () => {
  it("is read-only for admins", async () => {
    mockApi("admin", PERMS.admin); app("/admin/settings"); await screen.findByText("free_daily_requests"); expect(screen.getByText(/Read-only/)).toBeTruthy(); expect((screen.getByLabelText("free_daily_requests") as HTMLInputElement).disabled).toBe(true); expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
  });
  it("super admin saves a changed value", async () => {
    mockApi("super_admin", PERMS_SUPER); api.put.mockResolvedValue({ data: {} }); app("/admin/settings"); await screen.findByText("free_daily_requests");
    const input = screen.getByLabelText("free_daily_requests") as HTMLInputElement; expect(input.disabled).toBe(false); fireEvent.change(input, { target: { value: "25" } });
    fireEvent.click(screen.getAllByRole("button", { name: "Save" })[0]); await waitFor(() => expect(api.put).toHaveBeenCalledWith("/admin/settings/free_daily_requests", { value: 25 }));
  });
  it("shows the server's validation message", async () => {
    mockApi("super_admin", PERMS_SUPER); api.put.mockRejectedValue(new ApiErr(422, "Invalid value for free_daily_requests.")); app("/admin/settings"); await screen.findByText("free_daily_requests");
    fireEvent.change(screen.getByLabelText("free_daily_requests"), { target: { value: "5" } }); fireEvent.click(screen.getAllByRole("button", { name: "Save" })[0]);
    await waitFor(() => expect(screen.getByRole("status").textContent).toContain("Invalid value"));
  });
});
