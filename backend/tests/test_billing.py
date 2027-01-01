import hashlib, hmac, io, json, time
from datetime import datetime, timedelta, timezone
import pytest
from tests.conftest import *
from tests.fakes import FakeAI
from tests.test_admin import staffenv, call, SUP, ADM, SUPER, X
from billing.signatures import SignatureError, verify_razorpay, verify_stripe
from billing.events import normalize_razorpay, normalize_stripe
from billing.gateways import GatewayError
from billing.reminders import send_renewal_reminders
from config import Settings
from tests.test_documents import up

NOW = int(time.time()); DAY = 86400
def code(r): return r.json["error"]["code"]

# ---------------------------------------------------------------- signing helpers (same algorithms the providers document)
def stripe_sig(body, secret=STRIPE_WH, ts=None):
    t = NOW if ts is None else ts; return f"t={t},v1=" + hmac.new(secret.encode(), f"{t}.".encode() + body, hashlib.sha256).hexdigest()
def post_stripe(e, ev, **kw):
    body = json.dumps(ev).encode(); return e.c.post("/v1/webhooks/stripe", data=body, headers={"Stripe-Signature": stripe_sig(body, **kw), "Content-Type": "application/json"})
def post_rzp(e, ev, eid="rz_evt_1", secret=RZP_WH):
    body = json.dumps(ev).encode(); return e.c.post("/v1/webhooks/razorpay", data=body, headers={"X-Razorpay-Signature": hmac.new(secret.encode(), body, hashlib.sha256).hexdigest(), "X-Razorpay-Event-Id": eid, "Content-Type": "application/json"})

def s_sub(eid="evt_s1", etype="customer.subscription.updated", uid=A, sub="sub_1", price="price_pro_m", status="active", start=NOW - DAY, end=NOW + 29 * DAY, cancel=False, created=NOW):
    return {"id": eid, "type": etype, "created": created, "data": {"object": {"id": sub, "customer": "cus_1", "status": status, "cancel_at_period_end": cancel, "metadata": {"user_id": uid},
            "items": {"data": [{"price": {"id": price}, "current_period_start": start, "current_period_end": end}]}}}}
def s_inv(eid="evt_i1", inv="in_1", sub="sub_1", amount=900, cur="usd", etype="invoice.paid", created=NOW):
    return {"id": eid, "type": etype, "created": created, "data": {"object": {"id": inv, "subscription": sub, "customer": "cus_1", "amount_paid": amount, "amount_due": amount, "currency": cur,
            "status_transitions": {"paid_at": created}, "hosted_invoice_url": "https://pay.stripe.test/i/1"}}}
def r_sub(event="subscription.activated", uid=A, sub="sub_r1", plan="plan_rzp_pro_m", status="active", start=NOW - DAY, end=NOW + 29 * DAY, created=NOW, pay=None):
    pl = {"subscription": {"entity": {"id": sub, "plan_id": plan, "status": status, "customer_id": "cust_1", "current_start": start, "current_end": end, "notes": {"user_id": uid}}}}
    if pay: pl["payment"] = {"entity": pay}
    return {"event": event, "created_at": created, "payload": pl}
R_PAY = {"id": "pay_1", "amount": 49900, "currency": "INR", "status": "captured", "invoice_id": "inv_1", "created_at": NOW}

PRICES = [("pro", "month", "INR", 49900, "razorpay", "plan_rzp_pro_m"), ("pro", "year", "INR", 499000, "razorpay", "plan_rzp_pro_y"), ("premium", "month", "INR", 99900, "razorpay", "plan_rzp_prem_m"),
          ("pro", "month", "USD", 900, "stripe", "price_pro_m"), ("pro", "year", "USD", 9000, "stripe", "price_pro_y"), ("premium", "month", "USD", 1900, "stripe", "price_prem_m")]
def seeded(make=Env, **kw):
    e = staffenv(make, **kw)
    for plan, iv, cur, amt, prov, pid in PRICES: e.repo.create_price({"plan_id": plan, "interval": iv, "currency": cur, "amount_minor": amt, "provider": prov, "provider_price_id": pid})
    return e
def pro_stripe(e, uid=A, **kw): assert post_stripe(e, s_sub(uid=uid, **kw)).status_code == 200
def plan_of(e, who=A): return e.c.get("/v1/billing", headers=H(who)).json["data"]["plan"]["id"]
def jpost(e, path, body, who=A): return e.c.post(path, json=body, headers=H(who))

# ================================================================ signatures
def test_stripe_signature_rules():
    body = b'{"a":1}'
    assert verify_stripe(body, stripe_sig(body), STRIPE_WH, 300) == NOW
    for hdr, why in ((None, "missing_signature"), ("", "missing_signature"), ("garbage", "malformed_signature"), ("t=abc,v1=00", "malformed_signature"), (f"t={NOW}", "malformed_signature"),
                     (stripe_sig(body, "wrong_secret_value"), "bad_signature"), (stripe_sig(b"tampered"), "bad_signature"), (stripe_sig(body, ts=NOW - 4000), "timestamp_outside_tolerance"), (stripe_sig(body, ts=NOW + 4000), "timestamp_outside_tolerance")):
        with pytest.raises(SignatureError) as x: verify_stripe(body, hdr, STRIPE_WH, 300)
        assert x.value.reason == why, hdr
    with pytest.raises(SignatureError) as x: verify_stripe(body, stripe_sig(body), "", 300)
    assert x.value.reason == "not_configured"
def test_stripe_accepts_any_matching_v1_signature_during_secret_rotation():
    body = b"{}"; good = stripe_sig(body); h = good + ",v1=" + "0" * 64; assert verify_stripe(body, h, STRIPE_WH, 300)
def test_razorpay_signature_rules():
    body = b'{"event":"x"}'; ok_sig = hmac.new(RZP_WH.encode(), body, hashlib.sha256).hexdigest(); verify_razorpay(body, ok_sig, RZP_WH)
    for sig, why in ((None, "missing_signature"), ("", "missing_signature"), ("00" * 32, "bad_signature")):
        with pytest.raises(SignatureError) as x: verify_razorpay(body, sig, RZP_WH)
        assert x.value.reason == why
    with pytest.raises(SignatureError): verify_razorpay(b"other", ok_sig, RZP_WH)
    with pytest.raises(SignatureError) as x: verify_razorpay(body, ok_sig, ""); assert x.value.reason == "not_configured"

# ================================================================ webhook endpoint security
def test_forged_webhooks_change_nothing():
    e = seeded(); body = json.dumps(s_sub()).encode()
    for hdr in ({}, {"Stripe-Signature": "t=1,v1=bad"}, {"Stripe-Signature": stripe_sig(body, "attacker_secret_123")}, {"Stripe-Signature": stripe_sig(body, ts=NOW - 99999)}):
        r = e.c.post("/v1/webhooks/stripe", data=body, headers={**hdr, "Content-Type": "application/json"}); assert r.status_code == 400 and code(r) == "invalid_signature"
    assert e.c.post("/v1/webhooks/razorpay", data=b"{}", headers={"X-Razorpay-Signature": "00"}).status_code == 400
    assert e.repo.subs == {} and e.repo.hooks == {} and plan_of(e) == "free"
