"""Payment provider API calls (official SDKs, imported lazily). These run only on the server, with secret keys from the environment.
They are NOT exercised against the live providers in the automated tests (fake gateways are used): run a test-mode payment before launch."""
import logging
log = logging.getLogger("shiv.billing")

class GatewayError(Exception):
    def __init__(self, code="gateway_error", message="The payment provider could not complete this request."): super().__init__(code); self.code, self.message = code, message
class Unsupported(GatewayError):
    def __init__(self, message): super().__init__("unsupported", message)

class Gateway:
    name = "base"
    def create_price(self, plan_id, plan_name, interval, currency, amount_minor): raise NotImplementedError
    def create_checkout(self, user_id, email, price_id, customer_id, success_url, cancel_url): raise NotImplementedError
    def change(self, subscription_id, new_price_id, upgrade): raise NotImplementedError
    def cancel(self, subscription_id, at_period_end=True): raise NotImplementedError
    def resume(self, subscription_id): raise Unsupported("This provider cannot undo a scheduled cancellation.")
    def portal(self, customer_id, return_url): raise Unsupported("This provider has no customer portal.")

def _wrap(fn):
    try: return fn()
    except GatewayError: raise
    except Exception as e:
        log.error("payment provider call failed: %s", type(e).__name__); raise GatewayError() from None

class StripeGateway(Gateway):
    name = "stripe"
    def __init__(self, s): self.key = s.stripe_secret_key
    def create_price(self, plan_id, plan_name, interval, currency, amount_minor):
        import stripe
        return _wrap(lambda: stripe.Price.create(api_key=self.key, currency=currency.lower(), unit_amount=amount_minor, recurring={"interval": interval},
                                                product_data={"name": f"SHIV AI {plan_name}", "metadata": {"plan_id": plan_id}}, metadata={"plan_id": plan_id}).id)
    def create_checkout(self, user_id, email, price_id, customer_id, success_url, cancel_url):
        import stripe
        who = {"customer": customer_id} if customer_id else {"customer_email": email} if email else {}
        s = _wrap(lambda: stripe.checkout.Session.create(api_key=self.key, mode="subscription", line_items=[{"price": price_id, "quantity": 1}], success_url=success_url, cancel_url=cancel_url,
                  client_reference_id=user_id, metadata={"user_id": user_id}, subscription_data={"metadata": {"user_id": user_id}}, **who))
        return {"provider": "stripe", "checkout_url": s.url}
    def _item(self, subscription_id):
        import stripe
        return stripe.Subscription.retrieve(subscription_id, api_key=self.key)["items"]["data"][0]["id"]
    def change(self, subscription_id, new_price_id, upgrade):
        import stripe
        def run():
            stripe.Subscription.modify(subscription_id, api_key=self.key, items=[{"id": self._item(subscription_id), "price": new_price_id}],
                                       proration_behavior="create_prorations" if upgrade else "none")
        _wrap(run)
    def cancel(self, subscription_id, at_period_end=True):
        import stripe
        _wrap(lambda: stripe.Subscription.modify(subscription_id, api_key=self.key, cancel_at_period_end=True) if at_period_end else stripe.Subscription.cancel(subscription_id, api_key=self.key))
    def resume(self, subscription_id):
        import stripe
        _wrap(lambda: stripe.Subscription.modify(subscription_id, api_key=self.key, cancel_at_period_end=False))
    def portal(self, customer_id, return_url):
        import stripe
        return _wrap(lambda: stripe.billing_portal.Session.create(api_key=self.key, customer=customer_id, return_url=return_url).url)

class RazorpayGateway(Gateway):
    name = "razorpay"
    def __init__(self, s): self.id, self.secret = s.razorpay_key_id, s.razorpay_key_secret
    def _client(self):
        import razorpay
        return razorpay.Client(auth=(self.id, self.secret))
    def create_price(self, plan_id, plan_name, interval, currency, amount_minor):
        return _wrap(lambda: self._client().plan.create({"period": "yearly" if interval == "year" else "monthly", "interval": 1,
            "item": {"name": f"SHIV AI {plan_name} ({interval}ly)", "amount": amount_minor, "currency": currency}, "notes": {"plan_id": plan_id}})["id"])
    def create_checkout(self, user_id, email, price_id, customer_id, success_url, cancel_url):
        sub = _wrap(lambda: self._client().subscription.create({"plan_id": price_id, "total_count": 120, "customer_notify": 1, "notes": {"user_id": user_id}}))
        return {"provider": "razorpay", "key_id": self.id, "subscription_id": sub["id"], "name": "SHIV AI", "email": email}
    def change(self, subscription_id, new_price_id, upgrade):
        _wrap(lambda: self._client().subscription.edit(subscription_id, {"plan_id": new_price_id, "schedule_change_at": "now" if upgrade else "cycle_end"}))
    def cancel(self, subscription_id, at_period_end=True):
        _wrap(lambda: self._client().subscription.cancel(subscription_id, {"cancel_at_cycle_end": 1 if at_period_end else 0}))
    def resume(self, subscription_id): raise Unsupported("Razorpay cannot undo a scheduled cancellation. Start a new subscription after the current period ends.")

def build_gateways(s):
    g = {}
    if s.stripe_secret_key and s.stripe_webhook_secret: g["stripe"] = StripeGateway(s)
    if s.razorpay_key_id and s.razorpay_key_secret and s.razorpay_webhook_secret: g["razorpay"] = RazorpayGateway(s)
    return g
