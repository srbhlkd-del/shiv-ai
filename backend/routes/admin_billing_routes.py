from datetime import timedelta
from flask import Blueprint, g, request
from auth import require_roles
from billing.gateways import GatewayError
from billing.service import validate_limits
from errors import ApiError, NotFoundError, ok
from services import svc
from validation import GrantIn, PlanPatch, PriceIn, int_arg, parse_json, uuid_arg
from routes.admin_routes import ADMINS, SUPER, audit
from routes.helpers import not_found

bp = Blueprint("adminbilling", __name__, url_prefix="/v1/admin")
LIVE = ("active", "trialing", "past_due")

@bp.get("/billing/overview")
@require_roles(*ADMINS)
def overview(): return ok(svc().repo.admin_billing_overview(int_arg("days", 30, 1, 365)))

@bp.get("/billing/plans")
@require_roles(*ADMINS)
def plans():
    sv = svc(); return ok({"plans": list(sv.billing.plans(force=True).values()), "prices": sv.repo.list_prices(False), "providers_configured": sorted(sv.billing.gateways), "currencies": list(sv.settings.billing_currencies)})

@bp.patch("/billing/plans/<pid>")
@require_roles(*SUPER)
def plan_update(pid):
    b, sv = parse_json(PlanPatch), svc(); plan = sv.billing.plans(force=True).get(pid)
    if not plan: raise not_found("Plan")
    f = {k: v for k, v in b.model_dump(exclude_none=True).items() if k != "limits"}
    if b.limits is not None:
        merged = dict(plan.get("limits") or {})
        for k, v in b.limits.items():
            if v is None: merged.pop(k, None)
        merged.update(validate_limits({k: v for k, v in b.limits.items() if v is not None})); f["limits"] = merged
    if not f: raise ApiError("validation_error", "Nothing to change.", 422)
    if pid == "free" and f.get("active") is False: raise ApiError("forbidden", "The free plan cannot be deactivated.", 403)
    sv.repo.update_plan(pid, f); sv.billing.invalidate_plans(); audit("plan_updated", None, plan=pid, fields=sorted(f), limits=f.get("limits")); return ok({"updated": True})

@bp.post("/billing/prices")
@require_roles(*SUPER)
def price_create():
    b, sv = parse_json(PriceIn), svc(); plan = sv.billing.plans(force=True).get(b.plan)
    if not plan or b.plan == "free": raise ApiError("validation_error", "Prices can be set for paid plans only.", 422)
    if b.currency not in sv.settings.billing_currencies: raise ApiError("validation_error", "Currency is not enabled.", 422, details=[{"field": "currency", "message": "one of " + ", ".join(sv.settings.billing_currencies)}])
    gw = sv.billing.gateways.get(b.provider)
    if not gw: raise ApiError("provider_not_configured", f"{b.provider} is not configured on the server (API keys and webhook secret are required).", 409)
    try: pid = gw.create_price(b.plan, plan["name"], b.interval, b.currency, b.amount_minor)
    except GatewayError as e: raise ApiError("payment_provider_error", e.message, 502)
    row = sv.repo.create_price({"plan_id": b.plan, "interval": b.interval, "currency": b.currency, "amount_minor": b.amount_minor, "provider": b.provider, "provider_price_id": pid, "created_by": g.auth_user["id"]})
    audit("price_created", None, plan=b.plan, interval=b.interval, currency=b.currency, amount_minor=b.amount_minor, provider=b.provider)
    return ok({**row, "note": "Existing subscribers keep the price they signed up at. New checkouts use this price."}, 201)

@bp.delete("/billing/prices/<pid>")
@require_roles(*SUPER)
def price_deactivate(pid):
    pid = uuid_arg(pid)
    try: svc().repo.deactivate_price(pid)
    except NotFoundError: raise not_found("Price")
    audit("price_deactivated", pid); return ok({"deactivated": True})

@bp.get("/billing/payments")
@require_roles(*ADMINS)
def payments():
    st = request.args.get("status")
    if st and st not in ("pending", "paid", "failed", "refunded"): raise ApiError("validation_error", "Unknown status.", 422)
    lim, off = int_arg("limit", 25, 1, 100), int_arg("offset", 0, 0, 100000); rows, more = svc().repo.admin_list_payments(st, lim, off)
    return ok({"payments": rows}, pagination={"limit": lim, "offset": off, "has_more": more})