def test_signature_is_checked_over_the_exact_bytes():
    e = seeded(); body = json.dumps(s_sub()).encode(); sig = stripe_sig(body); altered = body.replace(b'"active"', b'"active" ')
    assert e.c.post("/v1/webhooks/stripe", data=altered, headers={"Stripe-Signature": sig}).status_code == 400 and e.repo.subs == {}
def test_webhook_without_configured_secret_is_refused_not_accepted():
    e = seeded(settings=Settings.for_testing(stripe_webhook_secret="")); body = json.dumps(s_sub()).encode()
    r = e.c.post("/v1/webhooks/stripe", data=body, headers={"Stripe-Signature": stripe_sig(body, "")}); assert r.status_code in (400, 503) and e.repo.subs == {}
def test_webhook_validation_and_method():
    e = seeded(); assert e.c.get("/v1/webhooks/stripe").status_code == 405
    body = b"not json"; assert e.c.post("/v1/webhooks/stripe", data=body, headers={"Stripe-Signature": stripe_sig(body)}).status_code == 400
    body = json.dumps([1]).encode(); assert e.c.post("/v1/webhooks/stripe", data=body, headers={"Stripe-Signature": stripe_sig(body)}).status_code == 400
    body = json.dumps({"type": "x"}).encode(); assert e.c.post("/v1/webhooks/stripe", data=body, headers={"Stripe-Signature": stripe_sig(body)}).status_code == 400   # no event id
    big = b"{" + b" " * 1_100_000 + b"}"; assert e.c.post("/v1/webhooks/stripe", data=big, headers={"Stripe-Signature": stripe_sig(big)}).status_code == 413
def test_webhooks_need_no_login_but_other_billing_routes_do():
    e = seeded(); assert post_stripe(e, s_sub()).status_code == 200 and e.c.get("/v1/billing").status_code == 401 and e.c.post("/v1/billing/checkout", json={}).status_code == 401

# ================================================================ activation happens ONLY through verified webhooks
def test_checkout_alone_never_activates_a_plan():
    e = seeded(); r = jpost(e, "/v1/billing/checkout", {"plan": "pro", "interval": "month", "currency": "USD"})
    assert r.status_code == 200 and r.json["data"]["checkout_url"].startswith("https://") and plan_of(e) == "free" and e.repo.subs == {}
    assert e.c.get("/v1/billing", headers=H(A)).json["data"]["active"] is False
def test_no_endpoint_lets_a_client_set_its_own_plan():
    e = seeded()
    for path, body in (("/v1/billing/checkout", {"plan": "pro", "interval": "month", "currency": "USD", "status": "active", "success": True}), ("/v1/billing/change", {"plan": "premium", "paid": True})):
        assert jpost(e, path, body).status_code == 422
    assert e.c.patch("/v1/profile", json={"plan": "premium"}, headers=H(A)).status_code == 422 and e.c.patch("/v1/profile", json={"subscription": "active"}, headers=H(A)).status_code == 422
    assert [r.rule for r in e.app.url_map.iter_rules() if "subscription" in r.rule and r.rule.startswith("/v1/") and "admin" not in r.rule] == []
def test_valid_signed_event_activates_and_unlocks_limits():
    e = seeded(settings=Settings.for_testing(free_daily_requests=1)); e.repo.plans["pro"]["limits"]["daily_requests"] = 3
    assert e.c.post("/v1/teacher", json={"message": "a"}, headers=H(A)).status_code == 200 and code(e.c.post("/v1/teacher", json={"message": "b"}, headers=H(A))) == "daily_limit_reached"
    pro_stripe(e); assert plan_of(e) == "pro"
    assert [e.c.post("/v1/teacher", json={"message": "c"}, headers=H(A)).status_code for _ in range(2)] == [200, 200] and code(e.c.post("/v1/teacher", json={"message": "d"}, headers=H(A))) == "daily_limit_reached"
    s = e.repo.subs[A]; assert (s["plan_id"], s["interval"], s["currency"], s["amount_minor"], s["provider"]) == ("pro", "month", "USD", 900, "stripe") and s["provider_customer_id"] == "cus_1"
def test_plan_and_price_come_from_our_price_table_not_from_the_event():
    e = seeded(); ev = s_sub(price="price_unknown"); r = post_stripe(e, ev); assert r.status_code == 200 and r.json["data"]["result"] == "ignored" and plan_of(e) == "free"
    assert e.repo.hooks[("stripe", "evt_s1")]["status"] == "ignored"
def test_events_for_unknown_users_are_ignored():
    e = seeded(); assert post_stripe(e, s_sub(uid=X)).json["data"]["result"] == "ignored" and X not in e.repo.subs
    ev = s_sub(eid="evt_s2"); ev["data"]["object"]["metadata"] = {}; assert post_stripe(e, ev).json["data"]["result"] == "ignored" and e.repo.subs == {}
def test_unrelated_event_types_are_acknowledged_and_ignored():
    e = seeded(); r = post_stripe(e, {"id": "evt_x", "type": "customer.created", "created": NOW, "data": {"object": {}}}); assert r.status_code == 200 and r.json["data"]["result"] == "ignored"

# ================================================================ replay, ordering, retries
def test_duplicate_event_is_processed_once():
    e = seeded(); pro_stripe(e); post_stripe(e, s_inv())
    r1 = post_stripe(e, s_inv()); assert r1.json["data"]["result"] == "duplicate" and len(e.repo.pays) == 1 and e.repo.hooks[("stripe", "evt_i1")]["attempts"] == 1 and e.repo.invoice_n == 1
    assert post_stripe(e, s_sub()).json["data"]["result"] == "duplicate"
def test_replayed_old_event_with_a_fresh_signature_still_cannot_repeat_effects():
    e = seeded(); pro_stripe(e); post_stripe(e, s_inv()); n = len(e.repo.pays)
    for _ in range(3): post_stripe(e, s_inv())
    assert len(e.repo.pays) == n and e.repo.invoice_n == 1
def test_out_of_order_stale_event_is_ignored():
    e = seeded(); pro_stripe(e, created=NOW)
    r = post_stripe(e, s_sub(eid="evt_old", status="canceled", created=NOW - 500)); assert r.json["data"]["result"] == "ignored" and plan_of(e) == "pro" and e.repo.hooks[("stripe", "evt_old")]["status"] == "ignored"
    assert post_stripe(e, s_sub(eid="evt_new", status="canceled", created=NOW + 5)).status_code == 200 and plan_of(e) == "free"
def test_payment_before_subscription_is_retried_later():
    e = seeded(); r = post_stripe(e, s_inv()); assert r.status_code == 503 and code(r) == "retry_later" and r.headers["Retry-After"] and e.repo.hooks[("stripe", "evt_i1")]["status"] == "failed" and e.repo.pays == []
    pro_stripe(e); r2 = post_stripe(e, s_inv()); assert r2.status_code == 200 and r2.json["data"]["result"] == "processed" and e.repo.hooks[("stripe", "evt_i1")]["attempts"] == 2 and len(e.repo.pays) == 1
def test_database_failure_makes_the_provider_retry_and_nothing_is_half_done():
    e = seeded(); e.repo.fail.add("upsert_subscription"); r = post_stripe(e, s_sub()); assert r.status_code == 503 and plan_of(e) == "free" and e.repo.hooks[("stripe", "evt_s1")]["status"] == "failed"
    e.repo.fail.clear(); assert post_stripe(e, s_sub()).status_code == 200 and plan_of(e) == "pro"
