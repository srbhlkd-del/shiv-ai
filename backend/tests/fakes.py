import uuid, re
from datetime import datetime, timezone
from errors import DatabaseError, NotFoundError
from ai.providers import AIResult

def now(): return datetime.now(timezone.utc).isoformat()

class FakeRepoBase:
    """In-memory stand-in that enforces the same ownership rules as the real repo."""
    def __init__(self):
        self.profiles, self.convs, self.msgs, self.usage, self.quizzes, self.attempts, self.saved = {}, {}, [], [], {}, [], {}
        self.docs, self.chunks, self.idem, self.audit, self.originals, self.deleted_users = {}, [], {}, [], {}, []
        self.fail, self.seq = set(), 0
        self.emails, self.settings, self.support, self.support_msgs, self.feedback, self.anns = {}, {}, {}, [], {}, {}
        self.plans = {p["id"]: dict(p, limits=dict(p["limits"])) for p in DEFAULT_PLANS}; self.prices, self.subs, self.pays, self.hooks, self.invoice_n, self.reminded = [], {}, [], {}, 0, []
    def _chk(self, name):
        if name in self.fail: raise DatabaseError(name)
    def add_user(self, uid, role="user", suspended=False, email=None, name=None):
        self.profiles[uid] = {"id": uid, "role": role, "is_suspended": suspended, "full_name": name, "language": "en", "teaching_mode": "student", "teaching_style": "teacher", "created_at": now()}
        self.emails[uid] = email or f"{uid[:4]}@x.test"
    def ping(self): return "ping" not in self.fail
    def ensure_profile(self, uid):
        self._chk("ensure_profile")
        if uid not in self.profiles: self.add_user(uid)
        return dict(self.profiles[uid])
    def get_profile(self, uid): return dict(self.profiles[uid]) if uid in self.profiles else None
    def update_profile(self, uid, f): self._chk("update_profile"); self.profiles[uid].update(f); return dict(self.profiles[uid])
    def set_suspension(self, uid, v):
        if uid not in self.profiles: raise NotFoundError()
        self.profiles[uid]["is_suspended"] = v
    def set_role(self, uid, r):
        if uid not in self.profiles: raise NotFoundError()
        self.profiles[uid]["role"] = r
    def _own(self, uid, cid):
        c = self.convs.get(cid)
        if not c or c["user_id"] != uid: raise NotFoundError()
        return c
    def list_conversations(self, uid, limit, offset, section=None):
        rows = [c for c in self.convs.values() if c["user_id"] == uid and (not section or c["section"] == section)]
        rows.sort(key=lambda c: c["updated_at"], reverse=True); sl = rows[offset:offset + limit + 1]
        return [self._pub(c) for c in sl[:limit]], len(sl) > limit
    def _pub(self, c): return {k: c[k] for k in ("id", "title", "section", "created_at", "updated_at")}
    def get_conversation(self, uid, cid): return self._pub(self._own(uid, cid))
    def rename_conversation(self, uid, cid, t): self._own(uid, cid)["title"] = t; return self._pub(self.convs[cid])
    def delete_conversation(self, uid, cid): self._own(uid, cid); del self.convs[cid]; self.msgs = [m for m in self.msgs if m["conversation_id"] != cid]
    def clear_conversations(self, uid):
        ids = [i for i, c in self.convs.items() if c["user_id"] == uid]
        for i in ids: self.delete_conversation(uid, i)
        return len(ids)
    def search_conversations(self, uid, q, limit):
        out = []
        for c in self.convs.values():
            if c["user_id"] == uid and (q.lower() in c["title"].lower() or any(q.lower() in m["content"].lower() for m in self.msgs if m["conversation_id"] == c["id"])):
                out.append({**self._pub(c), "snippet": None})
        return out[:limit]
    def list_messages(self, uid, cid, limit, before_seq=None):
        self._own(uid, cid); rows = [m for m in self.msgs if m["conversation_id"] == cid and (not before_seq or m["seq"] < before_seq)]
        rows.sort(key=lambda m: m["seq"], reverse=True); return list(reversed(rows[:limit])), len(rows) > limit
    def get_context(self, uid, cid, n):
        self._own(uid, cid); rows = [m for m in self.msgs if m["conversation_id"] == cid]; return [{"role": m["role"], "content": m["content"]} for m in rows[-n:]]
    def save_exchange(self, uid, cid, section, title, q, a, pt, ct, provider, model, meta):
        self._chk("save_exchange")
        if cid is None:
            cid = str(uuid.uuid4()); self.convs[cid] = {"id": cid, "user_id": uid, "title": title or "New chat", "section": section, "created_at": now(), "updated_at": now()}
        else: self._own(uid, cid); self.convs[cid]["updated_at"] = now()
        for role, content, meta_ in (("user", q, {}), ("assistant", a, meta)):
            self.seq += 1; self.msgs.append({"id": str(uuid.uuid4()), "conversation_id": cid, "user_id": uid, "role": role, "content": content, "seq": self.seq, "tokens_used": 0, "created_at": now(), "meta": meta_})
        self.usage.append({"user_id": uid, "feature": section, "tokens": pt + ct, "provider": provider}); return cid
    def usage_summary(self, uid, days):
        u = [x for x in self.usage if x["user_id"] == uid]; return {"totals": {"requests": len(u), "tokens": sum(x["tokens"] for x in u)}, "by_feature": [], "by_day": []}
    def count_requests_today(self, uid): return len([x for x in self.usage if x["user_id"] == uid])
    def log_usage(self, uid, feature, tokens=0): self._chk("log_usage"); self.usage.append({"user_id": uid, "feature": feature, "tokens": tokens})
    def create_quiz(self, uid, title, source, kind, qs): q = {"id": str(uuid.uuid4()), "user_id": uid, "title": title, "source": source, "kind": kind, "questions": qs}; self.quizzes[q["id"]] = q; return q
    def get_quiz(self, uid, qid):
        q = self.quizzes.get(qid)
        if not q or q["user_id"] != uid: raise NotFoundError()
        return q
    def save_attempt(self, uid, qid, sc, mx, ans, analysis): a = {"id": str(uuid.uuid4()), "user_id": uid, "quiz_id": qid, "score": sc, "max_score": mx, "answers": ans, "analysis": analysis, "created_at": now()}; self.attempts.append(a); return a
    def list_attempts(self, uid, limit): return [a for a in self.attempts if a["user_id"] == uid][-limit:]
    def create_saved(self, uid, f): r = {**f, "id": str(uuid.uuid4()), "user_id": uid, "created_at": now()}; self.saved[r["id"]] = r; return r
    def list_saved(self, uid, kind=None, limit=100): return [s for s in self.saved.values() if s["user_id"] == uid and (not kind or s["kind"] == kind)]
    def delete_saved(self, uid, sid):
        if sid not in self.saved or self.saved[sid]["user_id"] != uid: raise NotFoundError()
        del self.saved[sid]
    def count_documents(self, uid): return len([d for d in self.docs.values() if d["user_id"] == uid])
    def create_document(self, uid, f): self._chk("create_document"); d = {**f, "id": str(uuid.uuid4()), "user_id": uid, "created_at": now(), "chunk_count": 0, "storage_path": None}; self.docs[d["id"]] = d; return dict(d)
    def update_document(self, uid, did, f): self.get_document(uid, did); self.docs[did].update(f)
    def get_document(self, uid, did):
        d = self.docs.get(did)
        if not d or d["user_id"] != uid: raise NotFoundError()
        return dict(d)
    def list_documents(self, uid, limit, offset): rows = [dict(d) for d in self.docs.values() if d["user_id"] == uid]; return rows[offset:offset + limit], len(rows) > offset + limit
    def delete_document(self, uid, did):
        d = self.get_document(uid, did); del self.docs[did]; self.chunks = [c for c in self.chunks if c["document_id"] != did]; return d.get("storage_path")
    def insert_chunks(self, uid, did, rows):
        self._chk("insert_chunks")
        for r in rows: self.chunks.append({**r, "id": str(uuid.uuid4()), "document_id": did, "user_id": uid})
    def get_chunks(self, uid, did, pf=None, pt=None, limit=2000):
        self.get_document(uid, did)
        return sorted([c for c in self.chunks if c["document_id"] == did and c["user_id"] == uid and (not pf or (c.get("page") or 0) >= pf) and (not pt or (c.get("page") or 0) <= pt)], key=lambda c: c["idx"])[:limit]
    def match_chunks(self, uid, emb, query, doc_ids, k, model):
        words = [w for w in query.split(" | ") if w]; out = []
        for c in self.chunks:
            d = self.docs.get(c["document_id"])
            if c["user_id"] != uid or not d or d["user_id"] != uid or c["document_id"] not in doc_ids or d["status"] != "ready": continue
            sc = sum(1 for w in words if w in c["content"].lower()) / max(1, len(words))
            if sc > 0: out.append({"chunk_id": c["id"], "document_id": d["id"], "document_name": d["name"], "page": c.get("page"), "section": c.get("section"), "kind": c.get("kind", "text"), "content": c["content"], "score": sc})
        return sorted(out, key=lambda r: -r["score"])[:k]
    def upload_original(self, path, data, ct):
        self._chk("upload_original"); self.originals[path] = data
    def delete_originals(self, paths):
        for p in paths:
            if p: self.originals.pop(p, None)
    def idem_begin(self, uid, key, ep, h):
        k = (uid, key, ep)
        if k in self.idem: return "exists", self.idem[k]
        self.idem[k] = {"request_hash": h, "status": "processing", "response": None}; return "new", None
    def idem_complete(self, uid, key, ep, resp): self.idem[(uid, key, ep)].update(status="completed", response=resp)
    def idem_abort(self, uid, key, ep): self.idem.pop((uid, key, ep), None)
    def add_audit(self, actor, action, target, details, rid): self.audit.append({"actor": actor, "action": action, "target": target, "details": details})
    def export_all(self, uid): return {"profile": self.get_profile(uid), "conversations": [c for c in self.convs.values() if c["user_id"] == uid]}
    def delete_account(self, uid):
        self.deleted_users.append(uid); self.convs = {i: c for i, c in self.convs.items() if c["user_id"] != uid}; self.profiles.pop(uid, None)
        self.subs.pop(uid, None)
        for p in self.pays:
            if p.get("user_id") == uid: p["user_id"] = None     # financial records are kept, anonymised (same as the database does)


