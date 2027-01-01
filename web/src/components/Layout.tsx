import { Link, Outlet } from "react-router-dom";
import Navbar from "./Navbar";
import AnnouncementBanner from "./AnnouncementBanner";
export default function Layout() {
  return (
    <div className="min-h-screen flex flex-col">
      <Navbar />
      <AnnouncementBanner />
      <main className="flex-1"><Outlet /></main>
      <footer className="border-t border-slate-200/60 dark:border-white/10 py-6 text-sm text-center text-slate-500">
        © {new Date().getFullYear()} SHIV AI · <Link to="/privacy" className="hover:text-brand">Privacy</Link> · <Link to="/terms" className="hover:text-brand">Terms</Link> · <Link to="/help" className="hover:text-brand">Help</Link> · <Link to="/app/support" className="hover:text-brand">Support</Link>
      </footer>
    </div>
  );
}