def test_webhook_log_never_stores_payloads_or_secrets():
    e = seeded(); pro_stripe(e); row = e.repo.hooks[("stripe", "evt_s1")]; assert set(row) == {"provider", "event_id", "event_type", "status", "error", "attempts", "received_at"} and "cus_1" not in json.dumps(row)

# ================================================================ payments, invoices, refunds
def test_payment_records_invoice_numbers_and_amounts_from_the_signed_event():
    e = seeded(); pro_stripe(e); post_stripe(e, s_inv()); post_stripe(e, s_inv(eid="evt_i2", inv="in_2", amount=900))
    p = e.repo.pays; assert [x["invoice_number"] for x in p] == ["SHIV-2026-000001", "SHIV-2026-000002"] and p[0]["amount_minor"] == 900 and p[0]["currency"] == "USD" and p[0]["user_id"] == A and "Pro" in p[0]["description"]
def test_failed_then_paid_payment_gets_one_invoice():
    e = seeded(); pro_stripe(e); post_stripe(e, s_inv(eid="evt_f", inv="in_9", etype="invoice.payment_failed"))
    assert e.repo.pays[0]["status"] == "failed" and e.repo.pays[0]["invoice_number"] is None
    post_stripe(e, s_inv(eid="evt_ok", inv="in_9")); assert len(e.repo.pays) == 1 and e.repo.pays[0]["status"] == "paid" and e.repo.pays[0]["invoice_number"]
    assert post_stripe(e, s_inv(eid="evt_late", inv="in_9", etype="invoice.payment_failed")).json["data"]["result"] == "ignored" and e.repo.pays[0]["status"] == "paid"
def test_refund_marks_payment_refunded_and_unknown_refund_is_ignored():
    e = seeded(); pro_stripe(e); post_stripe(e, s_inv())
    assert post_stripe(e, {"id": "evt_r", "type": "charge.refunded", "created": NOW, "data": {"object": {"invoice": "in_1"}}}).json["data"]["result"] == "processed" and e.repo.pays[0]["status"] == "refunded"
    assert post_stripe(e, {"id": "evt_r2", "type": "charge.refunded", "created": NOW, "data": {"object": {"invoice": "in_nope"}}}).json["data"]["result"] == "ignored"
def _pdf_text(b):
    from pypdf import PdfReader
    return " ".join(p.extract_text() for p in PdfReader(io.BytesIO(b)).pages)
def test_users_see_only_their_own_payments_and_invoices():
    e = seeded(); pro_stripe(e); post_stripe(e, s_inv()); pid = e.repo.pays[0]["id"]
    assert [x["id"] for x in e.c.get("/v1/billing/payments", headers=H(A)).json["data"]["payments"]] == [pid] and e.c.get("/v1/billing/payments", headers=H(B)).json["data"]["payments"] == []
    r = e.c.get(f"/v1/billing/invoices/{pid}", headers=H(A)); assert r.status_code == 200 and r.mimetype == "application/pdf" and r.data.startswith(b"%PDF") and _pdf_text(r.data).count("SHIV-2026-000001") >= 1 and "USD 9.00" in _pdf_text(r.data) and "attachment" in r.headers["Content-Disposition"]
    assert e.c.get(f"/v1/billing/invoices/{pid}", headers=H(B)).status_code == 404 and e.c.get("/v1/billing/invoices/not-a-uuid", headers=H(A)).status_code == 404
    post_stripe(e, s_inv(eid="evt_f", inv="in_f", etype="invoice.payment_failed")); fid = [p for p in e.repo.pays if p["status"] == "failed"][0]["id"]; assert e.c.get(f"/v1/billing/invoices/{fid}", headers=H(A)).status_code == 404
    assert "provider_payment_id" not in json.dumps(e.c.get("/v1/billing/payments", headers=H(A)).json)

# ================================================================ razorpay
def test_razorpay_flow_activation_charge_and_end():
    e = seeded(); assert post_rzp(e, r_sub(), "rz1").status_code == 200 and plan_of(e) == "pro" and e.repo.subs[A]["currency"] == "INR" and e.repo.subs[A]["provider"] == "razorpay"
    assert post_rzp(e, r_sub("subscription.charged", pay=R_PAY), "rz2").json["data"]["result"] == "processed" and e.repo.pays[0]["amount_minor"] == 49900 and e.repo.pays[0]["currency"] == "INR" and e.repo.pays[0]["invoice_number"]
    assert post_rzp(e, r_sub("subscription.charged", pay=R_PAY), "rz2").json["data"]["result"] == "duplicate" and len(e.repo.pays) == 1
    post_rzp(e, r_sub("subscription.cancelled", status="cancelled", created=NOW + 9), "rz3"); assert plan_of(e) == "free"
def test_razorpay_halted_and_pending_states():
    e = seeded(); post_rzp(e, r_sub(), "rz1"); post_rzp(e, r_sub("subscription.pending", status="pending", created=NOW + 1), "rz2"); assert plan_of(e) == "pro"   # payment retry in progress: access kept
    post_rzp(e, r_sub("subscription.halted", status="halted", created=NOW + 2), "rz3"); assert plan_of(e) == "free"
def test_razorpay_event_id_header_is_the_replay_key():
    e = seeded(); post_rzp(e, r_sub(), "same"); assert post_rzp(e, r_sub(uid=B), "same").json["data"]["result"] == "duplicate" and B not in e.repo.subs
def test_razorpay_cancel_flag_survives_provider_updates():
    e = seeded(); post_rzp(e, r_sub(), "rz1"); jpost(e, "/v1/billing/cancel", {}); assert e.repo.subs[A]["cancel_at_period_end"] is True
    post_rzp(e, r_sub("subscription.updated", created=NOW + 3), "rz2"); assert e.repo.subs[A]["cancel_at_period_end"] is True
def test_razorpay_wrong_secret_rejected():
    e = seeded(); assert post_rzp(e, r_sub(), "rz1", secret="not_the_secret_value").status_code == 400 and e.repo.subs == {}

# ================================================================ entitlements are fail-safe
def test_lost_cancellation_webhook_cannot_give_lifetime_access():
    e = seeded(); pro_stripe(e); s = e.repo.subs[A]
    s["current_period_end"] = (datetime.now(timezone.utc) - timedelta(hours=30)).isoformat(); assert plan_of(e) == "pro"     # inside the 2-day grace
    s["current_period_end"] = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat(); assert plan_of(e) == "free"      # webhook never came: access ends anyway
def test_non_paying_states_get_the_free_plan():
    for st in ("canceled", "expired", "incomplete", "paused"):
        e = seeded(); pro_stripe(e); e.repo.subs[A]["status"] = st; assert plan_of(e) == "free", st
    e = seeded(); pro_stripe(e, status="past_due"); assert plan_of(e) == "pro"
def test_scheduled_cancellation_keeps_access_until_the_period_ends():
    e = seeded(); pro_stripe(e, cancel=True); b = e.c.get("/v1/billing", headers=H(A)).json["data"]; assert b["plan"]["id"] == "pro" and b["subscription"]["cancel_at_period_end"] is True
    post_stripe(e, s_sub(eid="evt_end", etype="customer.subscription.deleted", status="canceled", created=NOW + 60)); assert plan_of(e) == "free"
