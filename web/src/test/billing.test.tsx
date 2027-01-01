import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";

const auth = vi.hoisted(() => ({ value: { user: { id: "u", email: "u@x.test" } as unknown, loading: false, role: "user" } }));
vi.mock("../context/AuthContext", () => ({ useAuth: () => auth.value }));
vi.mock("../lib/supabase", () => ({ supabase: {}, supabaseConfigured: true }));
const api = vi.hoisted(() => {
  class ApiErr extends Error { status: number; code?: string; constructor(status: number, m: string, code?: string) { super(m); this.status = status; this.code = code; } }
  return { get: vi.fn(), post: vi.fn(), patch: vi.fn(), put: vi.fn(), del: vi.fn(), publicGet: vi.fn(), download: vi.fn(), ApiErr };
});
vi.mock("../lib/api", () => ({ get: api.get, post: api.post, patch: api.patch, put: api.put, del: api.del, publicGet: api.publicGet, download: api.download, ApiError: api.ApiErr }));
const rzp = vi.hoisted(() => ({ openRazorpay: vi.fn() }));
vi.mock("../lib/razorpay", () => rzp);

import Pricing from "../pages/Pricing";
import Billing from "../pages/Billing";
import Subscriptions from "../pages/admin/Subscriptions";
import BillingPlans from "../pages/admin/BillingPlans";
import AdminLayout from "../components/admin/AdminLayout";
import { I18nProvider } from "../lib/i18n";
import { money } from "../lib/money";

const PLANS = { plans: [
  { id: "free", name: "Free", description: "Start", features: [], limits: { daily_requests: 30, max_documents: 5, advanced_models: false }, sort_order: 0, available: true, prices: [] },
  { id: "pro", name: "Pro", description: "More", features: ["Voice"], limits: { daily_requests: 300, max_documents: 50, advanced_models: true }, sort_order: 1, available: true, prices: [{ interval: "month", currency: "INR", amount_minor: 49900 }, { interval: "year", currency: "INR", amount_minor: 499000 }, { interval: "month", currency: "USD", amount_minor: 900 }] }],
  payments_enabled: true, currencies: ["INR", "USD"] };
const render_ = (path: string, ui: React.ReactNode, extra?: React.ReactNode) => render(<I18nProvider><MemoryRouter initialEntries={[path]}><Routes><Route path="*" element={ui} />{extra}</Routes></MemoryRouter></I18nProvider>);
beforeEach(() => { vi.clearAllMocks(); auth.value.user = { id: "u", email: "u@x.test" }; api.publicGet.mockResolvedValue(PLANS); });

describe("money", () => { it("formats minor units per currency", () => { expect(money(49900, "INR")).toContain("499.00"); expect(money(900, "USD", "en-US")).toBe("$9.00"); expect(money(null, "USD")).toBe("—"); }); });

