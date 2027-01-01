import hashlib, json, logging
from datetime import datetime, timezone
from flask import Blueprint, Response, g, request
from auth import require_auth
from billing.events import normalize_razorpay, normalize_stripe
from billing.gateways import GatewayError, Unsupported
from billing.invoice import render_invoice_pdf
from billing.service import Retry, handle_webhook, monthly_equivalent, parse_dt
from billing.signatures import SignatureError, verify_razorpay, verify_stripe
from errors import ApiError, NotFoundError, fail, ok
from logsetup import log_event
from services import svc
from validation import ChangeIn, CheckoutIn, int_arg, parse_json, uuid_arg
from routes.helpers import entitlements, not_found
log = logging.getLogger("shiv.billing")
MAX_WEBHOOK_BYTES = 1_000_000

def public_sub(sub):
    if not sub: return None
    return {k: sub.get(k) for k in ("plan_id", "status", "interval", "currency", "amount_minor", "current_period_end", "cancel_at_period_end", "pending_plan_id", "pending_interval", "provider")}

def gateway_error(e):
    return ApiError("payment_provider_error", e.message, 409 if isinstance(e, Unsupported) else 502)

def pick_price(plan_id, interval, currency):
    s, sv = svc().settings, svc()
    cands = [p for p in sv.repo.list_prices(True) if p["plan_id"] == plan_id and p["interval"] == interval and p["currency"] == currency and p["provider"] in sv.billing.gateways]
    pref = [s.inr_provider if currency == "INR" else s.default_provider, "stripe", "razorpay"]
    for name in pref:
        for p in cands:
            if p["provider"] == name: return p
    return None

