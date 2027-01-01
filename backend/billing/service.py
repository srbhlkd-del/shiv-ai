"""Plans, entitlements and webhook processing. Entitlements come ONLY from the subscriptions table, which only this module (after a verified
webhook) or a super-admin grant can write."""
import logging, time, uuid
from datetime import datetime, timedelta, timezone
from errors import ApiError
from logsetup import log_event
log = logging.getLogger("shiv.billing")
ACCESS = ("active", "trialing", "past_due")
LIMIT_SCHEMA = {"daily_requests": (int, 1, 1_000_000), "max_documents": (int, 1, 10_000), "max_file_mb": (int, 1, 100), "voice_daily": (int, 0, 100_000), "advanced_models": (bool, None, None)}
DEFAULT_LIMITS = {"max_documents": 5, "max_file_mb": 5, "voice_daily": 20, "advanced_models": False}

class Ignored(Exception):
    def __init__(self, reason): super().__init__(reason); self.reason = reason
class Retry(Exception):
    def __init__(self, reason): super().__init__(reason); self.reason = reason

def parse_dt(v):
    if v is None or isinstance(v, datetime): return v
    try: return datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError: return None
def iso(v): return v.isoformat() if isinstance(v, datetime) else v

def validate_limits(d):
    if not isinstance(d, dict): raise ApiError("validation_error", "limits must be an object.", 422)
    out = {}
    for k, v in d.items():
        if k not in LIMIT_SCHEMA: raise ApiError("validation_error", f"Unknown limit '{k}'.", 422, details=[{"field": "limits." + k, "message": "unknown limit"}])
        t, lo, hi = LIMIT_SCHEMA[k]
        if t is bool:
            if not isinstance(v, bool): raise ApiError("validation_error", f"{k} must be true or false.", 422)
        elif isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi: raise ApiError("validation_error", f"{k} must be a whole number from {lo} to {hi}.", 422)
        out[k] = v
    return out

def _is_uuid(v):
    try: uuid.UUID(str(v)); return isinstance(v, str)
    except ValueError: return False

def monthly_equivalent(amount_minor, interval): return (amount_minor or 0) / 12 if interval == "year" else (amount_minor or 0)