def test_document_limits_follow_the_plan():
    e = seeded()
    for i in range(5): assert up(e, f"d{i}.txt", b"hello there friend of mine " * 3).status_code == 201
    r = up(e, "d6.txt", b"hello there friend of mine"); assert r.status_code == 409 and code(r) == "document_limit" and "upgrade" in r.json["error"]["message"].lower()
    pro_stripe(e); assert up(e, "d6.txt", b"hello there friend of mine").status_code == 201
def test_upload_size_limit_follows_the_plan():
    e = seeded(); e.repo.plans["free"]["limits"]["max_file_mb"] = 1; e.repo.plans["pro"]["limits"]["max_file_mb"] = 2; e.app.extensions["shiv"].billing.invalidate_plans(); big = (b"Chlorophyll absorbs light. " * 46000)[:1_250_000]
    assert up(e, "big.txt", big).status_code == 413
    pro_stripe(e); assert up(e, "big.txt", big).status_code == 201
def test_voice_limit_follows_the_plan():
    class TTS:
        def synthesize(self, *a): return b"ID3x", "audio/mpeg"
    e = seeded(); e.app.extensions["shiv"].voice_tts = TTS(); e.repo.plans["free"]["limits"]["voice_daily"] = 1; e.app.extensions["shiv"].billing.invalidate_plans()
    sp = lambda: e.c.post("/v1/voice/speak", json={"text": "hi"}, headers=H(A))
    assert sp().status_code == 200 and code(sp()) == "voice_limit_reached"; pro_stripe(e); assert sp().status_code == 200
def test_advanced_models_only_for_plans_that_include_them():
    ai = FakeAI(); e = seeded(ai=ai); e.repo.settings["ai.openai_model_advanced"] = "gpt-advanced"
    e.c.post("/v1/teacher", json={"message": "a"}, headers=H(A)); assert ai.calls[-1]["models"]["openai"] == e.settings.openai_model
    pro_stripe(e); e.c.post("/v1/teacher", json={"message": "b"}, headers=H(A)); assert ai.calls[-1]["models"]["openai"] == "gpt-advanced"
def test_advanced_model_follows_standard_when_not_overridden():
    ai = FakeAI(); e = seeded(ai=ai); e.repo.settings["ai.openai_model"] = "gpt-changed"; pro_stripe(e); e.c.post("/v1/teacher", json={"message": "b"}, headers=H(A)); assert ai.calls[-1]["models"]["openai"] == "gpt-changed"
def test_entitlements_are_computed_once_per_request():
    e = seeded(); pro_stripe(e); calls = []; orig = e.repo.get_subscription; e.repo.get_subscription = lambda uid: (calls.append(uid), orig(uid))[1]
    e.c.post("/v1/teacher", json={"message": "a"}, headers=H(A)); assert calls.count(A) == 1
def test_database_error_while_reading_the_plan_fails_closed():
    e = seeded(); e.repo.fail.add("get_subscription"); r = e.c.post("/v1/teacher", json={"message": "a"}, headers=H(A)); assert r.status_code == 503 and not e.ai.calls

# ================================================================ plans endpoint
def test_public_plans_show_only_purchasable_prices_and_no_provider_ids():
    e = seeded(); d = e.c.get("/v1/plans").json["data"]; text = json.dumps(d)
    assert [p["id"] for p in d["plans"]] == ["free", "pro", "premium"] and d["payments_enabled"] is True and d["currencies"] == ["INR", "USD"]
    pro = d["plans"][1]; assert {(p["interval"], p["currency"], p["amount_minor"]) for p in pro["prices"]} >= {("month", "INR", 49900), ("year", "USD", 9000)} and "price_pro_m" not in text and "plan_rzp" not in text and "provider" not in text
    assert d["plans"][0]["available"] and d["plans"][0]["limits"]["daily_requests"] == e.settings.free_daily_requests
def test_plans_without_prices_are_not_purchasable_and_inactive_plans_are_hidden():
    e = staffenv(); d = e.c.get("/v1/plans").json["data"]; assert [p["available"] for p in d["plans"]] == [True, False, False]
    e.repo.plans["premium"]["active"] = False; e.app.extensions["shiv"].billing.invalidate_plans(); assert [p["id"] for p in e.c.get("/v1/plans").json["data"]["plans"]] == ["free", "pro"]
def test_plans_report_payments_disabled_without_providers():
    e = seeded(gateways=False); d = e.c.get("/v1/plans").json["data"]; assert d["payments_enabled"] is False and all(not p["prices"] for p in d["plans"])
    assert code(jpost(e, "/v1/billing/checkout", {"plan": "pro", "interval": "month", "currency": "USD"})) == "payments_unavailable"

# ================================================================ checkout
@pytest.mark.parametrize("body", [{"plan": "free", "interval": "month", "currency": "USD"}, {"plan": "gold", "interval": "month", "currency": "USD"}, {"plan": "pro", "interval": "week", "currency": "USD"},
    {"plan": "pro", "interval": "month", "currency": "JPY"}, {"plan": "pro", "interval": "month", "currency": "US"}, {"plan": "pro", "interval": "month"}, {"plan": "pro", "interval": "month", "currency": "USD", "success_url": "https://evil.example"}, {}])
def test_checkout_validation(body):
    e = seeded(); assert jpost(e, "/v1/billing/checkout", body).status_code == 422 and not e.gw["stripe"].calls and not e.gw["razorpay"].calls
def test_provider_routing_by_currency():
    e = seeded(); r = jpost(e, "/v1/billing/checkout", {"plan": "pro", "interval": "month", "currency": "inr"}).json["data"]
    assert r["provider"] == "razorpay" and r["subscription_id"] == "sub_new" and e.gw["razorpay"].calls[0][:3] == ("create_checkout", A, "plan_rzp_pro_m") and not e.gw["stripe"].calls
    r = jpost(e, "/v1/billing/checkout", {"plan": "pro", "interval": "month", "currency": "USD"}).json["data"]; assert r["provider"] == "stripe" and e.gw["stripe"].calls[0][2] == "price_pro_m"
def test_checkout_urls_are_built_by_the_server():
    e = seeded(); jpost(e, "/v1/billing/checkout", {"plan": "pro", "interval": "month", "currency": "USD"}); c = e.gw["stripe"].calls[0]; assert c[4] == e.settings.app_url + "/app/billing?checkout=success" and c[5].endswith("checkout=cancel")
def test_checkout_falls_back_to_the_other_provider_and_reports_missing_prices():
    e = seeded(); assert code(jpost(e, "/v1/billing/checkout", {"plan": "premium", "interval": "year", "currency": "USD"})) == "price_unavailable"
    e.app.extensions["shiv"].billing.gateways = {"stripe": e.gw["stripe"]}; r = jpost(e, "/v1/billing/checkout", {"plan": "pro", "interval": "month", "currency": "INR"}); assert code(r) == "price_unavailable"   # INR price exists only at Razorpay, which is not configured
def test_cannot_buy_twice_but_staff_grant_can_be_replaced_by_a_purchase():
    e = seeded(); pro_stripe(e); assert code(jpost(e, "/v1/billing/checkout", {"plan": "premium", "interval": "month", "currency": "USD"})) == "already_subscribed"
    e2 = seeded(); call(e2, "post", f"/v1/admin/subscriptions/{A}/grant", SUPER, {"plan": "pro", "days": 10}); assert jpost(e2, "/v1/billing/checkout", {"plan": "premium", "interval": "month", "currency": "USD"}).status_code == 200
