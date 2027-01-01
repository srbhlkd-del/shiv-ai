import { useEffect, useState } from "react";
import { useAuth } from "../context/AuthContext";
import { get } from "../lib/api";
/* eslint-disable @typescript-eslint/no-explicit-any */
export default function AnnouncementBanner() {
  const { user } = useAuth(); const [items, setItems] = useState<any[]>([]);
  const dismissed = (): string[] => { try { return JSON.parse(localStorage.getItem("dismissed_announcements") || "[]"); } catch { return []; } };
  useEffect(() => { if (!user) { setItems([]); return; } let live = true; get("/announcements").then(r => { if (live) setItems(r.data.announcements.filter((a: any) => !dismissed().includes(a.id))); }).catch(() => {}); return () => { live = false; }; }, [user]);
  const hide = (id: string) => { localStorage.setItem("dismissed_announcements", JSON.stringify([...dismissed(), id].slice(-50))); setItems(i => i.filter(a => a.id !== id)); };
  const tone: Record<string, string> = { info: "bg-sky-50 text-sky-900 dark:bg-sky-500/15 dark:text-sky-100", warning: "bg-amber-50 text-amber-900 dark:bg-amber-500/15 dark:text-amber-100", success: "bg-emerald-50 text-emerald-900 dark:bg-emerald-500/15 dark:text-emerald-100" };
  return <>{items.map(a => <div key={a.id} role="status" className={`px-4 py-2 text-sm flex items-start justify-between gap-3 ${tone[a.level] ?? tone.info}`}><p dir="auto"><b>{a.title}</b> {a.body}</p><button aria-label="Dismiss announcement" onClick={() => hide(a.id)}>✕</button></div>)}</>;
}
