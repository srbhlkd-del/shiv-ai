"""Robustness fuzzing: malformed or hostile input must never produce a 500, a traceback, or a non-JSON error.
Seeded, so any failure is reproducible. Default 10 rounds per route; deep run: FUZZ_ROUNDS=200 pytest tests/test_fuzz.py"""
import hashlib, hmac, io, json, os, random, re, time, zipfile
import pytest
from tests.conftest import *
from tests.test_admin import staffenv, SUPER, X
from tests.test_billing import PRICES, STRIPE_WH, RZP_WH

ROUNDS = int(os.environ.get("FUZZ_ROUNDS", "10"))
FIELDS = """message mode style language second_language voice conversation_id operation expression variable dependent target point direction lower upper order a b n x0 y0 tolerance matrix steps task code
programming_language doc_ids topic doc_id kind count difficulty answers self_marks question section page_from page_to aspect text target_language bilingual personality speed title content source full_name
teaching_mode teaching_style role suspended reason subject rating page status priority assigned_to body level active starts_at ends_at value enabled plan interval currency amount_minor provider days limits
features name description confirm email""".split()
POOL = ["", " ", "x", "x" * 6000, "../../etc/passwd", "'; drop table users;--", "\x00", "\x1b[31m", "<script>alert(1)</script>", "नमस्ते दुनिया", "😀" * 50, "\u202e", "11111111-1111-4111-8111-111111111111", "2030-01-01T00:00:00Z",
        "true", "null", "{{7*7}}", "${jndi:ldap://x}", "%s%s%s", "1e999", "NaN", "-1", "0", "sin(", "x^99999", "1/0", "__import__('os')", "oo", "free", "pro", "month", "INR", "USD", "razorpay", "stripe", "solve", "teacher", "child", "hi", "mr", "auto", "en"]
def rv(r, d=0):
    k = r.random()
    if k < .10: return None
    if k < .17: return r.choice([True, False])
    if k < .30: return r.choice([0, 1, -1, 5, 100, 10 ** 30, -10 ** 30, 2 ** 63, 3.14, -0.0, 1e308, float("nan"), float("inf")])
    if k < .62: return r.choice(POOL)
    if k < .78 and d < 3: return [rv(r, d + 1) for _ in range(r.randint(0, 4))]
    if d < 3: return {r.choice(FIELDS): rv(r, d + 1) for _ in range(r.randint(0, 3))}
    return "z"
def rbody(r):
    if r.random() < .06: return r.choice([[], [1, 2], "str", 5, None, True])
    return {f: rv(r) for f in r.sample(FIELDS, r.randint(0, 9))}
def rpath(rule, r):
    def sub(m):
        if m.group(0).startswith("<path:"): return r.choice(["maintenance_mode", "free_daily_requests", "x" * 70, "../../x", "ai.openai_model", "languages.disabled", "voice.stt_enabled", "%00"])
        return r.choice([X, X, A, "not-a-uuid", "..", "%00", "0" * 36, "pro", "ta", "en", "x" * 300])
    return re.sub(r"<[^>]+>", sub, rule)
def rquery(r):
    return "?" + "&".join(f"{r.choice(FIELDS + ['limit', 'offset', 'days', 'q', 'format', 'before_seq', 'doc_ids', 'confirm'])}={r.choice(POOL + ['-5', '999999', '3', 'abc'])}" for _ in range(r.randint(0, 4))) if r.random() < .6 else ""
def ok_response(resp, ctx):
    assert resp.status_code != 500, (ctx, resp.get_data(as_text=True)[:300])
    txt = resp.get_data(as_text=True); assert "Traceback" not in txt and 'File "' not in txt, ctx
    if resp.mimetype == "application/json" and resp.status_code >= 400: assert resp.json.get("ok") is False and "code" in resp.json["error"], (ctx, txt[:200])

_rules = [r for r in staffenv().app.url_map.iter_rules() if r.rule.startswith("/v1") and "/webhooks/" not in r.rule and "/voice/transcribe" not in r.rule]
ROUTES = sorted({(m, r.rule) for r in _rules for m in r.methods & {"GET", "POST", "PATCH", "PUT", "DELETE"} if not (r.rule == "/v1/documents" and m == "POST")})

@pytest.mark.parametrize("who_name", ["user", "super"])
@pytest.mark.parametrize("method,rule", ROUTES, ids=[f"{m} {r}" for m, r in ROUTES])
def test_random_input_never_causes_a_server_error(method, rule, who_name):
    r = random.Random(hashlib.sha256(f"{method}{rule}{who_name}".encode()).hexdigest()); who = SUPER if who_name == "super" else A
    e = staffenv(); [e.repo.create_price({"plan_id": p, "interval": iv, "currency": c, "amount_minor": a, "provider": pr, "provider_price_id": pid}) for p, iv, c, a, pr, pid in PRICES]
    for i in range(ROUNDS):
        path = rpath(rule, r) + (rquery(r) if method == "GET" else ""); body = None if method == "GET" else rbody(r); kw = {"headers": H(who)}
        if method != "GET": kw["data"] = json.dumps(body); kw["content_type"] = r.choice(["application/json"] * 6 + ["text/plain", "application/x-www-form-urlencoded"])
        ok_response(e.c.open(path, method=method, **kw), (method, path, str(body)[:200]))