DEFAULT_PLANS = [
    {"id": "free", "name": "Free", "description": "Start", "features": ["a"], "limits": {"max_documents": 5, "max_file_mb": 5, "voice_daily": 20, "advanced_models": False}, "sort_order": 0, "active": True},
    {"id": "pro", "name": "Pro", "description": "More", "features": ["b"], "limits": {"daily_requests": 300, "max_documents": 50, "max_file_mb": 15, "voice_daily": 200, "advanced_models": True}, "sort_order": 1, "active": True},
    {"id": "premium", "name": "Premium", "description": "Most", "features": ["c"], "limits": {"daily_requests": 1000, "max_documents": 200, "max_file_mb": 15, "voice_daily": 1000, "advanced_models": True}, "sort_order": 2, "active": True}]
def _page(rows, limit, offset): return rows[offset:offset + limit], len(rows) > offset + limit
class AdminFake:
    def admin_overview(self, days):
        u = [x for x in self.usage]; feats = {}
        for x in u: feats[x["feature"]] = feats.get(x["feature"], 0) + 1
        return {"days": days, "users": {"total": len(self.profiles), "new_in_period": len(self.profiles), "active_1d": len({x["user_id"] for x in u}), "active_7d": len({x["user_id"] for x in u}), "active_30d": len({x["user_id"] for x in u}),
                "suspended": sum(p["is_suspended"] for p in self.profiles.values()), "by_role": {}}, "registrations_by_day": [], "usage": {"requests": len(u), "tokens": sum(x["tokens"] for x in u), "by_day": [], "by_feature": [{"feature": k, "requests": v, "tokens": 0} for k, v in feats.items()], "by_provider": []},
                "content": {"conversations": len(self.convs), "documents": len(self.docs), "quizzes": len(self.quizzes), "quiz_attempts": len(self.attempts), "saved_items": len(self.saved)},
                "support": {"open": sum(r["status"] == "open" for r in self.support.values()), "in_progress": 0}, "feedback": {"new": len(self.feedback), "average_rating": None}}
    def admin_list_users(self, q, role, suspended, limit, offset):
        rows = []
        for uid, p in self.profiles.items():
            if q and q.lower() not in (self.emails[uid] + (p["full_name"] or "")).lower() and q != uid: continue
            if role and p["role"] != role: continue
            if suspended is not None and p["is_suspended"] != suspended: continue
            rows.append({"id": uid, "email": self.emails[uid], "full_name": p["full_name"], "role": p["role"], "is_suspended": p["is_suspended"], "created_at": p["created_at"], "last_sign_in_at": None,
                         "requests_30d": len([x for x in self.usage if x["user_id"] == uid]), "tokens_30d": sum(x["tokens"] for x in self.usage if x["user_id"] == uid)})
        return rows[offset:offset + limit], len(rows)
    def admin_get_user(self, uid):
        if uid not in self.profiles: raise NotFoundError()
        p = self.profiles[uid]; return {"id": uid, "email": self.emails[uid], "full_name": p["full_name"], "role": p["role"], "is_suspended": p["is_suspended"], "counts": {"conversations": len([c for c in self.convs.values() if c["user_id"] == uid])}, "usage_30d": self.usage_summary(uid, 30)}
    def count_role(self, role): return len([p for p in self.profiles.values() if p["role"] == role])
    def create_support(self, uid, subject, body):
        r = {"id": str(uuid.uuid4()), "user_id": uid, "subject": subject, "status": "open", "priority": "normal", "assigned_to": None, "created_at": now(), "updated_at": now()}
        self.support[r["id"]] = r; self.support_msgs.append({"id": str(uuid.uuid4()), "request_id": r["id"], "author_id": uid, "is_staff": False, "body": body, "created_at": now()}); return dict(r)
    def count_open_support(self, uid): return len([r for r in self.support.values() if r["user_id"] == uid and r["status"] in ("open", "in_progress")])
    def list_support_user(self, uid, limit, offset): return _page([dict(r) for r in self.support.values() if r["user_id"] == uid], limit, offset)
    def get_support(self, rid, uid=None):
        r = self.support.get(rid)
        if not r or (uid and r["user_id"] != uid): raise NotFoundError()
        return {**r, "messages": [m for m in self.support_msgs if m["request_id"] == rid]}
    def add_support_message(self, rid, author, is_staff, body):
        m = {"id": str(uuid.uuid4()), "request_id": rid, "author_id": author, "is_staff": is_staff, "body": body, "created_at": now()}; self.support_msgs.append(m); return m
    def admin_list_support(self, status, limit, offset): return _page([{**r, "user_name": self.profiles[r["user_id"]]["full_name"]} for r in self.support.values() if not status or r["status"] == status], limit, offset)
    def update_support(self, rid, f):
        if rid not in self.support: raise NotFoundError()
        self.support[rid].update(f)
    def create_feedback(self, uid, f): r = {**f, "id": str(uuid.uuid4()), "user_id": uid, "status": "new", "created_at": now()}; self.feedback[r["id"]] = r; return r
    def admin_list_feedback(self, status, kind, limit, offset): return _page([r for r in self.feedback.values() if (not status or r["status"] == status) and (not kind or r["kind"] == kind)], limit, offset)
    def update_feedback(self, fid, status):
        if fid not in self.feedback: raise NotFoundError()
        self.feedback[fid]["status"] = status
    def active_announcements(self):
        n = now(); return [a for a in self.anns.values() if a["active"] and a["starts_at"] <= n and (not a.get("ends_at") or a["ends_at"] > n)]
    def admin_list_announcements(self): return list(self.anns.values())
    def create_announcement(self, uid, f): a = {"level": "info", "active": True, "starts_at": now(), "ends_at": None, **f, "id": str(uuid.uuid4()), "created_by": uid}; self.anns[a["id"]] = a; return a
    def update_announcement(self, aid, f):
        if aid not in self.anns: raise NotFoundError()
        self.anns[aid].update(f); return self.anns[aid]
    def delete_announcement(self, aid):
        if aid not in self.anns: raise NotFoundError()
        del self.anns[aid]
    def get_settings(self):
        self._chk("get_settings"); return [{"key": k, "value": v, "updated_by": None, "updated_at": None} for k, v in self.settings.items()]
    def set_setting(self, k, v, uid): self._chk("set_setting"); self.settings[k] = v
    def delete_setting(self, k): self.settings.pop(k, None)
    def list_audit(self, action, actor, limit, offset): return _page([{"id": i, "actor_id": a["actor"], "action": a["action"], "target_id": a["target"], "details": a["details"], "created_at": now()} for i, a in enumerate(reversed(self.audit)) if (not action or a["action"] == action) and (not actor or a["actor"] == actor)], limit, offset)
