"""Database methods for plans, prices, subscriptions, payments and webhook events."""
from datetime import datetime, timezone
from errors import NotFoundError, DatabaseError
def _now(): return datetime.now(timezone.utc).isoformat()

class BillingRepo:
    def get_plans(self, include_inactive=False):
        q = self._t("plans").select("*")
        if not include_inactive: q = q.eq("active", True)
        return self._g(lambda: q.order("sort_order").execute().data)
    def update_plan(self, pid, f):
        d = self._g(lambda: self._t("plans").update({**f, "updated_at": _now()}).eq("id", pid).execute().data)
        if not d: raise NotFoundError()
        return d[0]
    def list_prices(self, active_only=True):
        q = self._t("plan_prices").select("*")
        if active_only: q = q.eq("active", True)
        return self._g(lambda: q.order("created_at", desc=True).limit(500).execute().data)
    def get_price_by_provider_id(self, provider, pid): return self._one(self._t("plan_prices").select("*").eq("provider", provider).eq("provider_price_id", pid))
    def get_price_by_id(self, pid): return self._one(self._t("plan_prices").select("*").eq("id", pid))
    def create_price(self, row):
        self._g(lambda: self._t("plan_prices").update({"active": False}).eq("plan_id", row["plan_id"]).eq("interval", row["interval"]).eq("currency", row["currency"]).eq("provider", row["provider"]).eq("active", True).execute())
        return self._g(lambda: self._t("plan_prices").insert(row).execute().data)[0]
    def deactivate_price(self, pid):
        if not self._g(lambda: self._t("plan_prices").update({"active": False}).eq("id", pid).execute().data): raise NotFoundError()
    def get_subscription(self, uid): return self._one(self._t("subscriptions").select("*").eq("user_id", uid))
    def get_subscription_by_provider(self, provider, sid): return self._one(self._t("subscriptions").select("*").eq("provider", provider).eq("provider_subscription_id", sid))
    def upsert_subscription(self, uid, f): return self._g(lambda: self._t("subscriptions").upsert({"user_id": uid, **f, "updated_at": _now()}, on_conflict="user_id").execute().data)[0]
    def update_subscription(self, uid, f):
        if not self._g(lambda: self._t("subscriptions").update({**f, "updated_at": _now()}).eq("user_id", uid).execute().data): raise NotFoundError()
    def get_payment(self, provider, pid): return self._one(self._t("payments").select("*").eq("provider", provider).eq("provider_payment_id", pid))
    def upsert_payment(self, provider, pid, f):
        old = self.get_payment(provider, pid)
        if old: return self._g(lambda: self._t("payments").update(f).eq("id", old["id"]).execute().data)[0]
        return self._g(lambda: self._t("payments").insert({"provider": provider, "provider_payment_id": pid, **f}).execute().data)[0]
    def next_invoice_number(self): return self._g(lambda: self.c.rpc("next_invoice_number", {}).execute().data)
    def list_payments_user(self, uid, limit, offset):
        rows = self._g(lambda: self._t("payments").select("id,subscription_id,amount_minor,currency,status,description,invoice_number,paid_at,created_at").eq("user_id", uid).order("created_at", desc=True).range(offset, offset + limit).execute().data)
        return rows[:limit], len(rows) > limit
    def get_payment_user(self, uid, pid):
        p = self._one(self._t("payments").select("*").eq("id", pid).eq("user_id", uid))
        if not p: raise NotFoundError()
        return p
    def admin_list_payments(self, status, limit, offset):
        q = self._t("payments").select("*")
        if status: q = q.eq("status", status)
        rows = self._g(lambda: q.order("created_at", desc=True).range(offset, offset + limit).execute().data); return rows[:limit], len(rows) > limit
    def admin_list_subscriptions(self, status, plan, limit, offset):
        rows = self._g(lambda: self.c.rpc("admin_list_subscriptions", {"p_status": status, "p_plan": plan, "p_limit": limit, "p_offset": offset}).execute().data) or []
        return [{**{k: v for k, v in r.items() if k not in ("total_count", "bill_interval")}, "interval": r.get("bill_interval")} for r in rows], (rows[0]["total_count"] if rows else 0)
    def admin_billing_overview(self, days): return self._g(lambda: self.c.rpc("admin_billing_overview", {"p_days": days}).execute().data)
    def webhook_begin(self, provider, event_id, etype):
        try:
            return self.c.table("webhook_events").insert({"provider": provider, "event_id": event_id, "event_type": etype}).execute().data[0], "new"
        except Exception as e:
            if getattr(e, "code", None) != "23505": raise DatabaseError(type(e).__name__) from None
        row = self._one(self._t("webhook_events").select("*").eq("provider", provider).eq("event_id", event_id))
        if row and row["status"] in ("processed", "ignored"): return row, "duplicate"
        self._g(lambda: self._t("webhook_events").update({"status": "received", "attempts": (row or {}).get("attempts", 1) + 1}).eq("provider", provider).eq("event_id", event_id).execute()); return row, "retry"
    def webhook_finish(self, provider, event_id, status, error):
        self._g(lambda: self._t("webhook_events").update({"status": status, "error": error, "processed_at": _now()}).eq("provider", provider).eq("event_id", event_id).execute())
    def admin_list_webhooks(self, status, limit):
        q = self._t("webhook_events").select("*")
        if status: q = q.eq("status", status)
        return self._g(lambda: q.order("received_at", desc=True).limit(limit).execute().data)
    def count_feature_today(self, uid, features):
        since = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
        return self._g(lambda: self._t("usage_events").select("id", count="exact").eq("user_id", uid).in_("feature", list(features)).gte("created_at", since).limit(1).execute()).count or 0
    def due_reminders(self, from_iso, until_iso):
        return self._g(lambda: self._t("subscriptions").select("user_id,plan_id,amount_minor,currency,current_period_end,last_reminder_for").eq("status", "active").eq("cancel_at_period_end", False).neq("provider", "manual").gt("current_period_end", from_iso).lte("current_period_end", until_iso).limit(1000).execute().data)
    def mark_reminded(self, uid, period_end): self.update_subscription(uid, {"last_reminder_for": period_end})
    def get_user_email(self, uid):
        try: return self.c.auth.admin.get_user_by_id(uid).user.email
        except Exception: raise DatabaseError("user_lookup") from None