@bp.get("/billing/webhooks")
@require_roles(*ADMINS)
def webhooks():
    st = request.args.get("status")
    if st and st not in ("received", "processed", "ignored", "failed"): raise ApiError("validation_error", "Unknown status.", 422)
    return ok({"events": svc().repo.admin_list_webhooks(st, int_arg("limit", 50, 1, 200))})

@bp.get("/subscriptions")
@require_roles(*ADMINS)
def subscriptions():
    st, plan = request.args.get("status"), request.args.get("plan")
    if st and st not in ("incomplete", "active", "trialing", "past_due", "paused", "canceled", "expired"): raise ApiError("validation_error", "Unknown status.", 422)
    lim, off = int_arg("limit", 25, 1, 100), int_arg("offset", 0, 0, 100000); rows, total = svc().repo.admin_list_subscriptions(st, plan, lim, off)
    return ok({"subscriptions": rows, "total": total}, pagination={"limit": lim, "offset": off, "has_more": off + lim < total})

@bp.get("/users/<uid>/billing")
@require_roles(*ADMINS)
def user_billing(uid):
    uid = uuid_arg(uid)
    if not svc().repo.get_profile(uid): raise not_found("User")
    pays, _ = svc().repo.list_payments_user(uid, 20, 0); sub = svc().repo.get_subscription(uid)
    return ok({"subscription": {k: v for k, v in (sub or {}).items() if k not in ("provider_customer_id",)} or None, "payments": pays})

def _sub_target(uid):
    uid = uuid_arg(uid)
    if not svc().repo.get_profile(uid): raise not_found("User")
    return uid, svc().repo.get_subscription(uid)

@bp.post("/subscriptions/<uid>/grant")
@require_roles(*SUPER)
def grant(uid):
    b, sv = parse_json(GrantIn), svc(); uid, sub = _sub_target(uid); plan = sv.billing.plans(force=True).get(b.plan)
    if not plan or not plan["active"] or b.plan == "free": raise ApiError("validation_error", "Choose an active paid plan.", 422)
    if sub and sv.billing.has_access(sub) and sub["provider"] != "manual": raise ApiError("conflict", "This user has a paying subscription. Cancel it first.", 409)
    now = sv.billing.clock()
    sv.repo.upsert_subscription(uid, {"plan_id": b.plan, "status": "active", "provider": "manual", "interval": None, "currency": None, "amount_minor": None, "provider_customer_id": None, "provider_subscription_id": None, "provider_price_id": None,
        "current_period_start": now.isoformat(), "current_period_end": (now + timedelta(days=b.days)).isoformat(), "cancel_at_period_end": False, "canceled_at": None, "pending_plan_id": None, "pending_interval": None, "last_event_at": now.isoformat()})
    audit("plan_granted", uid, plan=b.plan, days=b.days); return ok({"user_id": uid, "plan": b.plan, "until": (now + timedelta(days=b.days)).isoformat()})

@bp.delete("/subscriptions/<uid>/grant")
@require_roles(*SUPER)
def revoke(uid):
    uid, sub = _sub_target(uid)
    if not sub or sub["provider"] != "manual" or sub.get("status") not in LIVE: raise ApiError("conflict", "This user has no active staff-granted plan.", 409)
    now = svc().billing.clock().isoformat(); svc().repo.update_subscription(uid, {"status": "canceled", "canceled_at": now}); audit("plan_revoked", uid, plan=sub["plan_id"]); return ok({"revoked": True})

@bp.post("/subscriptions/<uid>/cancel")
@require_roles(*SUPER)
def admin_cancel(uid):
    sv = svc(); uid, sub = _sub_target(uid)
    if not sub or sub["provider"] == "manual" or sub.get("status") not in LIVE: raise ApiError("conflict", "This user has no paying subscription to cancel.", 409)
    gw = sv.billing.gateways.get(sub["provider"])
    if not gw: raise ApiError("payments_unavailable", "This payment provider is not enabled on the server.", 503)
    try: gw.cancel(sub["provider_subscription_id"], True)
    except GatewayError as e: raise ApiError("payment_provider_error", e.message, 502)
    sv.repo.update_subscription(uid, {"cancel_at_period_end": True}); audit("subscription_canceled_by_admin", uid, plan=sub["plan_id"]); return ok({"cancel_at_period_end": True})