def test_random_garbage_headers_and_tokens():
    r = random.Random(7); e = staffenv()
    for _ in range(80):
        h = {"Authorization": r.choice(["", "Bearer", "Bearer " + r.choice(POOL), "Basic " + r.choice(POOL), "Bearer a.b.c", "Bearer " + "A" * 5000, r.choice(POOL)]), "X-Request-ID": r.choice(POOL), "Idempotency-Key": r.choice(POOL)}
        h = {k: v for k, v in h.items() if "\n" not in v and "\r" not in v and "\x00" not in v}
        ok_response(e.c.post("/v1/teacher", data=json.dumps(rbody(r)), content_type="application/json", headers=h), h); ok_response(e.c.get("/v1/billing", headers=h), h)

def test_random_uploads_never_cause_a_server_error():
    r = random.Random(11); e = staffenv(); mk = lambda: r.choice([b"", b"%PDF-1.4\n" + bytes(r.randrange(256) for _ in range(300)), b"PK\x03\x04" + bytes(r.randrange(256) for _ in range(200)), bytes(r.randrange(256) for _ in range(500)), b"hello world " * 50, b"\x89PNG\r\n\x1a\n" + bytes(r.randrange(256) for _ in range(100)), "नमस्ते".encode() * 30])
    def zipped(member):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z: z.writestr(member, "<x/>" + "z" * r.randint(0, 200))
        return b.getvalue()
    for i in range(40 + ROUNDS * 3):
        ext = r.choice(["pdf", "docx", "xlsx", "pptx", "txt", "csv", "md", "png", "jpg", "exe", "", "PDF", "docx.pdf", "../x.txt", "a" * 300 + ".txt"])
        data = r.choice([mk(), mk(), zipped(r.choice(["word/document.xml", "xl/workbook.xml", "ppt/presentation.xml", "../evil.txt"]))])
        ok_response(e.c.post("/v1/documents", data={"file": (io.BytesIO(data), f"f.{ext}" if ext and "/" not in ext else ext)}, content_type="multipart/form-data", headers=H(A)), ("upload", ext, len(data)))
        ok_response(e.c.post("/v1/voice/transcribe", data={"audio": (io.BytesIO(mk()), "a.webm"), "language": r.choice(POOL)}, content_type="multipart/form-data", headers=H(A)), "audio")

NOW_ = int(time.time())
def test_signed_webhooks_with_random_payloads_never_cause_a_server_error():
    r = random.Random(23); e = staffenv(); [e.repo.create_price({"plan_id": p, "interval": iv, "currency": c, "amount_minor": a, "provider": pr, "provider_price_id": pid}) for p, iv, c, a, pr, pid in PRICES]
    types = ["customer.subscription.updated", "customer.subscription.created", "customer.subscription.deleted", "invoice.paid", "invoice.payment_failed", "charge.refunded", "x"]
    rtypes = ["subscription.activated", "subscription.charged", "subscription.cancelled", "subscription.halted", "payment.failed", "refund.processed", "subscription.updated", "y"]
    def wild(d=0):
        k = r.random()
        if k < .2: return None
        if k < .4: return r.choice(POOL + [0, -1, 10 ** 20, 1.5, True, "price_pro_m", "plan_rzp_pro_m", "sub_1", A])
        if k < .6 and d < 4: return [wild(d + 1) for _ in range(r.randint(0, 3))]
        return {r.choice(["id", "type", "created", "data", "object", "items", "price", "metadata", "user_id", "status", "customer", "subscription", "current_period_end", "amount_paid", "currency", "payload", "entity", "notes", "plan_id", "current_end", "invoice", "payment_id", "amount", "parent"]): wild(d + 1) for _ in range(r.randint(0, 6))} if d < 4 else "z"
    for i in range(ROUNDS * 12):
        ev = {"id": f"evt_{i}", "type": r.choice(types), "created": r.choice([NOW_, wild()]), "data": {"object": wild()}} if i % 2 == 0 else {"event": r.choice(rtypes), "created_at": r.choice([NOW_, wild()]), "payload": {"subscription": {"entity": wild()}, "payment": {"entity": wild()}, "refund": {"entity": wild()}}}
        body = json.dumps(ev).encode()
        if i % 2 == 0: resp = e.c.post("/v1/webhooks/stripe", data=body, headers={"Stripe-Signature": f"t={NOW_},v1=" + hmac.new(STRIPE_WH.encode(), f"{NOW_}.".encode() + body, hashlib.sha256).hexdigest()})
        else: resp = e.c.post("/v1/webhooks/razorpay", data=body, headers={"X-Razorpay-Signature": hmac.new(RZP_WH.encode(), body, hashlib.sha256).hexdigest(), "X-Razorpay-Event-Id": f"r{i}"})
        ok_response(resp, ev); assert resp.status_code in (200, 400, 503), (resp.status_code, ev)