describe("pricing page", () => {
  it("shows prices from the server for the chosen period and currency", async () => {
    render_("/pricing", <Pricing />); await screen.findByText("Pro"); expect(screen.getByText(/499\.00/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Yearly" })); expect(screen.getByText(/4,990\.00/)).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Currency"), { target: { value: "USD" } }); expect(screen.getByText(/\$9\.00/)).toBeTruthy(); expect((screen.getByRole("button", { name: "Yearly" }) as HTMLButtonElement).disabled).toBe(true);
  });
  it("sends logged-out visitors to sign up instead of starting a payment", async () => {
    auth.value.user = null; render_("/pricing", <Pricing />, <Route path="/register" element={<p>register page</p>} />); fireEvent.click(await screen.findByRole("button", { name: "Sign up to subscribe" }));
    await waitFor(() => expect(screen.getByText("register page")).toBeTruthy()); expect(api.post).not.toHaveBeenCalled();
  });
  it("Stripe: redirects to the hosted checkout and never marks anything as paid", async () => {
    const assign = vi.fn(); vi.stubGlobal("location", { ...window.location, assign }); api.post.mockResolvedValue({ data: { provider: "stripe", checkout_url: "https://checkout.stripe.test/s" } });
    render_("/pricing", <Pricing />); fireEvent.change(await screen.findByLabelText("Currency"), { target: { value: "USD" } }); fireEvent.click(screen.getByRole("button", { name: "Choose Pro" }));
    await waitFor(() => expect(assign).toHaveBeenCalledWith("https://checkout.stripe.test/s")); expect(api.post).toHaveBeenCalledWith("/billing/checkout", { plan: "pro", interval: "month", currency: "USD" }); expect(api.post).toHaveBeenCalledTimes(1); vi.unstubAllGlobals();
  });
  it("Razorpay: opens checkout; its success callback only returns to the billing page and calls no activation endpoint", async () => {
    api.post.mockResolvedValue({ data: { provider: "razorpay", key_id: "rzp_test", subscription_id: "sub_1" } }); let done: () => void = () => {};
    rzp.openRazorpay.mockImplementation(async (_p: unknown, d: () => void) => { done = d; });
    render_("/pricing", <Pricing />, <Route path="/app/billing" element={<p>billing page</p>} />); fireEvent.click(await screen.findByRole("button", { name: "Choose Pro" }));
    await waitFor(() => expect(rzp.openRazorpay).toHaveBeenCalled()); done(); await waitFor(() => expect(screen.getByText("billing page")).toBeTruthy()); expect(api.post.mock.calls.map(c => c[0])).toEqual(["/billing/checkout"]);
  });
  it("explains when the user already has a subscription, and when payments are off", async () => {
    api.post.mockRejectedValue(new api.ApiErr(409, "x", "already_subscribed")); render_("/pricing", <Pricing />); fireEvent.click(await screen.findByRole("button", { name: "Choose Pro" })); await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("Open Billing"));
  });
  it("disables purchase buttons when the server has payments switched off", async () => {
    api.publicGet.mockResolvedValue({ ...PLANS, payments_enabled: false }); render_("/pricing", <Pricing />); const b = await screen.findByRole("button", { name: /Choose Pro/ }) as HTMLButtonElement; expect(b.disabled).toBe(true); expect(screen.getByText(/not enabled on this server/)).toBeTruthy();
  });
});