def create(limiter):
    bp = Blueprint("billing", __name__, url_prefix="/v1")
    post_limit = limiter.limit("20 per hour")

    @bp.get("/plans")
    def plans():
        sv, s = svc(), svc().settings
        prices = [p for p in sv.repo.list_prices(True) if p["provider"] in sv.billing.gateways and p["currency"] in s.billing_currencies]
        out = []
        for pl in sv.billing.plans(force=True).values():
            if not pl["active"]: continue
            lim = {**pl.get("limits", {})}
            if pl["id"] == "free" and lim.get("daily_requests") is None: lim["daily_requests"] = sv.runtime.get("free_daily_requests")
            row = {"id": pl["id"], "name": pl["name"], "description": pl["description"], "features": pl["features"], "limits": lim, "sort_order": pl["sort_order"], "available": pl["id"] == "free",
                   "prices": [{"interval": p["interval"], "currency": p["currency"], "amount_minor": p["amount_minor"]} for p in prices if p["plan_id"] == pl["id"]]}
            row["available"] = pl["id"] == "free" or bool(row["prices"]); out.append(row)
        return ok({"plans": sorted(out, key=lambda r: r["sort_order"]), "payments_enabled": bool(sv.billing.gateways), "currencies": sorted({p["currency"] for p in prices})})

    @bp.get("/billing")
    @require_auth
    def summary():
        u, sv, s = g.auth_user, svc(), svc().settings; ent = entitlements(u); sub = ent["subscription"]
        notice = None
        if ent["paid"] and sub and sub["provider"] != "manual" and not sub.get("cancel_at_period_end") and parse_dt(sub.get("current_period_end")):
            days = (parse_dt(sub["current_period_end"]) - sv.billing.clock()).days
            if 0 <= days <= s.reminder_days: notice = {"days_left": days, "amount_minor": sub.get("amount_minor"), "currency": sub.get("currency")}
        lim = {k: v for k, v in ent["limits"].items() if k != "max_file_bytes"}
        return ok({"plan": {"id": ent["plan_id"], "name": ent["plan"]["name"]}, "subscription": public_sub(sub), "active": ent["paid"], "limits": lim,
                   "usage_today": {"requests": sv.repo.count_requests_today(u["id"]), "voice": sv.repo.count_feature_today(u["id"], ("voice_stt", "voice_tts"))},
                   "renewal_notice": notice, "can_manage_payment_method": bool(sub and sub.get("provider") == "stripe" and sub.get("provider_customer_id")), "payments_enabled": bool(sv.billing.gateways)})

    @bp.post("/billing/checkout")
    @post_limit
    @require_auth
    def checkout():
        b, u, sv, s = parse_json(CheckoutIn), g.auth_user, svc(), svc().settings
        if not sv.billing.gateways: raise ApiError("payments_unavailable", "Online payments are not enabled yet.", 503)
        plan = sv.billing.plans(force=True).get(b.plan)
        if not plan or not plan["active"] or b.plan == "free": raise ApiError("validation_error", "Choose an available paid plan.", 422, details=[{"field": "plan", "message": "unknown or not purchasable"}])
        if b.currency not in s.billing_currencies: raise ApiError("validation_error", "That currency is not supported.", 422, details=[{"field": "currency", "message": "one of " + ", ".join(s.billing_currencies)}])
        ent = entitlements(u)
        if ent["paid"] and ent["subscription"]["provider"] != "manual": raise ApiError("already_subscribed", "You already have a subscription. Use change plan instead.", 409)
        price = pick_price(b.plan, b.interval, b.currency)
        if not price: raise ApiError("price_unavailable", "This plan is not available for that billing period and currency.", 422)
        sub = ent["subscription"]; cust = sub.get("provider_customer_id") if sub and sub.get("provider") == price["provider"] else None
        try: res = sv.billing.gateways[price["provider"]].create_checkout(u["id"], u.get("email"), price["provider_price_id"], cust, f"{s.app_url}/app/billing?checkout=success", f"{s.app_url}/app/billing?checkout=cancel")
        except GatewayError as e: raise gateway_error(e)
        sv.repo.add_audit(u["id"], "checkout_started", None, {"plan": b.plan, "interval": b.interval, "currency": b.currency, "provider": price["provider"]}, g.request_id)
        return ok({**res, "note": "Your plan changes only after the payment provider confirms the payment. This can take a few seconds."})

    def _live_provider_sub():
        ent = entitlements(g.auth_user); sub = ent["subscription"]
        if not ent["paid"]: raise ApiError("no_subscription", "You do not have an active paid subscription.", 409)
        if sub["provider"] == "manual": raise ApiError("managed_by_staff", "This plan was granted by SHIV AI staff and cannot be changed here.", 409)
        gw = svc().billing.gateways.get(sub["provider"])
        if not gw: raise ApiError("payments_unavailable", "This payment provider is not enabled on the server.", 503)
        return ent, sub, gw

    @bp.post("/billing/change")
    @post_limit
    @require_auth
    def change():
        b, u, sv = parse_json(ChangeIn), g.auth_user, svc()
        ent, sub, gw = _live_provider_sub()
        if sub.get("cancel_at_period_end"): raise ApiError("cancellation_scheduled", "Your subscription is set to cancel. Resume it first, or wait for the period to end.", 409)
        if b.plan == "free": return _do_cancel(u, sub, gw)
        plan = sv.billing.plans().get(b.plan)
        if not plan or not plan["active"]: raise ApiError("validation_error", "Choose an available plan.", 422)
        if b.plan == sub["plan_id"] and b.interval == sub["interval"]: raise ApiError("same_plan", "You are already on this plan.", 409)
        if sub.get("pending_plan_id") == b.plan and sub.get("pending_interval") == b.interval: raise ApiError("change_pending", "This change is already scheduled for the end of your period.", 409)
        price = next((p for p in sv.repo.list_prices(True) if (p["plan_id"], p["interval"], p["currency"], p["provider"]) == (b.plan, b.interval, sub["currency"], sub["provider"])), None)
        if not price: raise ApiError("price_unavailable", "That plan is not available for your billing currency and period.", 422)
        if sv.billing.rank(b.plan) != sv.billing.rank(sub["plan_id"]): upgrade = sv.billing.rank(b.plan) > sv.billing.rank(sub["plan_id"])
        else: upgrade = b.interval == "year"
        try: gw.change(sub["provider_subscription_id"], price["provider_price_id"], upgrade)
        except GatewayError as e: raise gateway_error(e)
        if not upgrade: sv.repo.update_subscription(u["id"], {"pending_plan_id": b.plan, "pending_interval": b.interval})
        sv.repo.add_audit(u["id"], "plan_change_requested", None, {"from": sub["plan_id"], "to": b.plan, "interval": b.interval, "upgrade": upgrade}, g.request_id)
        return ok({"effective": "now" if upgrade else "period_end", "note": "An upgrade is charged by the provider (with proration) and your plan updates when the payment is confirmed." if upgrade else "Your current plan stays until the end of the paid period; the lower price starts at the next renewal."})

    def _do_cancel(u, sub, gw):
        try: gw.cancel(sub["provider_subscription_id"], True)
        except GatewayError as e: raise gateway_error(e)
        svc().repo.update_subscription(u["id"], {"cancel_at_period_end": True})
        svc().repo.add_audit(u["id"], "subscription_cancel_requested", None, {"plan": sub["plan_id"]}, g.request_id)
        return ok({"cancel_at_period_end": True, "access_until": sub.get("current_period_end"), "note": "You keep your plan until the end of the period you paid for."})

    @bp.post("/billing/cancel")
    @post_limit
    @require_auth
    def cancel():
        ent, sub, gw = _live_provider_sub()
        if sub.get("cancel_at_period_end"): raise ApiError("already_canceling", "Your subscription is already set to cancel at the end of the period.", 409)
        return _do_cancel(g.auth_user, sub, gw)

    @bp.post("/billing/resume")
    @post_limit
    @require_auth
    def resume():
        ent, sub, gw = _live_provider_sub()
        if not sub.get("cancel_at_period_end"): raise ApiError("not_canceling", "Your subscription is not set to cancel.", 409)
        try: gw.resume(sub["provider_subscription_id"])
        except GatewayError as e: raise gateway_error(e)
        svc().repo.update_subscription(g.auth_user["id"], {"cancel_at_period_end": False}); return ok({"cancel_at_period_end": False})

    @bp.post("/billing/portal")
    @post_limit
    @require_auth
    def portal():
        sub = entitlements(g.auth_user)["subscription"]; gw = svc().billing.gateways.get((sub or {}).get("provider"))
        if not sub or sub.get("provider") != "stripe" or not gw or not sub.get("provider_customer_id"): raise ApiError("no_portal", "There is no billing portal for your account.", 409)
        try: return ok({"url": gw.portal(sub["provider_customer_id"], f"{svc().settings.app_url}/app/billing")})
        except GatewayError as e: raise gateway_error(e)

    @bp.get("/billing/payments")
    @require_auth
    def payments():
        lim, off = int_arg("limit", 20, 1, 50), int_arg("offset", 0, 0, 10000); rows, more = svc().repo.list_payments_user(g.auth_user["id"], lim, off)
        return ok({"payments": rows}, pagination={"limit": lim, "offset": off, "has_more": more})

    @bp.get("/billing/invoices/<pid>")
    @require_auth
    def invoice(pid):
        try: p = svc().repo.get_payment_user(g.auth_user["id"], uuid_arg(pid))
        except NotFoundError: raise not_found("Invoice")
        if p["status"] not in ("paid", "refunded") or not p.get("invoice_number"): raise not_found("Invoice")
        s = svc().settings; plan = svc().billing.plans().get(p.get("plan_id")) or {}
        pdf = render_invoice_pdf(p, {"name": s.company_name, "address": s.company_address, "tax_id": s.company_tax_id}, g.auth_user.get("email"), plan.get("name", ""))
        return Response(pdf, mimetype="application/pdf", headers={"Content-Disposition": f'attachment; filename="{p["invoice_number"]}.pdf"', "Cache-Control": "no-store"})

    # ---------------- webhooks: authenticated ONLY by signature ----------------
    def _read():
        raw = request.get_data(cache=False)
        if len(raw) > MAX_WEBHOOK_BYTES: raise ApiError("payload_too_large", "Too large.", 413)
        return raw

    def _finish(provider, event_id, etype, internal):
        if not isinstance(event_id, str) or not 0 < len(event_id) <= 200: raise ApiError("bad_request", "Missing or invalid event id.", 400)
        try: result = handle_webhook(svc().billing, provider, event_id, etype, internal)
        except Retry: return fail("retry_later", "Not ready yet; please resend.", 503, headers={"Retry-After": "30"})
        return ok({"result": result})

    @limiter.exempt
    @bp.post("/webhooks/stripe")
    def stripe_webhook():
        s = svc().settings; raw = _read()
        try: verify_stripe(raw, request.headers.get("Stripe-Signature", ""), s.stripe_webhook_secret, s.webhook_tolerance_seconds)
        except SignatureError as e:
            log_event(log, "webhook_rejected", logging.WARNING, provider="stripe", reason=e.reason)
            return fail("webhook_not_configured", "Webhook is not configured.", 503) if e.reason == "not_configured" else fail("invalid_signature", "Invalid signature.", 400)
        try: ev = json.loads(raw)
        except ValueError: raise ApiError("bad_request", "Invalid JSON.", 400)
        if not isinstance(ev, dict): raise ApiError("bad_request", "Invalid event.", 400)
        return _finish("stripe", ev.get("id"), str(ev.get("type", ""))[:80], normalize_stripe(ev))

    @limiter.exempt
    @bp.post("/webhooks/razorpay")
    def razorpay_webhook():
        s = svc().settings; raw = _read()
        try: verify_razorpay(raw, request.headers.get("X-Razorpay-Signature", ""), s.razorpay_webhook_secret)
        except SignatureError as e:
            log_event(log, "webhook_rejected", logging.WARNING, provider="razorpay", reason=e.reason)
            return fail("webhook_not_configured", "Webhook is not configured.", 503) if e.reason == "not_configured" else fail("invalid_signature", "Invalid signature.", 400)
        try: ev = json.loads(raw)
        except ValueError: raise ApiError("bad_request", "Invalid JSON.", 400)
        if not isinstance(ev, dict): raise ApiError("bad_request", "Invalid event.", 400)
        eid = request.headers.get("X-Razorpay-Event-Id") or hashlib.sha256(raw).hexdigest()
        return _finish("razorpay", eid, str(ev.get("event", ""))[:80], normalize_razorpay(ev, eid))
    return bp