def test_checkout_provider_failure_is_a_clean_502():
    e = seeded(); e.gw["stripe"].fail = GatewayError(); r = jpost(e, "/v1/billing/checkout", {"plan": "pro", "interval": "month", "currency": "USD"}); assert r.status_code == 502 and code(r) == "payment_provider_error" and "Traceback" not in r.get_data(as_text=True)
def test_checkout_reuses_the_stripe_customer():
    e = seeded(); pro_stripe(e); e.repo.subs[A]["status"] = "canceled"; jpost(e, "/v1/billing/checkout", {"plan": "premium", "interval": "month", "currency": "USD"}); assert e.gw["stripe"].calls[0][3] == "cus_1"

# ================================================================ change / cancel / resume / portal
def test_upgrade_is_requested_from_the_provider_but_applied_only_by_webhook():
    e = seeded(); post_rzp(e, r_sub(), "rz1"); r = jpost(e, "/v1/billing/change", {"plan": "premium", "interval": "month"})
    assert r.json["data"]["effective"] == "now" and e.gw["razorpay"].calls[-1] == ("change", "sub_r1", "plan_rzp_prem_m", True) and plan_of(e) == "pro"
    post_rzp(e, r_sub("subscription.updated", plan="plan_rzp_prem_m", created=NOW + 5), "rz2"); assert plan_of(e) == "premium"
def test_downgrade_waits_for_the_period_end():
    e = seeded(); post_rzp(e, r_sub(plan="plan_rzp_prem_m"), "rz1"); end = NOW + 29 * DAY
    r = jpost(e, "/v1/billing/change", {"plan": "pro", "interval": "month"}); assert r.json["data"]["effective"] == "period_end" and e.gw["razorpay"].calls[-1][3] is False and e.repo.subs[A]["pending_plan_id"] == "pro" and plan_of(e) == "premium"
    assert code(jpost(e, "/v1/billing/change", {"plan": "pro", "interval": "month"})) == "change_pending"
    assert post_rzp(e, r_sub("subscription.updated", plan="plan_rzp_pro_m", end=end, created=NOW + 5), "rz2").json["data"]["result"] == "processed" and plan_of(e) == "premium" and e.repo.subs[A]["pending_plan_id"] == "pro"
    post_rzp(e, r_sub("subscription.charged", plan="plan_rzp_pro_m", start=end, end=end + 30 * DAY, created=NOW + 6, pay=R_PAY), "rz3"); post_rzp(e, r_sub("subscription.updated", plan="plan_rzp_pro_m", start=end, end=end + 30 * DAY, created=NOW + 7), "rz4")
    assert plan_of(e) == "pro" and e.repo.subs[A]["pending_plan_id"] is None
def test_interval_changes_follow_the_same_rules():
    e = seeded(); pro_stripe(e); jpost(e, "/v1/billing/change", {"plan": "pro", "interval": "year"}); assert e.gw["stripe"].calls[-1] == ("change", "sub_1", "price_pro_y", True)
    e2 = seeded(); pro_stripe(e2, price="price_pro_y"); jpost(e2, "/v1/billing/change", {"plan": "pro", "interval": "month"}); assert e2.gw["stripe"].calls[-1][3] is False and e2.repo.subs[A]["pending_interval"] == "month"
def test_change_rejections():
    e = seeded(); assert code(jpost(e, "/v1/billing/change", {"plan": "pro", "interval": "month"})) == "no_subscription"
    pro_stripe(e); assert code(jpost(e, "/v1/billing/change", {"plan": "pro", "interval": "month"})) == "same_plan" and code(jpost(e, "/v1/billing/change", {"plan": "premium", "interval": "year"})) == "price_unavailable"
    assert jpost(e, "/v1/billing/change", {"plan": "gold"}).status_code == 422
    jpost(e, "/v1/billing/cancel", {}); assert code(jpost(e, "/v1/billing/change", {"plan": "premium", "interval": "month"})) == "cancellation_scheduled"
    e2 = seeded(); call(e2, "post", f"/v1/admin/subscriptions/{A}/grant", SUPER, {"plan": "pro", "days": 5}); assert code(jpost(e2, "/v1/billing/change", {"plan": "premium", "interval": "month"})) == "managed_by_staff" and code(jpost(e2, "/v1/billing/cancel", {})) == "managed_by_staff"
def test_change_to_free_schedules_cancellation():
    e = seeded(); pro_stripe(e); r = jpost(e, "/v1/billing/change", {"plan": "free"}); assert r.json["data"]["cancel_at_period_end"] is True and e.gw["stripe"].calls[-1] == ("cancel", "sub_1", True) and plan_of(e) == "pro"
def test_cancel_and_resume():
    e = seeded(); pro_stripe(e); assert jpost(e, "/v1/billing/cancel", {}).status_code == 200 and code(jpost(e, "/v1/billing/cancel", {})) == "already_canceling"
    assert jpost(e, "/v1/billing/resume", {}).status_code == 200 and e.repo.subs[A]["cancel_at_period_end"] is False and code(jpost(e, "/v1/billing/resume", {})) == "not_canceling"
def test_razorpay_cannot_resume_and_says_so():
    e = seeded(); post_rzp(e, r_sub(), "rz1"); jpost(e, "/v1/billing/cancel", {}); r = jpost(e, "/v1/billing/resume", {}); assert r.status_code == 409 and "cannot undo" in r.json["error"]["message"] and e.repo.subs[A]["cancel_at_period_end"] is True
def test_provider_errors_leave_local_state_unchanged():
    e = seeded(); pro_stripe(e); e.gw["stripe"].fail = GatewayError(); assert jpost(e, "/v1/billing/cancel", {}).status_code == 502 and e.repo.subs[A]["cancel_at_period_end"] is False and jpost(e, "/v1/billing/change", {"plan": "premium", "interval": "month"}).status_code == 502 and not e.repo.subs[A].get("pending_plan_id")
def test_portal_is_stripe_only():
    e = seeded(); assert code(jpost(e, "/v1/billing/portal", {})) == "no_portal"
    pro_stripe(e); assert jpost(e, "/v1/billing/portal", {}).json["data"]["url"].startswith("https://portal"); assert e.c.get("/v1/billing", headers=H(A)).json["data"]["can_manage_payment_method"] is True
    e2 = seeded(); post_rzp(e2, r_sub(), "rz1"); assert code(jpost(e2, "/v1/billing/portal", {})) == "no_portal"
def test_one_users_billing_actions_never_touch_another_users_subscription():
    e = seeded(); pro_stripe(e); assert code(jpost(e, "/v1/billing/cancel", {}, who=B)) == "no_subscription" and e.repo.subs[A]["cancel_at_period_end"] is False and not any(c[0] == "cancel" for c in e.gw["stripe"].calls)
def test_billing_summary_and_renewal_notice():
    e = seeded(); pro_stripe(e, end=NOW + 2 * DAY); d = e.c.get("/v1/billing", headers=H(A)).json["data"]
    assert d["renewal_notice"]["days_left"] in (1, 2) and d["subscription"]["plan_id"] == "pro" and "provider_customer_id" not in json.dumps(d) and d["usage_today"] == {"requests": 0, "voice": 0} and d["limits"]["daily_requests"] == 300
    pro_stripe(e, eid="evt_s9", end=NOW + 20 * DAY, created=NOW + 5); assert e.c.get("/v1/billing", headers=H(A)).json["data"]["renewal_notice"] is None
