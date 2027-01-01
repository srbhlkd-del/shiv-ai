"""Database access (Supabase, service role, server-side only). Every query is scoped by user_id; failures raise DatabaseError loudly."""
import logging
from datetime import datetime, timezone, timedelta
from errors import DatabaseError, NotFoundError
from repo_admin import AdminRepo
from repo_billing import BillingRepo
log = logging.getLogger("shiv.db")

class SupabaseRepo(AdminRepo, BillingRepo):
    def __init__(self, settings, client=None):
        self.s, self._c = settings, client
    @property
    def c(self):
        if self._c is None:
            from supabase import create_client
            self._c = create_client(self.s.supabase_url, self.s.supabase_service_key)
        return self._c
    def _g(self, fn):
        try: return fn()
        except (NotFoundError, DatabaseError): raise
        except Exception as e:
            if getattr(e, "code", None) == "P0002": raise NotFoundError() from None
            log.error("database operation failed: %s", type(e).__name__)
            raise DatabaseError(type(e).__name__) from None
    def _t(self, n): return self.c.table(n)
    def _one(self, q):
        d = self._g(lambda: q.limit(1).execute().data); return d[0] if d else None

    def ping(self):
        try: self._t("profiles").select("id").limit(1).execute(); return True
        except Exception: return False
    # profiles
    def ensure_profile(self, uid):
        p = self._one(self._t("profiles").select("*").eq("id", uid))
        if p: return p
        self._g(lambda: self._t("profiles").upsert({"id": uid}, on_conflict="id", ignore_duplicates=True).execute())
        p = self._one(self._t("profiles").select("*").eq("id", uid))
        if not p: raise DatabaseError("profile_missing")
        return p
    def update_profile(self, uid, f): return self._g(lambda: self._t("profiles").update(f).eq("id", uid).execute().data)[0]
    def set_suspension(self, uid, v):
        if not self._g(lambda: self._t("profiles").update({"is_suspended": v}).eq("id", uid).execute().data): raise NotFoundError()
    def set_role(self, uid, role):
        if not self._g(lambda: self._t("profiles").update({"role": role}).eq("id", uid).execute().data): raise NotFoundError()
    def get_profile(self, uid): return self._one(self._t("profiles").select("*").eq("id", uid))
    # conversations
    def list_conversations(self, uid, limit, offset, section=None):
        q = self._t("conversations").select("id,title,section,created_at,updated_at").eq("user_id", uid)
        if section: q = q.eq("section", section)
        rows = self._g(lambda: q.order("updated_at", desc=True).range(offset, offset + limit).execute().data)
        return rows[:limit], len(rows) > limit
    def get_conversation(self, uid, cid):
        c = self._one(self._t("conversations").select("id,title,section,created_at,updated_at").eq("id", cid).eq("user_id", uid))
        if not c: raise NotFoundError()
        return c
    def rename_conversation(self, uid, cid, title):
        self.get_conversation(uid, cid)
        return self._g(lambda: self._t("conversations").update({"title": title}).eq("id", cid).eq("user_id", uid).execute().data)[0]
    def delete_conversation(self, uid, cid):
        self.get_conversation(uid, cid); self._g(lambda: self._t("conversations").delete().eq("id", cid).eq("user_id", uid).execute())
    def clear_conversations(self, uid):
        d = self._g(lambda: self._t("conversations").delete().eq("user_id", uid).execute().data); return len(d or [])
    def search_conversations(self, uid, q, limit): return self._g(lambda: self.c.rpc("search_conversations", {"p_user_id": uid, "p_q": q, "p_limit": limit}).execute().data) or []
    def list_messages(self, uid, cid, limit, before_seq=None):
        self.get_conversation(uid, cid)
        q = self._t("messages").select("id,role,content,tokens_used,created_at,seq,meta").eq("conversation_id", cid).eq("user_id", uid)
        if before_seq: q = q.lt("seq", before_seq)
        rows = self._g(lambda: q.order("seq", desc=True).limit(limit + 1).execute().data)
        return list(reversed(rows[:limit])), len(rows) > limit
    def get_context(self, uid, cid, n):
        self.get_conversation(uid, cid)
        rows = self._g(lambda: self._t("messages").select("role,content").eq("conversation_id", cid).eq("user_id", uid).order("seq", desc=True).limit(n).execute().data)
        return list(reversed(rows))
    def save_exchange(self, uid, cid, section, title, question, answer, ptok, ctok, provider, model, meta):
        return self._g(lambda: self.c.rpc("save_chat_exchange", {"p_user_id": uid, "p_conversation_id": cid, "p_section": section, "p_title": title, "p_question": question,
            "p_answer": answer, "p_prompt_tokens": ptok, "p_completion_tokens": ctok, "p_provider": provider, "p_model": model, "p_meta": meta}).execute().data)
    # usage
    def usage_summary(self, uid, days): return self._g(lambda: self.c.rpc("usage_summary", {"p_user_id": uid, "p_days": days}).execute().data)
    def count_requests_today(self, uid):
        since = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
        r = self._g(lambda: self._t("usage_events").select("id", count="exact").eq("user_id", uid).gte("created_at", since).limit(1).execute()); return r.count or 0
    def log_usage(self, uid, feature, tokens=0):
        self._g(lambda: self._t("usage_events").insert({"user_id": uid, "feature": feature, "tokens": max(0, tokens)}).execute())
    # quizzes
    def create_quiz(self, uid, title, source, kind, questions): return self._g(lambda: self._t("quizzes").insert({"user_id": uid, "title": title, "source": source, "kind": kind, "questions": questions}).execute().data)[0]
    def get_quiz(self, uid, qid):
        q = self._one(self._t("quizzes").select("*").eq("id", qid).eq("user_id", uid))
        if not q: raise NotFoundError()
        return q
    def save_attempt(self, uid, qid, score, max_score, answers, analysis):
        return self._g(lambda: self._t("quiz_attempts").insert({"user_id": uid, "quiz_id": qid, "score": score, "max_score": max_score, "answers": answers, "analysis": analysis}).execute().data)[0]
    def list_attempts(self, uid, limit): return self._g(lambda: self._t("quiz_attempts").select("id,quiz_id,score,max_score,analysis,created_at").eq("user_id", uid).order("created_at", desc=True).limit(limit).execute().data)
    # saved
    def create_saved(self, uid, f): return self._g(lambda: self._t("saved_items").insert({**f, "user_id": uid}).execute().data)[0]
    def list_saved(self, uid, kind=None, limit=100):
        q = self._t("saved_items").select("*").eq("user_id", uid)
        if kind: q = q.eq("kind", kind)
        return self._g(lambda: q.order("created_at", desc=True).limit(limit).execute().data)
    def delete_saved(self, uid, sid):
        if not self._g(lambda: self._t("saved_items").delete().eq("id", sid).eq("user_id", uid).execute().data): raise NotFoundError()
    # documents
    def count_documents(self, uid): return self._g(lambda: self._t("documents").select("id", count="exact").eq("user_id", uid).limit(1).execute()).count or 0
    def create_document(self, uid, f): return self._g(lambda: self._t("documents").insert({**f, "user_id": uid}).execute().data)[0]
    def update_document(self, uid, did, f): return self._g(lambda: self._t("documents").update({**f, "updated_at": datetime.now(timezone.utc).isoformat()}).eq("id", did).eq("user_id", uid).execute().data)
    def get_document(self, uid, did):
        d = self._one(self._t("documents").select("*").eq("id", did).eq("user_id", uid))
        if not d: raise NotFoundError()
        return d
    def list_documents(self, uid, limit, offset):
        rows = self._g(lambda: self._t("documents").select("id,name,ext,size_bytes,pages,status,error,chunk_count,embedding_model,meta,created_at").eq("user_id", uid).order("created_at", desc=True).range(offset, offset + limit).execute().data)
        return rows[:limit], len(rows) > limit
    def delete_document(self, uid, did):
        d = self.get_document(uid, did); self._g(lambda: self._t("documents").delete().eq("id", did).eq("user_id", uid).execute())
        return d.get("storage_path")
    def insert_chunks(self, uid, did, rows):
        for i in range(0, len(rows), 100):
            part = [{**r, "document_id": did, "user_id": uid, **({"embedding": "[" + ",".join(f"{x:.6f}" for x in r["embedding"]) + "]"} if r.get("embedding") else {})} for r in rows[i:i + 100]]
            self._g(lambda p=part: self._t("document_chunks").insert(p).execute())
    def get_chunks(self, uid, did, page_from=None, page_to=None, limit=2000):
        self.get_document(uid, did)
        q = self._t("document_chunks").select("id,document_id,idx,page,section,kind,content").eq("document_id", did).eq("user_id", uid)
        if page_from: q = q.gte("page", page_from)
        if page_to: q = q.lte("page", page_to)
        return self._g(lambda: q.order("idx").limit(limit).execute().data)
    def match_chunks(self, uid, embedding, query, doc_ids, k, model):
        emb = "[" + ",".join(f"{x:.6f}" for x in embedding) + "]" if embedding else None
        return self._g(lambda: self.c.rpc("match_chunks", {"p_user_id": uid, "p_embedding": emb, "p_query": query, "p_doc_ids": doc_ids, "p_k": k, "p_model": model}).execute().data) or []
    def upload_original(self, path, data, content_type):
        self._g(lambda: self.c.storage.from_(self.s.doc_bucket).upload(path, data, {"content-type": content_type, "upsert": "true"}))
    def delete_originals(self, paths):
        paths = [p for p in paths if p]
        if paths: self._g(lambda: self.c.storage.from_(self.s.doc_bucket).remove(paths))
    # idempotency
    def idem_begin(self, uid, key, endpoint, h):
        for _ in range(2):
            try:
                self.c.table("idempotency_keys").insert({"user_id": uid, "key": key, "endpoint": endpoint, "request_hash": h}).execute(); return "new", None
            except Exception as e:
                if getattr(e, "code", None) != "23505": raise DatabaseError(type(e).__name__) from None
            row = self._one(self._t("idempotency_keys").select("*").eq("user_id", uid).eq("key", key).eq("endpoint", endpoint))
            if row:
                age = datetime.now(timezone.utc) - datetime.fromisoformat(row["created_at"].replace("Z", "+00:00"))
                if age > timedelta(hours=24) or (row["status"] == "processing" and age > timedelta(minutes=2)): self.idem_abort(uid, key, endpoint); continue
                return "exists", row
        raise DatabaseError("idempotency_conflict")
    def idem_complete(self, uid, key, endpoint, response): self._g(lambda: self._t("idempotency_keys").update({"status": "completed", "response": response}).eq("user_id", uid).eq("key", key).eq("endpoint", endpoint).execute())
    def idem_abort(self, uid, key, endpoint): self._g(lambda: self._t("idempotency_keys").delete().eq("user_id", uid).eq("key", key).eq("endpoint", endpoint).execute())
    # audit / account
    def add_audit(self, actor, action, target, details, request_id):
        self._g(lambda: self._t("audit_logs").insert({"actor_id": actor, "action": action, "target_id": target, "details": details, "request_id": request_id}).execute())
    def export_all(self, uid):
        convs = self._g(lambda: self._t("conversations").select("*").eq("user_id", uid).limit(2000).execute().data)
        msgs = self._g(lambda: self._t("messages").select("conversation_id,role,content,created_at").eq("user_id", uid).order("seq").limit(20000).execute().data)
        by = {}
        for m in msgs: by.setdefault(m["conversation_id"], []).append(m)
        return {"exported_at": datetime.now(timezone.utc).isoformat(), "profile": self.get_profile(uid),
                "conversations": [{**c, "messages": by.get(c["id"], [])} for c in convs],
                "saved_items": self.list_saved(uid, limit=1000),
                "quiz_attempts": self._g(lambda: self._t("quiz_attempts").select("*").eq("user_id", uid).limit(1000).execute().data),
                "documents": self._g(lambda: self._t("documents").select("id,name,ext,size_bytes,pages,status,created_at").eq("user_id", uid).limit(1000).execute().data),
                "usage_events": self._g(lambda: self._t("usage_events").select("feature,tokens,provider,model,created_at").eq("user_id", uid).order("created_at", desc=True).limit(5000).execute().data)}
    def delete_account(self, uid):
        paths = [d.get("storage_path") for d in self._g(lambda: self._t("documents").select("storage_path").eq("user_id", uid).execute().data)]
        self.delete_originals(paths)
        self._g(lambda: self.c.auth.admin.delete_user(uid))
