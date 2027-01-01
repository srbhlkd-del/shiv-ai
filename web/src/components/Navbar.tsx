import { useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";
import { UI_LANGS, useI18n, type UiLang } from "../lib/i18n";

export function Logo() {
  return <Link to="/" className="font-display text-xl font-extrabold tracking-tight">
    <span className="bg-gradient-to-r from-brand to-violet bg-clip-text text-transparent">SHIV</span> AI</Link>;
}
export default function Navbar() {
  const { user, signOut, role } = useAuth();
  const { theme, toggle } = useTheme();
  const nav = useNavigate();
  const { t, lang, setLang } = useI18n();
  const [open, setOpen] = useState(false);
  const link = ({ isActive }: { isActive: boolean }) =>
    `px-3 py-2 rounded-lg text-sm font-medium ${isActive ? "text-brand" : "hover:text-brand"}`;
  return (
    <header className="sticky top-0 z-20 backdrop-blur bg-paper/80 dark:bg-[#0b1230]/80 border-b border-slate-200/60 dark:border-white/10">
      <div className="mx-auto max-w-6xl flex items-center justify-between px-4 h-14">
        <Logo />
        <button className="md:hidden btn-ghost" aria-label="Menu" onClick={() => setOpen(o => !o)}>☰</button>
        <nav className={`${open ? "flex" : "hidden"} md:flex absolute md:static top-14 left-0 right-0 flex-col md:flex-row items-start md:items-center gap-1 bg-paper dark:bg-[#0b1230] md:bg-transparent p-4 md:p-0`} onClick={() => setOpen(false)}>
          <NavLink to="/" end className={link}>{t("home")}</NavLink>
          <NavLink to="/pricing" className={link}>{t("pricing")}</NavLink>
          <NavLink to={user ? "/app/support" : "/help"} className={link}>{t("help")}</NavLink>
          {user && <NavLink to="/app" end className={link}>{t("dashboard")}</NavLink>}
          {user && <NavLink to="/app/chat" className={link}>Chat</NavLink>}
          {user && <NavLink to="/app/documents" className={link}>Documents</NavLink>}
          {user && <NavLink to="/app/quiz" className={link}>Quiz</NavLink>}
          {user && <NavLink to="/app/billing" className={link}>Billing</NavLink>}
          {user && role && ["support", "admin", "super_admin"].includes(role) && <NavLink to="/admin" className={link}>Admin</NavLink>}
          {user && <NavLink to="/app/voice" className={link}>{t("voice")}</NavLink>}
          {user && <NavLink to="/app/translate" className={link}>{t("translate")}</NavLink>}
          <select aria-label="Interface language" className="input !w-auto !py-1.5" value={lang} onChange={e => setLang(e.target.value as UiLang)}>{UI_LANGS.map(u => <option key={u.code} value={u.code}>{u.label}</option>)}</select>
          <button className="btn-ghost !py-1.5" onClick={toggle} aria-label="Toggle theme">{theme === "dark" ? "☀️" : "🌙"}</button>
          {user ? (
            <>
              <NavLink to="/app/profile" className={link}>{t("profile")}</NavLink>
              <button className="btn-ghost !py-1.5" onClick={async () => { await signOut(); nav("/"); }}>{t("logout")}</button>
            </>
          ) : (
            <>
              <Link to="/login" className="btn-ghost !py-1.5">{t("login")}</Link>
              <Link to="/register" className="btn-primary !py-1.5">{t("signup")}</Link>
            </>
          )}
        </nav>
      </div>
    </header>
  );
}