class BillingService:
    def __init__(self, settings, repo, runtime, gateways=None, clock=None):
        self.s, self.repo, self.runtime, self.gateways = settings, repo, runtime, gateways or {}
        self.clock = clock or (lambda: datetime.now(timezone.utc)); self._plans, self._plans_exp = None, 0.0
    # ---------- plans and entitlements ----------
    def plans(self, force=False):
        if force or self._plans is None or time.monotonic() > self._plans_exp:
            try: rows = self.repo.get_plans(include_inactive=True)
            except Exception:
                if self._plans is None: raise
                return self._plans
            self._plans = {p["id"]: p for p in rows}; self._plans_exp = time.monotonic() + 30
        return self._plans
    def invalidate_plans(self): self._plans = None
    def rank(self, plan_id): return (self.plans().get(plan_id) or {}).get("sort_order", 0)
    def has_access(self, sub):
        if not sub or sub.get("status") not in ACCESS: return False
        end = parse_dt(sub.get("current_period_end"))
        return end is None or end + timedelta(days=self.s.billing_grace_days) > self.clock()    # a lost webhook can never give lifetime access
    def effective(self, uid):
        plans = self.plans(); sub = self.repo.get_subscription(uid); live = self.has_access(sub)
        plan = plans.get(sub["plan_id"]) if live else None
        plan = plan or plans["free"]; pid = plan["id"]
        lim = {**DEFAULT_LIMITS, **(plan.get("limits") or {})}
        if lim.get("daily_requests") is None: lim["daily_requests"] = self.runtime.get("free_daily_requests")
        lim["max_file_bytes"] = min(self.s.doc_max_bytes, lim["max_file_mb"] * 1024 * 1024)
        return {"plan_id": pid, "plan": plan, "subscription": sub, "paid": live and pid != "free", "limits": lim}
    # ---------- webhook processing ----------
    def process_event(self, ev):
        """Returns 'processed' or 'ignored'. Raises Retry (provider should resend). Idempotent: every write is an upsert."""
        k = ev["kind"]
        if k == "ignored": raise Ignored("event type not used")
        if k == "subscription": return self._subscription(ev)
        if k == "payment": return self._payment(ev)
        if k == "payment_failed": return self._payment_failed(ev)
        if k == "refund": return self._refund(ev)
        raise Ignored("unknown kind")
    def _sub_for(self, ev):
        sub = self.repo.get_subscription_by_provider(ev["provider"], ev.get("provider_subscription_id")) if ev.get("provider_subscription_id") else None
        if not sub and ev.get("user_id"): sub = self.repo.get_subscription(ev["user_id"])
        return sub
    @staticmethod
    def _cancel_flag(ev, existing):
        if ev["provider"] == "stripe": return bool(ev.get("cancel_at_period_end"))     # Stripe reports it on every event
        return bool(existing and existing.get("cancel_at_period_end") and ev["status"] in ACCESS)   # Razorpay does not: keep what we recorded when the user asked
    def _subscription(self, ev):
        price = self.repo.get_price_by_provider_id(ev["provider"], ev.get("price_id")) if ev.get("price_id") else None
        if not price: raise Ignored("price is not one of ours")
        existing = self._sub_for(ev); uid = ev.get("user_id") or (existing or {}).get("user_id")
        if not _is_uuid(uid) or not self.repo.get_profile(uid): raise Ignored("no matching user")
        if ev.get("status") not in ("incomplete", "active", "trialing", "past_due", "paused", "canceled", "expired") or not ev.get("provider_subscription_id"): raise Ignored("incomplete subscription data")
        last = parse_dt((existing or {}).get("last_event_at"))
        if existing and last and ev.get("event_ts") and ev["event_ts"] < last: raise Ignored("stale event (a newer one was already applied)")
        f = {"plan_id": price["plan_id"], "status": ev["status"], "interval": price["interval"], "currency": price["currency"], "amount_minor": price["amount_minor"], "provider": ev["provider"],
             "provider_subscription_id": ev["provider_subscription_id"], "provider_price_id": ev["price_id"], "provider_customer_id": ev.get("provider_customer_id") or (existing or {}).get("provider_customer_id"),
             "current_period_start": iso(ev.get("period_start")), "current_period_end": iso(ev.get("period_end")), "cancel_at_period_end": self._cancel_flag(ev, existing),
             "last_event_at": iso(ev.get("event_ts")) or iso(self.clock()), "pending_plan_id": None, "pending_interval": None}
        if ev["status"] in ("canceled", "expired"): f["canceled_at"] = iso(ev.get("event_ts")) or iso(self.clock())
        pend = (existing or {}).get("pending_plan_id")
        if existing and pend and price["plan_id"] == pend and ev["status"] in ACCESS:
            cur_end, new_end = parse_dt(existing.get("current_period_end")), ev.get("period_end")
            if cur_end and new_end and new_end <= cur_end and self.clock() < cur_end:     # provider already switched, but the paid period has not ended: keep what was paid for
                for key in ("plan_id", "interval", "currency", "amount_minor", "provider_price_id"): f[key] = existing[key]
                f["pending_plan_id"], f["pending_interval"] = pend, existing.get("pending_interval")
        elif existing and pend and price["plan_id"] != pend and self.rank(price["plan_id"]) < self.rank(existing["plan_id"]) and ev["status"] in ACCESS:
            cur_end, new_end = parse_dt(existing.get("current_period_end")), ev.get("period_end")
            if cur_end and new_end and new_end <= cur_end and self.clock() < cur_end: raise Ignored("downgrade is waiting for the period end")
        self.repo.upsert_subscription(uid, f); return "processed"
    def _payment(self, ev):
        sub = self._sub_for(ev); p = ev["payment"]
        if not sub and not ev.get("provider_subscription_id") and not _is_uuid(ev.get("user_id")): raise Ignored("payment event without a subscription reference")   # retrying could never help
        if not sub: raise Retry("subscription not seen yet")
        if not p.get("id") or p.get("amount_minor") is None or not p.get("currency"): raise Ignored("incomplete payment data")
        old = self.repo.get_payment(ev["provider"], p["id"])
        number = (old or {}).get("invoice_number") or self.repo.next_invoice_number()
        plan = self.plans().get(sub["plan_id"]) or {}
        self.repo.upsert_payment(ev["provider"], p["id"], {"user_id": sub["user_id"], "subscription_id": sub.get("id"), "provider_invoice_id": p.get("invoice_id"), "amount_minor": p["amount_minor"], "currency": p["currency"],
            "status": "paid", "description": f"SHIV AI {plan.get('name', sub['plan_id'])} ({sub.get('interval') or 'subscription'})", "plan_id": sub["plan_id"], "receipt_url": p.get("receipt_url"),
            "invoice_number": number, "paid_at": iso(p.get("paid_at")) or iso(self.clock())})
        return "processed"
    def _payment_failed(self, ev):
        sub = self._sub_for(ev); p = ev["payment"]
        if not sub or not p.get("id") or p.get("amount_minor") is None or not p.get("currency"): raise Ignored("cannot attach the failed payment to a user")
        old = self.repo.get_payment(ev["provider"], p["id"])
        if old and old["status"] in ("paid", "refunded"): raise Ignored("payment already settled")
        self.repo.upsert_payment(ev["provider"], p["id"], {"user_id": sub["user_id"], "subscription_id": sub.get("id"), "provider_invoice_id": p.get("invoice_id"), "amount_minor": p["amount_minor"], "currency": p["currency"],
                                                          "status": "failed", "description": "Payment failed", "plan_id": sub["plan_id"]}); return "processed"
    def _refund(self, ev):
        pid = (ev.get("payment") or {}).get("id"); old = self.repo.get_payment(ev["provider"], pid) if pid else None
        if not old: raise Ignored("refund for an unknown payment")
        self.repo.upsert_payment(ev["provider"], pid, {"status": "refunded"}); return "processed"

def handle_webhook(billing, provider, event_id, event_type, ev):
    """Replay-safe: each (provider, event id) is stored first. Duplicates return 'duplicate'; failures are stored and re-raised so the provider retries."""
    repo = billing.repo; row, state = repo.webhook_begin(provider, event_id, event_type)
    if state == "duplicate": return "duplicate"
    try: result = billing.process_event(ev)
    except Ignored as e:
        repo.webhook_finish(provider, event_id, "ignored", e.reason[:120]); log_event(log, "webhook_ignored", provider=provider, type=event_type, reason=e.reason); return "ignored"
    except Retry as e:
        repo.webhook_finish(provider, event_id, "failed", e.reason[:120]); raise
    except Exception as e:
        repo.webhook_finish(provider, event_id, "failed", type(e).__name__); raise
    repo.webhook_finish(provider, event_id, "processed", None); log_event(log, "webhook_processed", provider=provider, type=event_type); return result