class BillingFake:
    def get_plans(self, include_inactive=False): return [dict(p) for p in sorted(self.plans.values(), key=lambda p: p["sort_order"]) if include_inactive or p["active"]]
    def update_plan(self, pid, f):
        if pid not in self.plans: raise NotFoundError()
        self.plans[pid].update(f); return self.plans[pid]
    def list_prices(self, active_only=True): return [dict(p) for p in self.prices if p["active"] or not active_only]
    def get_price_by_provider_id(self, provider, pid): return next((dict(p) for p in self.prices if p["provider"] == provider and p["provider_price_id"] == pid), None)
    def get_price_by_id(self, pid): return next((p for p in self.prices if p["id"] == pid), None)
    def create_price(self, row):
        for p in self.prices:
            if (p["plan_id"], p["interval"], p["currency"], p["provider"]) == (row["plan_id"], row["interval"], row["currency"], row["provider"]): p["active"] = False
        r = {**row, "id": str(uuid.uuid4()), "active": True, "created_at": now()}; self.prices.append(r); return r
    def deactivate_price(self, pid):
        p = self.get_price_by_id(pid)
        if not p: raise NotFoundError()
        p["active"] = False
    def get_subscription(self, uid): self._chk("get_subscription"); s = self.subs.get(uid); return dict(s) if s else None
    def get_subscription_by_provider(self, provider, sid): return next((dict(s) for s in self.subs.values() if s["provider"] == provider and s.get("provider_subscription_id") == sid), None)
    def upsert_subscription(self, uid, f):
        self._chk("upsert_subscription"); cur = self.subs.get(uid) or {"id": str(uuid.uuid4()), "user_id": uid, "created_at": now()}; cur.update(f); self.subs[uid] = cur; return dict(cur)
    def update_subscription(self, uid, f):
        if uid not in self.subs: raise NotFoundError()
        self.subs[uid].update(f)
    def get_payment(self, provider, pid): return next((dict(p) for p in self.pays if p["provider"] == provider and p["provider_payment_id"] == pid), None)
    def upsert_payment(self, provider, pid, f):
        self._chk("upsert_payment"); old = next((p for p in self.pays if p["provider"] == provider and p["provider_payment_id"] == pid), None)
        if old: old.update(f); return dict(old)
        r = {"id": str(uuid.uuid4()), "provider": provider, "provider_payment_id": pid, "created_at": now(), "paid_at": None, "invoice_number": None, **f}; self.pays.append(r); return dict(r)
    def next_invoice_number(self): self.invoice_n += 1; return f"SHIV-2026-{self.invoice_n:06d}"
    def list_payments_user(self, uid, limit, offset):
        cols = ("id", "subscription_id", "amount_minor", "currency", "status", "description", "invoice_number", "paid_at", "created_at")   # same columns as the real query
        return _page([{k: p.get(k) for k in cols} for p in reversed(self.pays) if p.get("user_id") == uid], limit, offset)
    def get_payment_user(self, uid, pid):
        p = next((p for p in self.pays if p["id"] == pid and p.get("user_id") == uid), None)
        if not p: raise NotFoundError()
        return dict(p)
    def admin_list_payments(self, status, limit, offset): return _page([dict(p) for p in reversed(self.pays) if not status or p["status"] == status], limit, offset)
    def admin_list_subscriptions(self, status, plan, limit, offset):
        rows = [{**{k: s.get(k) for k in ("user_id", "plan_id", "status", "interval", "currency", "amount_minor", "provider", "current_period_end", "cancel_at_period_end", "created_at")}, "email": self.emails.get(s["user_id"]), "full_name": None}
                for s in self.subs.values() if (not status or s["status"] == status) and (not plan or s["plan_id"] == plan)]
        return rows[offset:offset + limit], len(rows)
    def admin_billing_overview(self, days):
        live = [s for s in self.subs.values() if s["status"] in ("active", "trialing", "past_due")]; by = {}
        for s in live: by[s["plan_id"]] = by.get(s["plan_id"], 0) + 1
        paid = {}
        for p in self.pays:
            if p["status"] == "paid": paid[p["currency"]] = paid.get(p["currency"], 0) + p["amount_minor"]
        return {"days": days, "subscribers": {"active_total": len(live), "by_plan": by, "past_due": 0, "manual_grants": len([s for s in live if s["provider"] == "manual"]), "new_in_period": 0, "canceled_in_period": 0},
                "revenue_by_currency": [{"currency": c, "paid_minor": v, "payments": 1, "refunded_minor": 0} for c, v in paid.items()], "mrr_by_currency": [], "failed_payments_in_period": len([p for p in self.pays if p["status"] == "failed"])}
    def webhook_begin(self, provider, event_id, etype):
        self._chk("webhook_begin"); k = (provider, event_id); row = self.hooks.get(k)
        if row is None: self.hooks[k] = {"provider": provider, "event_id": event_id, "event_type": etype, "status": "received", "error": None, "attempts": 1, "received_at": now()}; return self.hooks[k], "new"
        if row["status"] in ("processed", "ignored"): return row, "duplicate"
        row["attempts"] += 1; row["status"] = "received"; return row, "retry"
    def webhook_finish(self, provider, event_id, status, error): self.hooks[(provider, event_id)].update(status=status, error=error)
    def admin_list_webhooks(self, status, limit): return [r for r in self.hooks.values() if not status or r["status"] == status][:limit]
    def count_feature_today(self, uid, features): return len([u for u in self.usage if u["user_id"] == uid and u["feature"] in features])
    def due_reminders(self, from_iso, until_iso): return [dict(s) for s in self.subs.values() if s["status"] == "active" and not s.get("cancel_at_period_end") and s["provider"] != "manual" and s.get("current_period_end") and from_iso < s["current_period_end"] <= until_iso]
    def mark_reminded(self, uid, period_end): self.subs[uid]["last_reminder_for"] = period_end; self.reminded.append(uid)
    def get_user_email(self, uid): return self.emails.get(uid)
