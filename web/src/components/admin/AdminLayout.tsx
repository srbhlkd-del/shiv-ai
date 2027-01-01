import { createContext, useContext, useEffect, useState } from "react";
import { Link, NavLink, Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { ApiError, get } from "../../lib/api";
/* eslint-disable @typescript-eslint/no-explicit-any */
interface Me { id: string; role: string; email?: string; permissions: string[] }
const Ctx = createContext<{ me: Me; can: (p: string) => boolean } | null>(null);
export const useAdmin = () => { const c = useContext(Ctx); if (!c) throw new Error("outside AdminLayout"); return c; };

const MENU: { to: string; label: string; perm: string }[] = [
  { to: "/admin", label: "Overview", perm: "analytics.read" }, { to: "/admin/users", label: "Users", perm: "users.read" }, { to: "/admin/support", label: "Support", perm: "support.manage" },
  { to: "/admin/feedback", label: "Feedback", perm: "feedback.manage" }, { to: "/admin/announcements", label: "Announcements", perm: "announcements.read" },
  { to: "/admin/ai", label: "AI and voice", perm: "providers.read" }, { to: "/admin/languages", label: "Languages", perm: "languages.read" },
  { to: "/admin/subscriptions", label: "Subscriptions", perm: "billing.read" }, { to: "/admin/pricing", label: "Pricing and plans", perm: "billing.read" },
  { to: "/admin/settings", label: "Settings", perm: "settings.read" }, { to: "/admin/audit", label: "Audit log", perm: "audit.read" },
];
export default function AdminLayout() {
  const { user, loading, signOut } = useAuth(); const loc = useLocation();
  const [me, setMe] = useState<Me | null>(null); const [state, setState] = useState<"loading" | "denied" | "error" | "ok">("loading");
  useEffect(() => {
    if (!user) return; let live = true;
    get("/admin/me").then(r => { if (live) { setMe(r.data); setState("ok"); } }).catch(x => { if (live) setState(x instanceof ApiError && (x.status === 403 || x.status === 401) ? "denied" : "error"); });
    return () => { live = false; };
  }, [user]);
  if (loading) return <p className="p-10 text-center text-slate-500">Loading…</p>;
  if (!user || state === "denied") return <Navigate to="/admin/login" replace state={{ from: loc.pathname, denied: state === "denied" }} />;
  if (state === "error") return <p role="alert" className="p-10 text-center text-red-600">The admin service is not reachable. Try again later.</p>;
  if (!me) return <p className="p-10 text-center text-slate-500">Checking your access…</p>;
  const can = (p: string) => me.permissions.includes(p);
  return (
    <Ctx.Provider value={{ me, can }}>
      <div className="min-h-screen md:flex">
        <aside className="md:w-56 bg-navy text-white p-4 md:min-h-screen">
          <Link to="/admin" className="font-display text-lg font-extrabold">SHIV AI <span className="text-xs font-normal opacity-70">admin</span></Link>
          <p className="text-xs opacity-70 mt-1 break-all">{me.email} · {me.role.replace("_", " ")}</p>
          <nav className="mt-4 flex md:flex-col gap-1 flex-wrap" aria-label="Admin">
            {MENU.filter(m => can(m.perm)).map(m => <NavLink key={m.to} to={m.to} end={m.to === "/admin"} className={({ isActive }) => `rounded-lg px-3 py-1.5 text-sm ${isActive ? "bg-white/20 font-semibold" : "hover:bg-white/10"}`}>{m.label}</NavLink>)}
          </nav>
          <div className="mt-4 flex md:flex-col gap-1 text-sm"><Link to="/app" className="px-3 py-1.5 rounded-lg hover:bg-white/10">← Back to app</Link><button className="text-left px-3 py-1.5 rounded-lg hover:bg-white/10" onClick={() => signOut()}>Log out</button></div>
        </aside>
        <main className="flex-1 p-4 md:p-6 max-w-6xl"><Outlet /></main>
      </div>
    </Ctx.Provider>
  );
}
