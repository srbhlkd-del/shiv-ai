"""Turns provider webhook payloads into ONE internal event shape. Field names follow the providers' public API docs.
They have NOT been checked against live provider traffic (see docs/TEST_REPORT.md): run a test-mode payment before launch."""
from datetime import datetime, timezone

def _ts(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)): return None
    try: return datetime.fromtimestamp(int(v), tz=timezone.utc)
    except (ValueError, OverflowError, OSError): return None
# Provider payloads are signed, but a changed API or a malformed event must never crash us: every field is type-checked here.
def _d(x): return x if isinstance(x, dict) else {}
def _str(x): return x if isinstance(x, str) and 0 < len(x) <= 200 else None
def _amt(x): return x if isinstance(x, int) and not isinstance(x, bool) and 0 <= x <= 1_000_000_000 else None
def _cur(x): return x.upper() if isinstance(x, str) and len(x) == 3 and x.isalpha() else ""
def _g(d, *path, default=None):
    for k in path:
        if isinstance(d, dict) and k in d: d = d[k]
        elif isinstance(d, list) and isinstance(k, int) and -len(d) <= k < len(d): d = d[k]
        else: return default
    return d if d is not None else default

STRIPE_STATUS = {"active": "active", "trialing": "trialing", "past_due": "past_due", "unpaid": "past_due", "canceled": "canceled", "incomplete": "incomplete", "incomplete_expired": "expired", "paused": "paused"}
RZP_STATUS = {"created": "incomplete", "authenticated": "incomplete", "active": "active", "pending": "past_due", "halted": "expired", "cancelled": "canceled", "completed": "expired", "expired": "expired", "paused": "paused"}

def ignored(provider, event_id, etype): return {"kind": "ignored", "provider": provider, "event_id": event_id, "type": etype}

def normalize_stripe(ev):
    et, eid, obj, created = _str(ev.get("type")) or "", _str(ev.get("id")) or "", _d(_g(ev, "data", "object", default={})), _ts(ev.get("created"))
    base = {"provider": "stripe", "event_id": eid, "type": et, "event_ts": created}
    if et in ("customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted"):
        item = _d(_g(obj, "items", "data", 0, default={}))
        st = _str(obj.get("status")); status = "canceled" if et.endswith("deleted") else STRIPE_STATUS.get(st, "incomplete")
        return {**base, "kind": "subscription", "user_id": _str(_g(obj, "metadata", "user_id")), "provider_customer_id": _str(obj.get("customer")), "provider_subscription_id": _str(obj.get("id")),
                "price_id": _str(_g(item, "price", "id")), "status": status, "period_start": _ts(obj.get("current_period_start") or item.get("current_period_start")),
                "period_end": _ts(obj.get("current_period_end") or item.get("current_period_end")), "cancel_at_period_end": obj.get("cancel_at_period_end") is True}
    if et in ("invoice.paid", "invoice.payment_succeeded"):
        sub = _str(obj.get("subscription")) or _str(_g(obj, "parent", "subscription_details", "subscription"))
        return {**base, "kind": "payment", "user_id": _str(_g(obj, "subscription_details", "metadata", "user_id")) or _str(_g(obj, "parent", "subscription_details", "metadata", "user_id")),
                "provider_subscription_id": sub, "provider_customer_id": _str(obj.get("customer")),
                "payment": {"id": _str(obj.get("id")), "invoice_id": _str(obj.get("id")), "amount_minor": _amt(obj.get("amount_paid")), "currency": _cur(obj.get("currency")),
                            "paid_at": _ts(_g(obj, "status_transitions", "paid_at")) or created, "receipt_url": _str(obj.get("hosted_invoice_url"))}}
    if et == "invoice.payment_failed":
        return {**base, "kind": "payment_failed", "provider_subscription_id": _str(obj.get("subscription")) or _str(_g(obj, "parent", "subscription_details", "subscription")),
                "payment": {"id": _str(obj.get("id")), "invoice_id": _str(obj.get("id")), "amount_minor": _amt(obj.get("amount_due")), "currency": _cur(obj.get("currency"))}}
    if et == "charge.refunded" and _str(obj.get("invoice")):
        return {**base, "kind": "refund", "payment": {"id": _str(obj.get("invoice"))}}
    return ignored("stripe", eid, et)

def normalize_razorpay(ev, event_id):
    et, pl = _str(ev.get("event")) or "", _d(ev.get("payload"))
    sub, pay, created = _d(_g(pl, "subscription", "entity", default={})), _d(_g(pl, "payment", "entity", default={})), _ts(ev.get("created_at"))
    base = {"provider": "razorpay", "event_id": event_id, "type": et, "event_ts": created}
    def sub_event(status=None):
        return {**base, "kind": "subscription", "user_id": _str(_g(sub, "notes", "user_id")), "provider_customer_id": _str(sub.get("customer_id")), "provider_subscription_id": _str(sub.get("id")), "price_id": _str(sub.get("plan_id")),
                "status": status or RZP_STATUS.get(_str(sub.get("status")), "incomplete"), "period_start": _ts(sub.get("current_start")), "period_end": _ts(sub.get("current_end")), "cancel_at_period_end": False}
    if et in ("subscription.activated", "subscription.updated", "subscription.pending", "subscription.halted", "subscription.paused", "subscription.resumed", "subscription.completed", "subscription.cancelled", "subscription.authenticated"):
        return sub_event()
    if et == "subscription.charged":
        return {**base, "kind": "payment", "user_id": _str(_g(sub, "notes", "user_id")), "provider_subscription_id": _str(sub.get("id")), "provider_customer_id": _str(sub.get("customer_id")), "price_id": _str(sub.get("plan_id")),
                "period_start": _ts(sub.get("current_start")), "period_end": _ts(sub.get("current_end")),
                "payment": {"id": _str(pay.get("id")), "invoice_id": _str(pay.get("invoice_id")), "amount_minor": _amt(pay.get("amount")), "currency": _cur(pay.get("currency")), "paid_at": _ts(pay.get("created_at")) or created, "receipt_url": None}}
    if et == "payment.failed":
        return {**base, "kind": "payment_failed", "provider_subscription_id": _str(_g(pay, "notes", "subscription_id")) or _str(pay.get("subscription_id")), "user_id": _str(_g(pay, "notes", "user_id")),
                "payment": {"id": _str(pay.get("id")), "invoice_id": _str(pay.get("invoice_id")), "amount_minor": _amt(pay.get("amount")), "currency": _cur(pay.get("currency"))}}
    if et in ("refund.processed", "refund.created"):
        ref = _d(_g(pl, "refund", "entity", default={})); return {**base, "kind": "refund", "payment": {"id": _str(ref.get("payment_id"))}}
    return ignored("razorpay", event_id, et)