def test_billing_changes_are_rate_limited(make_env):
    e = seeded(make_env); e.app.extensions["limiter"].enabled = True
    codes = [jpost(e, "/v1/billing/checkout", {"plan": "pro", "interval": "month", "currency": "USD"}).status_code for _ in range(22)]; assert codes.count(429) >= 1 and codes[0] == 200

# ================================================================ admin: pricing, plans, grants, reports
def pricing(e, who=SUPER, **over):
    body = {"plan": "pro", "interval": "month", "currency": "INR", "amount_minor": 59900, "provider": "razorpay", **over}; return call(e, "post", "/v1/admin/billing/prices", who, body)
def test_super_admin_sets_a_price_at_the_provider_and_it_replaces_the_old_one():
    e = seeded(); r = pricing(e); assert r.status_code == 201 and e.gw["razorpay"].calls[-1] == ("create_price", "pro", "month", "INR", 59900) and r.json["data"]["provider_price_id"] == "razorpay_price_1"
    active = [p for p in e.repo.prices if (p["plan_id"], p["interval"], p["currency"], p["provider"]) == ("pro", "month", "INR", "razorpay") and p["active"]]; assert len(active) == 1 and active[0]["amount_minor"] == 59900
    assert e.c.get("/v1/plans").json["data"]["plans"][1]["prices"][0]["amount_minor"] in (59900, 499000, 9000, 900)
    assert e.repo.audit[-1]["action"] == "price_created" and e.repo.audit[-1]["details"]["amount_minor"] == 59900
    jpost(e, "/v1/billing/checkout", {"plan": "pro", "interval": "month", "currency": "INR"}); assert e.gw["razorpay"].calls[-1][2] == "razorpay_price_1"
def test_existing_subscribers_keep_their_old_price_after_a_price_change():
    e = seeded(); post_rzp(e, r_sub(), "rz1"); pricing(e); assert e.repo.subs[A]["amount_minor"] == 49900 and plan_of(e) == "pro"; post_rzp(e, r_sub("subscription.updated", created=NOW + 4), "rz2"); assert e.repo.subs[A]["amount_minor"] == 49900
@pytest.mark.parametrize("over,status", [({"amount_minor": 0}, 422), ({"amount_minor": -5}, 422), ({"amount_minor": 10**9}, 422), ({"amount_minor": 9.5}, 422), ({"interval": "week"}, 422), ({"plan": "free"}, 422), ({"plan": "gold"}, 422), ({"currency": "JPY"}, 422), ({"provider": "paypal"}, 422), ({"extra": 1}, 422)])
def test_price_validation(over, status):
    e = seeded(); assert pricing(e, **over).status_code == status and not e.gw["razorpay"].calls
def test_price_needs_a_configured_provider_and_handles_provider_errors():
    e = seeded(gateways=False); assert code(pricing(e)) == "provider_not_configured"
    e2 = seeded(); e2.gw["razorpay"].fail = GatewayError(); assert pricing(e2).status_code == 502 and len(e2.repo.prices) == len(PRICES)
def test_deactivating_a_price_stops_new_checkouts():
    e = seeded(); pid = [p for p in e.repo.prices if p["provider_price_id"] == "price_pro_m"][0]["id"]
    assert call(e, "delete", f"/v1/admin/billing/prices/{pid}", SUPER).status_code == 200 and code(jpost(e, "/v1/billing/checkout", {"plan": "pro", "interval": "month", "currency": "USD"})) == "price_unavailable"
    assert call(e, "delete", f"/v1/admin/billing/prices/{X}", SUPER).status_code == 404 and call(e, "delete", f"/v1/admin/billing/prices/{pid}", ADM).status_code == 403
def test_plan_editor_validates_limits_and_takes_effect_immediately():
    e = seeded(); patch = lambda b: call(e, "patch", "/v1/admin/billing/plans/pro", SUPER, b)
    for bad in ({"limits": {"daily_requests": 0}}, {"limits": {"daily_requests": "50"}}, {"limits": {"daily_requests": True}}, {"limits": {"max_file_mb": 500}}, {"limits": {"advanced_models": 1}}, {"limits": {"bogus": 1}}, {"limits": {"voice_daily": -1}}, {"features": ["x" * 200]}, {"name": ""}, {}):
        assert patch(bad).status_code == 422, bad
    assert patch({"limits": {"daily_requests": 2}, "name": "Pro Plus", "features": ["One", "Two"]}).status_code == 200 and e.repo.plans["pro"]["limits"]["daily_requests"] == 2 and e.repo.plans["pro"]["limits"]["max_documents"] == 50 and e.repo.audit[-1]["action"] == "plan_updated"
    pro_stripe(e); assert [e.c.post("/v1/teacher", json={"message": "q"}, headers=H(A)).status_code for _ in range(3)] == [200, 200, 429]
    assert patch({"limits": {"daily_requests": None}}).status_code == 200 and "daily_requests" not in e.repo.plans["pro"]["limits"]
    assert e.c.get("/v1/plans").json["data"]["plans"][1]["name"] == "Pro Plus" and call(e, "patch", "/v1/admin/billing/plans/gold", SUPER, {"name": "x"}).status_code == 404
def test_free_plan_cannot_be_switched_off_and_inactive_plan_cannot_be_bought():
    e = seeded(); assert call(e, "patch", "/v1/admin/billing/plans/free", SUPER, {"active": False}).status_code == 403
    call(e, "patch", "/v1/admin/billing/plans/premium", SUPER, {"active": False}); assert jpost(e, "/v1/billing/checkout", {"plan": "premium", "interval": "month", "currency": "USD"}).status_code == 422
def test_staff_grant_and_revoke():
    e = seeded(); g = lambda b: call(e, "post", f"/v1/admin/subscriptions/{A}/grant", SUPER, b)
    for bad in ({"plan": "free", "days": 5}, {"plan": "gold", "days": 5}, {"plan": "pro", "days": 0}, {"plan": "pro", "days": 400}, {"plan": "pro"}): assert g(bad).status_code == 422
    assert g({"plan": "premium", "days": 30}).status_code == 200 and plan_of(e) == "premium" and e.repo.subs[A]["provider"] == "manual" and e.repo.audit[-1]["action"] == "plan_granted"
    assert call(e, "post", f"/v1/admin/subscriptions/{X}/grant", SUPER, {"plan": "pro", "days": 3}).status_code == 404
    assert call(e, "delete", f"/v1/admin/subscriptions/{A}/grant", SUPER).status_code == 200 and plan_of(e) == "free" and call(e, "delete", f"/v1/admin/subscriptions/{A}/grant", SUPER).status_code == 409
def test_grant_expires_by_itself():
    e = seeded(); call(e, "post", f"/v1/admin/subscriptions/{A}/grant", SUPER, {"plan": "pro", "days": 1}); e.repo.subs[A]["current_period_end"] = (datetime.now(timezone.utc) - timedelta(days=4)).isoformat(); assert plan_of(e) == "free"
def test_grant_is_refused_over_a_paying_subscription():
    e = seeded(); pro_stripe(e); assert call(e, "post", f"/v1/admin/subscriptions/{A}/grant", SUPER, {"plan": "premium", "days": 5}).status_code == 409 and e.repo.subs[A]["provider"] == "stripe"