class FakeGateway:
    def __init__(self, name): self.name, self.calls, self.fail, self.n = name, [], None, 0
    def _go(self, what, *a):
        self.calls.append((what, *a))
        if self.fail: raise self.fail
    def create_price(self, plan_id, plan_name, interval, currency, amount_minor): self._go("create_price", plan_id, interval, currency, amount_minor); self.n += 1; return f"{self.name}_price_{self.n}"
    def create_checkout(self, user_id, email, price_id, customer_id, success_url, cancel_url):
        self._go("create_checkout", user_id, price_id, customer_id, success_url, cancel_url)
        return {"provider": "stripe", "checkout_url": "https://checkout.example/s"} if self.name == "stripe" else {"provider": "razorpay", "key_id": "rzp_test", "subscription_id": "sub_new"}
    def change(self, sid, price_id, upgrade): self._go("change", sid, price_id, upgrade)
    def cancel(self, sid, at_period_end=True): self._go("cancel", sid, at_period_end)
    def resume(self, sid):
        from billing.gateways import Unsupported
        if self.name == "razorpay": raise Unsupported("Razorpay cannot undo a scheduled cancellation.")
        self._go("resume", sid)
    def portal(self, cid, url): self._go("portal", cid); return "https://portal.example/p"
class FakeRepo(FakeRepoBase, AdminFake, BillingFake): pass

class FakeAI:
    """Scripted AI engine. responder(system, messages, json_mode) -> str, or raise AllProvidersFailed."""
    configured_count = 1
    def __init__(self, responder=None): self.responder, self.calls = responder or (lambda s, m, j: "A fine answer."), []
    def complete(self, system, messages, json_mode=False, models=None):
        self.calls.append({"system": system, "messages": messages, "json": json_mode, "models": models})
        return AIResult(self.responder(system, messages, json_mode), 10, 20, "fake", "fake-1", 5)
    def health_report(self): return {"fake": {"ok": len(self.calls), "available": True}}
    def apply_runtime(self, priority, models): self.applied = (list(priority), dict(models))