const SUMMARY = { plan: { id: "pro", name: "Pro" }, active: true, subscription: { plan_id: "pro", status: "active", interval: "month", currency: "INR", amount_minor: 49900, current_period_end: "2030-01-01T00:00:00Z", cancel_at_period_end: false, provider: "razorpay" }, limits: { daily_requests: 300, voice_daily: 200, max_documents: 50 }, usage_today: { requests: 4, voice: 1 }, renewal_notice: null, can_manage_payment_method: false };
const mockBilling = (summary = SUMMARY) => api.get.mockImplementation(async (p: string) => (p === "/billing" ? { data: summary } : { data: { payments: [{ id: "p1", description: "SHIV AI Pro (month)", amount_minor: 49900, currency: "INR", status: "paid", invoice_number: "SHIV-2026-000001", paid_at: "2026-01-01T00:00:00Z", created_at: "2026-01-01T00:00:00Z" }, { id: "p2", description: "Payment failed", amount_minor: 49900, currency: "INR", status: "failed", invoice_number: null, created_at: "2026-02-01T00:00:00Z" }] } }));
describe("billing page", () => {
  it("shows plan, usage and payment history; invoices only for paid payments", async () => {
    api.download.mockResolvedValue(undefined); mockBilling(); render_("/app/billing", <Billing />); await screen.findByText("Pro"); expect(screen.getByText(/4 of 300 AI requests/)).toBeTruthy(); const rows = await screen.findAllByRole("row");
    expect(rows.filter(r => r.textContent!.includes("Invoice"))).toHaveLength(1); fireEvent.click(screen.getByText("Invoice")); expect(api.download).toHaveBeenCalledWith("/billing/invoices/p1", "SHIV-2026-000001.pdf");
  });
  it("cancel asks for confirmation and calls the server", async () => {
    mockBilling(); api.post.mockResolvedValue({ data: { note: "You keep your plan until the end of the period." } }); const c = vi.spyOn(window, "confirm");
    c.mockReturnValueOnce(false); render_("/app/billing", <Billing />); fireEvent.click(await screen.findByRole("button", { name: "Cancel subscription" })); expect(api.post).not.toHaveBeenCalled();
    c.mockReturnValue(true); fireEvent.click(screen.getByRole("button", { name: "Cancel subscription" })); await waitFor(() => expect(api.post).toHaveBeenCalledWith("/billing/cancel", {}));
  });
  it("a scheduled cancellation offers resume instead", async () => {
    mockBilling({ ...SUMMARY, subscription: { ...SUMMARY.subscription, cancel_at_period_end: true } }); render_("/app/billing", <Billing />); expect(await screen.findByRole("button", { name: "Resume subscription" })).toBeTruthy(); expect(screen.getByText(/Ends on/)).toBeTruthy();
  });
  it("staff-granted plans cannot be managed by the user", async () => {
    mockBilling({ ...SUMMARY, subscription: { ...SUMMARY.subscription, provider: "manual" } }); render_("/app/billing", <Billing />); await screen.findByText(/Granted by SHIV AI staff/); expect(screen.queryByRole("button", { name: "Cancel subscription" })).toBeNull();
  });
  it("after checkout it waits for the server and does not claim success on its own", async () => {
    mockBilling({ ...SUMMARY, active: false, plan: { id: "free", name: "Free" }, subscription: null as never }); render_("/app/billing?checkout=processing", <Billing />);
    expect(await screen.findByText(/Waiting for the payment provider/)).toBeTruthy(); expect(screen.queryByText(/Thank you|payment successful/i)).toBeNull(); expect(screen.getByText("Free")).toBeTruthy();
  });
  it("shows the server error when a change is refused", async () => {
    mockBilling(); api.post.mockRejectedValue(new api.ApiErr(409, "You are already on this plan.")); vi.spyOn(window, "confirm").mockReturnValue(true); render_("/app/billing", <Billing />); fireEvent.click(await screen.findByRole("button", { name: "Cancel subscription" }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("already on this plan"));
  });
});

const perms = (extra: string[]) => ["users.read", "support.manage", "feedback.manage", "announcements.read", "analytics.read", "users.suspend", "announcements.manage", "audit.read", "providers.read", "settings.read", "languages.read", "billing.read", ...extra];
function adminApp(path: string, extra: string[]) {
  api.get.mockImplementation(async (p: string) => {
    if (p === "/admin/me") return { data: { id: "me", role: "x", email: "s@x.test", permissions: perms(extra) } };
    if (p.startsWith("/admin/subscriptions")) return { data: { subscriptions: [{ user_id: "u1", email: "kid@x.test", plan_id: "pro", status: "active", interval: "month", currency: "INR", amount_minor: 49900, provider: "razorpay", current_period_end: "2030-01-01T00:00:00Z", cancel_at_period_end: false }, { user_id: "u2", email: "g@x.test", plan_id: "premium", status: "active", provider: "manual", current_period_end: "2030-01-01T00:00:00Z", cancel_at_period_end: false }], total: 2 }, page: { has_more: false } };
    if (p.startsWith("/admin/billing/payments")) return { data: { payments: [{ id: "x", provider: "stripe", amount_minor: 900, currency: "USD", status: "paid", invoice_number: "SHIV-2026-000001", paid_at: "2026-01-01T00:00:00Z" }] } };
    if (p === "/admin/billing/plans") return { data: { plans: [{ id: "free", name: "Free", active: true, limits: { max_documents: 5 } }, { id: "pro", name: "Pro", active: true, limits: { daily_requests: 300, max_documents: 50, advanced_models: true } }], prices: [{ id: "pr1", plan_id: "pro", interval: "month", currency: "INR", amount_minor: 49900, provider: "razorpay", active: true }], providers_configured: ["razorpay"], currencies: ["INR", "USD"] } };
    return { data: {} };
  });
  return render(<I18nProvider><MemoryRouter initialEntries={[path]}><Routes><Route path="/admin" element={<AdminLayout />}><Route path="subscriptions" element={<Subscriptions />} /><Route path="pricing" element={<BillingPlans />} /></Route></Routes></MemoryRouter></I18nProvider>);
}
describe("admin billing screens", () => {
  it("admin sees subscriptions and payments but no grant/cancel/price controls", async () => {
    adminApp("/admin/subscriptions", []); await screen.findByText("kid@x.test"); expect(screen.queryByRole("button", { name: "Grant" })).toBeNull(); expect(screen.queryByText("Revoke")).toBeNull(); expect(screen.queryByText("Cancel")).toBeNull(); expect(await screen.findByText("SHIV-2026-000001")).toBeTruthy();
  });
  it("super admin can grant, revoke and cancel with confirmation", async () => {
    api.post.mockResolvedValue({ data: {} }); api.del.mockResolvedValue({ data: {} }); vi.spyOn(window, "confirm").mockReturnValue(true); adminApp("/admin/subscriptions", ["billing.manage"]);
    fireEvent.click(await screen.findByText("Cancel")); await waitFor(() => expect(api.post).toHaveBeenCalledWith("/admin/subscriptions/u1/cancel", {}));
    fireEvent.click(screen.getByText("Revoke")); await waitFor(() => expect(api.del).toHaveBeenCalledWith("/admin/subscriptions/u2/grant"));
    fireEvent.change(screen.getByPlaceholderText("User id"), { target: { value: "u9" } }); fireEvent.click(screen.getByRole("button", { name: "Grant" })); await waitFor(() => expect(api.post).toHaveBeenCalledWith("/admin/subscriptions/u9/grant", { plan: "pro", days: 30 }));
  });
  it("plan editor is read-only for admins", async () => {
    adminApp("/admin/pricing", []); await screen.findByText(/Read-only/); expect((screen.getByLabelText("pro daily_requests") as HTMLInputElement).disabled).toBe(true); expect(screen.queryByRole("button", { name: "Create price" })).toBeNull();
  });
  it("super admin saves limits and creates a price in minor units after confirming", async () => {
    api.patch.mockResolvedValue({ data: {} }); api.post.mockResolvedValue({ data: {} }); vi.spyOn(window, "confirm").mockReturnValue(true); adminApp("/admin/pricing", ["billing.manage"]);
    fireEvent.change(await screen.findByLabelText("pro daily_requests"), { target: { value: "500" } }); fireEvent.click(screen.getAllByRole("button", { name: "Save limits" })[1]); await waitFor(() => expect(api.patch).toHaveBeenCalledWith("/admin/billing/plans/pro", { limits: { daily_requests: 500 } }));
    fireEvent.change(screen.getByLabelText("Amount"), { target: { value: "599.50" } }); fireEvent.click(screen.getByRole("button", { name: "Create price" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/admin/billing/prices", { plan: "pro", interval: "month", currency: "INR", amount_minor: 59950, provider: "razorpay" }));
  });
  it("refuses a zero or empty price before calling the server", async () => {
    adminApp("/admin/pricing", ["billing.manage"]); fireEvent.change(await screen.findByLabelText("Amount"), { target: { value: "0" } }); fireEvent.click(screen.getByRole("button", { name: "Create price" })); expect(api.post).not.toHaveBeenCalled(); expect(screen.getByRole("status").textContent).toContain("greater than zero");
  });
});