def test_admin_can_cancel_a_paying_subscription_at_period_end():
    e = seeded(); pro_stripe(e); assert call(e, "post", f"/v1/admin/subscriptions/{A}/cancel", SUPER).status_code == 200 and e.gw["stripe"].calls[-1] == ("cancel", "sub_1", True) and e.repo.subs[A]["cancel_at_period_end"] is True and e.repo.audit[-1]["action"] == "subscription_canceled_by_admin"
    assert call(e, "post", f"/v1/admin/subscriptions/{B}/cancel", SUPER).status_code == 409
def test_admin_reports_show_real_numbers_per_currency():
    e = seeded(); pro_stripe(e); post_stripe(e, s_inv()); post_rzp(e, r_sub(uid=B), "rz1"); post_rzp(e, r_sub("subscription.charged", uid=B, pay=R_PAY), "rz2")
    o = call(e, "get", "/v1/admin/billing/overview", ADM).json["data"]; assert o["subscribers"]["active_total"] == 2 and o["subscribers"]["by_plan"] == {"pro": 2} and {r["currency"]: r["paid_minor"] for r in o["revenue_by_currency"]} == {"USD": 900, "INR": 49900}
    s = call(e, "get", "/v1/admin/subscriptions?status=active&plan=pro", ADM).json["data"]; assert s["total"] == 2 and call(e, "get", "/v1/admin/subscriptions?status=weird", ADM).status_code == 422
    assert len(call(e, "get", "/v1/admin/billing/payments?status=paid", ADM).json["data"]["payments"]) == 2 and call(e, "get", "/v1/admin/billing/payments?status=x", ADM).status_code == 422
    ub = call(e, "get", f"/v1/admin/users/{A}/billing", ADM).json["data"]; assert ub["subscription"]["plan_id"] == "pro" and "provider_customer_id" not in ub["subscription"] and len(ub["payments"]) == 1
    assert call(e, "get", "/v1/admin/overview", ADM).json["data"]["billing"]["subscribers"]["active_total"] == 2
def test_admin_can_find_failed_webhooks():
    e = seeded(); post_stripe(e, s_inv()); f = call(e, "get", "/v1/admin/billing/webhooks?status=failed", ADM).json["data"]["events"]; assert len(f) == 1 and f[0]["error"] == "subscription not seen yet" and call(e, "get", "/v1/admin/billing/webhooks?status=x", ADM).status_code == 422
def test_billing_admin_views_are_forbidden_to_support_and_users():
    e = seeded()
    for who in (A, SUP): assert call(e, "get", "/v1/admin/billing/overview", who).status_code == 403 and call(e, "get", "/v1/admin/subscriptions", who).status_code == 403 and call(e, "get", "/v1/admin/billing/payments", who).status_code == 403
def test_admin_plans_listing_shows_provider_configuration():
    e = seeded(); d = call(e, "get", "/v1/admin/billing/plans", ADM).json["data"]; assert d["providers_configured"] == ["razorpay", "stripe"] and len(d["prices"]) == len(PRICES) and d["currencies"] == ["INR", "USD", "EUR", "GBP"]

# ================================================================ reminders
def test_renewal_reminders_sent_once_per_period():
    e = seeded(); pro_stripe(e, end=NOW + 2 * DAY); e.repo.emails[A] = "a@x.test"; sent = []
    s = Settings.for_testing(smtp_host="smtp.test"); now = datetime.fromtimestamp(NOW, tz=timezone.utc)
    r = send_renewal_reminders(s, e.repo, now, send=lambda *a: sent.append(a)); assert r == {"sent": 1, "failed": 0} and sent[0][1] == "a@x.test" and "renews on" in sent[0][3] and "USD 9.00" in sent[0][3] and "/app/billing" in sent[0][3]
    assert send_renewal_reminders(s, e.repo, now, send=lambda *a: sent.append(a)) == {"sent": 0, "failed": 0} and len(sent) == 1
def test_reminders_skip_cancelled_manual_far_away_and_unconfigured():
    e = seeded(); pro_stripe(e, end=NOW + 20 * DAY); now = datetime.fromtimestamp(NOW, tz=timezone.utc); s = Settings.for_testing(smtp_host="smtp.test")
    assert send_renewal_reminders(s, e.repo, now, send=lambda *a: 1 / 0)["sent"] == 0
    e.repo.subs[A]["current_period_end"] = (now + timedelta(days=1)).isoformat(); e.repo.subs[A]["cancel_at_period_end"] = True; assert send_renewal_reminders(s, e.repo, now, send=lambda *a: 1 / 0)["sent"] == 0
    e.repo.subs[A].update(cancel_at_period_end=False, provider="manual"); assert send_renewal_reminders(s, e.repo, now, send=lambda *a: 1 / 0)["sent"] == 0
    assert send_renewal_reminders(Settings.for_testing(), e.repo, now)["skipped"] == "smtp_not_configured"
def test_failed_email_is_not_recorded_as_sent():
    e = seeded(); pro_stripe(e, end=NOW + 2 * DAY); e.repo.emails[A] = "a@x.test"; now = datetime.fromtimestamp(NOW, tz=timezone.utc); s = Settings.for_testing(smtp_host="smtp.test")
    def boom(*a): raise OSError("smtp down")
    assert send_renewal_reminders(s, e.repo, now, send=boom) == {"sent": 0, "failed": 1} and e.repo.reminded == []
    assert send_renewal_reminders(s, e.repo, now, send=lambda *a: None)["sent"] == 1

# ================================================================ event normalisation and config
def test_stripe_period_fields_in_old_and_new_api_shapes():
    old = s_sub(); old["data"]["object"]["current_period_end"] = NOW + 5; old["data"]["object"]["items"]["data"][0].pop("current_period_end"); new = s_sub()
    assert normalize_stripe(old)["period_end"].timestamp() == NOW + 5 and normalize_stripe(new)["period_end"].timestamp() == NOW + 29 * DAY
    inv = s_inv(); inv["data"]["object"].pop("subscription"); inv["data"]["object"]["parent"] = {"subscription_details": {"subscription": "sub_9", "metadata": {"user_id": A}}}; n = normalize_stripe(inv); assert n["provider_subscription_id"] == "sub_9" and n["user_id"] == A
def test_status_mapping_and_unknown_events():
    assert normalize_stripe(s_sub(status="unpaid"))["status"] == "past_due" and normalize_stripe(s_sub(status="incomplete_expired"))["status"] == "expired" and normalize_stripe(s_sub(status="mystery"))["status"] == "incomplete"
    assert normalize_stripe(s_sub(etype="customer.subscription.deleted", status="active"))["status"] == "canceled" and normalize_razorpay({"event": "order.paid", "payload": {}}, "x")["kind"] == "ignored"
    assert normalize_razorpay(r_sub(status="completed"), "x")["status"] == "expired" and normalize_razorpay({"event": "refund.processed", "payload": {"refund": {"entity": {"payment_id": "pay_1"}}}}, "x")["payment"]["id"] == "pay_1"
    assert normalize_razorpay({"event": "payment.failed", "payload": {"payment": {"entity": {"id": "pay_f", "amount": 5, "currency": "inr", "notes": {"subscription_id": "sub_r1"}}}}}, "x")["provider_subscription_id"] == "sub_r1"
