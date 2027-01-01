"""Database methods for the admin dashboard, support, feedback, announcements and settings."""
from datetime import datetime, timezone
from errors import NotFoundError, DatabaseError

def _now(): return datetime.now(timezone.utc).isoformat()

class AdminRepo:
    # analytics and users (staff only; no message or document content is ever returned)
    def admin_overview(self, days): return self._g(lambda: self.c.rpc("admin_overview", {"p_days": days}).execute().data)
    def admin_list_users(self, q, role, suspended, limit, offset):
        rows = self._g(lambda: self.c.rpc("admin_list_users", {"p_q": q, "p_role": role, "p_suspended": suspended, "p_limit": limit, "p_offset": offset}).execute().data) or []
        return [{k: v for k, v in r.items() if k != "total_count"} for r in rows], (rows[0]["total_count"] if rows else 0)
    def admin_get_user(self, uid):
        d = self._g(lambda: self.c.rpc("admin_get_user", {"p_id": uid}).execute().data)
        if not d: raise NotFoundError()
        return d
    def count_role(self, role): return self._g(lambda: self._t("profiles").select("id", count="exact").eq("role", role).limit(1).execute()).count or 0
    # support
    def create_support(self, uid, subject, body):
        r = self._g(lambda: self._t("support_requests").insert({"user_id": uid, "subject": subject}).execute().data)[0]
        try: self._g(lambda: self._t("support_messages").insert({"request_id": r["id"], "author_id": uid, "is_staff": False, "body": body}).execute())
        except DatabaseError:
            try: self._t("support_requests").delete().eq("id", r["id"]).execute()
            except Exception: pass
            raise
        return r
    def count_open_support(self, uid): return self._g(lambda: self._t("support_requests").select("id", count="exact").eq("user_id", uid).in_("status", ["open", "in_progress"]).limit(1).execute()).count or 0
    def list_support_user(self, uid, limit, offset):
        rows = self._g(lambda: self._t("support_requests").select("*").eq("user_id", uid).order("updated_at", desc=True).range(offset, offset + limit).execute().data); return rows[:limit], len(rows) > limit
    def get_support(self, rid, uid=None):
        q = self._t("support_requests").select("*").eq("id", rid)
        if uid: q = q.eq("user_id", uid)
        r = self._one(q)
        if not r: raise NotFoundError()
        r["messages"] = self._g(lambda: self._t("support_messages").select("id,author_id,is_staff,body,created_at").eq("request_id", rid).order("created_at").limit(500).execute().data)
        return r
    def add_support_message(self, rid, author, is_staff, body):
        m = self._g(lambda: self._t("support_messages").insert({"request_id": rid, "author_id": author, "is_staff": is_staff, "body": body}).execute().data)[0]
        self._g(lambda: self._t("support_requests").update({"updated_at": _now()}).eq("id", rid).execute()); return m
    def admin_list_support(self, status, limit, offset):
        q = self._t("support_requests").select("*")
        if status: q = q.eq("status", status)
        rows = self._g(lambda: q.order("updated_at", desc=True).range(offset, offset + limit).execute().data); more = len(rows) > limit; rows = rows[:limit]
        ids = list({r["user_id"] for r in rows})
        names = {p["id"]: p.get("full_name") for p in (self._g(lambda: self._t("profiles").select("id,full_name").in_("id", ids).execute().data) if ids else [])}
        return [{**r, "user_name": names.get(r["user_id"])} for r in rows], more
    def update_support(self, rid, f):
        if not self._g(lambda: self._t("support_requests").update({**f, "updated_at": _now()}).eq("id", rid).execute().data): raise NotFoundError()
    # feedback
    def create_feedback(self, uid, f): return self._g(lambda: self._t("feedback").insert({**f, "user_id": uid}).execute().data)[0]
    def admin_list_feedback(self, status, kind, limit, offset):
        q = self._t("feedback").select("*")
        if status: q = q.eq("status", status)
        if kind: q = q.eq("kind", kind)
        rows = self._g(lambda: q.order("created_at", desc=True).range(offset, offset + limit).execute().data); return rows[:limit], len(rows) > limit
    def update_feedback(self, fid, status):
        if not self._g(lambda: self._t("feedback").update({"status": status}).eq("id", fid).execute().data): raise NotFoundError()
    # announcements
    def active_announcements(self):
        n = _now()
        return self._g(lambda: self._t("announcements").select("id,title,body,level,starts_at,ends_at").eq("active", True).lte("starts_at", n).or_(f"ends_at.is.null,ends_at.gt.{n}").order("starts_at", desc=True).limit(5).execute().data)
    def admin_list_announcements(self): return self._g(lambda: self._t("announcements").select("*").order("created_at", desc=True).limit(200).execute().data)
    def create_announcement(self, uid, f): return self._g(lambda: self._t("announcements").insert({**f, "created_by": uid}).execute().data)[0]
    def update_announcement(self, aid, f):
        d = self._g(lambda: self._t("announcements").update({**f, "updated_at": _now()}).eq("id", aid).execute().data)
        if not d: raise NotFoundError()
        return d[0]
    def delete_announcement(self, aid):
        if not self._g(lambda: self._t("announcements").delete().eq("id", aid).execute().data): raise NotFoundError()
    # settings and audit
    def get_settings(self): return self._g(lambda: self._t("system_settings").select("key,value,updated_by,updated_at").execute().data)
    def set_setting(self, key, value, uid): self._g(lambda: self._t("system_settings").upsert({"key": key, "value": value, "updated_by": uid, "updated_at": _now()}, on_conflict="key").execute())
    def delete_setting(self, key): self._g(lambda: self._t("system_settings").delete().eq("key", key).execute())
    def list_audit(self, action, actor, limit, offset):
        q = self._t("audit_logs").select("id,actor_id,action,target_id,details,request_id,created_at")
        if action: q = q.eq("action", action)
        if actor: q = q.eq("actor_id", actor)
        rows = self._g(lambda: q.order("created_at", desc=True).range(offset, offset + limit).execute().data); return rows[:limit], len(rows) > limit
