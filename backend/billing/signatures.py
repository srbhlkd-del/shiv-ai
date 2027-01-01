"""Webhook signature verification, implemented from the providers' documented algorithms (HMAC-SHA256 over the RAW request body).
Nothing is trusted, and no plan is activated, unless a signature verifies."""
import hashlib, hmac, time

class SignatureError(Exception):
    def __init__(self, reason): super().__init__(reason); self.reason = reason

def verify_stripe(payload: bytes, header: str, secret: str, tolerance: int = 300, now=None):
    """Stripe-Signature: t=<unix>,v1=<hex>[,v1=<hex>]. Signed string is '<t>.<raw body>'. Rejects stale timestamps (replay)."""
    if not secret: raise SignatureError("not_configured")
    if not header: raise SignatureError("missing_signature")
    parts = [p.split("=", 1) for p in header.split(",") if "=" in p]
    t = next((v for k, v in parts if k.strip() == "t"), None); sigs = [v.strip() for k, v in parts if k.strip() == "v1"]
    if not t or not sigs: raise SignatureError("malformed_signature")
    try: ts = int(t)
    except ValueError: raise SignatureError("malformed_signature")
    expected = hmac.new(secret.encode(), t.encode() + b"." + payload, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, s) for s in sigs): raise SignatureError("bad_signature")
    if abs((time.time() if now is None else now) - ts) > tolerance: raise SignatureError("timestamp_outside_tolerance")
    return ts

def verify_razorpay(payload: bytes, signature: str, secret: str):
    """X-Razorpay-Signature: hex HMAC-SHA256 of the raw body with the webhook secret."""
    if not secret: raise SignatureError("not_configured")
    if not signature: raise SignatureError("missing_signature")
    expected = hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature.strip()): raise SignatureError("bad_signature")