def test_billing_config_validation():
    assert Settings.for_testing().validate() == ([], [])
    E, _ = Settings.for_testing(stripe_webhook_secret="").validate(); assert any("webhook secret is missing" in x for x in E)
    E, _ = Settings.for_testing(razorpay_webhook_secret="").validate(); assert any("RAZORPAY" in x for x in E)
    E, _ = Settings.for_testing(razorpay_key_secret="").validate(); assert any("set together" in x for x in E)
    E, _ = Settings.for_testing(stripe_secret_key="", stripe_webhook_secret="whsec_x").validate(); assert any("API keys are missing" in x for x in E)
    E, _ = Settings.for_testing(billing_currencies=("RUPEES",)).validate(); assert any("BILLING_CURRENCIES" in x for x in E)
    E, _ = Settings.for_testing(inr_provider="paypal").validate(); assert any("PROVIDER" in x for x in E)
    E, _ = Settings.for_testing(environment="production", app_url="http://shop.example").validate(); assert any("APP_URL must use https" in x for x in E)
    E, _ = Settings.for_testing(webhook_tolerance_seconds=5).validate(); assert any("WEBHOOK_TOLERANCE" in x for x in E)
    s = Settings.from_env({"ALLOWED_ORIGINS": "https://app.example.com/", "BILLING_CURRENCIES": "inr, usd"}); assert s.app_url == "https://app.example.com" and s.billing_currencies == ("INR", "USD")
def test_without_provider_keys_the_app_runs_with_payments_off():
    e = staffenv(settings=Settings.for_testing(stripe_secret_key="", stripe_webhook_secret="", razorpay_key_id="", razorpay_key_secret="", razorpay_webhook_secret=""), gateways=False)
    assert e.settings.validate() == ([], []) and e.c.get("/v1/plans").json["data"]["payments_enabled"] is False and e.c.post("/v1/teacher", json={"message": "hi"}, headers=H(A)).status_code == 200

# ================================================================ deleting an account must not leave a charging subscription behind
def test_account_deletion_cancels_the_provider_subscription_first():
    e = seeded(); pro_stripe(e); post_stripe(e, s_inv()); r = e.c.delete("/v1/account", json={"confirm": "DELETE"}, headers=H(A))
    assert r.status_code == 200 and e.gw["stripe"].calls[-1] == ("cancel", "sub_1", False) and A in e.repo.deleted_users and A not in e.repo.subs
    assert len(e.repo.pays) == 1 and e.repo.pays[0]["user_id"] is None and e.repo.pays[0]["invoice_number"]          # the payment record stays, anonymised
def test_account_is_not_deleted_if_the_subscription_cannot_be_cancelled():
    e = seeded(); pro_stripe(e); e.gw["stripe"].fail = GatewayError(); r = e.c.delete("/v1/account", json={"confirm": "DELETE"}, headers=H(A))
    assert r.status_code == 502 and code(r) == "subscription_cancel_failed" and A in e.repo.profiles and A not in e.repo.deleted_users and A in e.repo.subs
    e.app.extensions["shiv"].billing.gateways = {}; r2 = e.c.delete("/v1/account", json={"confirm": "DELETE"}, headers=H(A)); assert r2.status_code == 503 and A in e.repo.profiles
def test_account_deletion_without_a_paid_subscription_calls_no_provider():
    e = seeded(); assert e.c.delete("/v1/account", json={"confirm": "DELETE"}, headers=H(A)).status_code == 200 and not e.gw["stripe"].calls and not e.gw["razorpay"].calls
    e2 = seeded(); call(e2, "post", f"/v1/admin/subscriptions/{B}/grant", SUPER, {"plan": "pro", "days": 5}); assert e2.c.delete("/v1/account", json={"confirm": "DELETE"}, headers=H(B)).status_code == 200 and not e2.gw["stripe"].calls
def test_late_webhooks_for_a_deleted_user_are_ignored():
    e = seeded(); pro_stripe(e); e.c.delete("/v1/account", json={"confirm": "DELETE"}, headers=H(A)); r = post_stripe(e, s_sub(eid="evt_late", status="canceled", created=NOW + 50)); assert r.status_code == 200 and r.json["data"]["result"] == "ignored" and A not in e.repo.subs

# ================================================================ regression: a malformed or unexpected (but correctly signed) event must never crash the webhook
HOSTILE_STRIPE = [
    {"id": "h1", "type": "customer.subscription.updated", "created": NOW, "data": {"object": "not-an-object"}},
    {"id": "h2", "type": "customer.subscription.updated", "created": NOW, "data": {"object": {"status": {"x": 1}, "items": "oops", "metadata": [1], "id": 5}}},
    {"id": "h3", "type": "invoice.paid", "created": NOW, "data": {"object": {"id": ["a"], "amount_paid": "900", "currency": 7, "subscription": {"id": 1}}}},
    {"id": "h4", "type": "charge.refunded", "created": NOW, "data": {"object": ["x"]}},
    {"id": "h5", "type": "invoice.payment_failed", "created": NOW, "data": {"object": {"currency": 5, "amount_due": -1, "subscription": 9}}},
    {"id": "h6", "type": "customer.subscription.updated", "created": "yesterday", "data": {"object": {"id": "sub_1", "status": "active", "metadata": {"user_id": {"a": 1}}, "items": {"data": [{"price": "price_pro_m"}]}}}},
    {"id": "h7", "type": "customer.subscription.created", "created": NOW, "data": {"object": {"id": "sub_x", "status": "active", "metadata": {"user_id": "not-a-uuid"}, "items": {"data": [{"price": {"id": "price_pro_m"}}]}}}},
    {"id": 123, "type": "customer.subscription.updated", "data": {}}, {"id": "x" * 500, "type": "customer.subscription.updated", "data": {}}, {"type": "customer.subscription.updated"}, {"id": "h8", "data": None},
]
@pytest.mark.parametrize("ev", HOSTILE_STRIPE, ids=lambda e: str(e.get("id"))[:12])
def test_hostile_stripe_events_never_crash_and_never_activate(ev):
    e = seeded(); r = post_stripe(e, ev); assert r.status_code in (200, 400) and e.repo.subs == {} and e.repo.pays == []
HOSTILE_RZP = [
    {"event": "refund.processed", "payload": {"refund": {"entity": ["x"]}}}, {"event": "subscription.charged", "payload": {"payment": {"entity": "s"}, "subscription": {"entity": [1]}}},
    {"event": "payment.failed", "payload": {"payment": {"entity": {"id": "p", "amount": 5, "currency": 9}}}}, {"event": "subscription.activated", "payload": {"subscription": {"entity": {"status": {"a": 1}, "id": 1, "plan_id": "plan_rzp_pro_m"}}}},
    {"event": "subscription.activated", "payload": "nope"}, {"event": ["x"], "payload": None}, {"payload": {}},
]
@pytest.mark.parametrize("i,ev", list(enumerate(HOSTILE_RZP)))
def test_hostile_razorpay_events_never_crash_and_never_activate(i, ev):
    e = seeded(); r = post_rzp(e, ev, f"h{i}"); assert r.status_code in (200, 400) and e.repo.subs == {} and e.repo.pays == []
def test_valid_event_with_extra_unknown_fields_still_works():
    e = seeded(); ev = s_sub(); ev["data"]["object"]["brand_new_field"] = {"a": [1, 2]}; ev["api_version"] = "2099-01-01"; assert post_stripe(e, ev).status_code == 200 and plan_of(e) == "pro"
