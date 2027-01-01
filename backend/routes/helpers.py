import hashlib, json, logging, re
from functools import wraps
from flask import g, request
from ai.providers import AllProvidersFailed
from errors import ApiError, ok, DatabaseError, NotFoundError
from quizkit import parse_model_json
from services import svc
log = logging.getLogger("shiv")

def not_found(what="Resource"): return ApiError("not_found", f"{what} not found.", 404)

def ensure_available(user):
    if svc().runtime.get("maintenance_mode") and user["role"] not in ("admin", "super_admin"):
        raise ApiError("maintenance", "SHIV AI is under maintenance. Please try again soon.", 503, headers={"Retry-After": "300"})

def entitlements(user):
    """Plan and limits for this user, computed once per request from the subscriptions table (never from the client)."""
    if "_ent" not in g: g._ent = svc().billing.effective(user["id"])
    return g._ent

def check_daily_limit(user):
    ensure_available(user)
    if user["role"] in ("admin", "super_admin"): return
    ent = entitlements(user); lim = ent["limits"]["daily_requests"]
    if svc().repo.count_requests_today(user["id"]) >= lim:
        hint = " Upgrade your plan for a higher limit." if ent["plan_id"] == "free" else ""
        raise ApiError("daily_limit_reached", f"You have reached today's limit of {lim} AI requests. It resets at midnight UTC.{hint}", 429, headers={"Retry-After": "3600"}, details=[{"field": "plan", "message": ent["plan_id"]}])

def check_voice_limit(user):
    if user["role"] in ("admin", "super_admin"): return
    ent = entitlements(user); lim = ent["limits"]["voice_daily"]
    if svc().repo.count_feature_today(user["id"], ("voice_stt", "voice_tts")) >= lim:
        raise ApiError("voice_limit_reached", f"You have used today's {lim} server voice requests." + (" Upgrade your plan for more." if ent["plan_id"] == "free" else ""), 429, headers={"Retry-After": "3600"})

def ai_call(system, messages, json_mode=False):
    sv = svc()
    if hasattr(sv.ai, "apply_runtime"): sv.ai.apply_runtime(sv.runtime.get("ai.provider_priority"), sv.runtime.effective_models())
    u = g.get("auth_user"); advanced = bool(u and entitlements(u)["limits"].get("advanced_models"))
    try: return sv.ai.complete(system, messages, json_mode, sv.runtime.effective_models(advanced))
    except AllProvidersFailed:
        raise ApiError("ai_unavailable", "The AI service is temporarily unavailable. Please try again in a moment.", 503, headers={"Retry-After": "10"})

def prefs(body, user):
    p = user["profile"]
    lang = getattr(body, "language", None) or p.get("language") or "auto"
    if lang != "auto":
        from languages import resolve
        r = resolve(lang); lang = r["name"] if r and r["code"] not in svc().runtime.disabled_languages() else "auto"
    return (getattr(body, "mode", None) or p.get("teaching_mode") or "student", getattr(body, "style", None) or p.get("teaching_style") or "teacher", lang)

def history(user, cid):
    if not cid: return []
    try: return svc().repo.get_context(user["id"], cid, svc().settings.history_turns * 2)
    except NotFoundError: raise not_found("Conversation")

def save(user, section, cid, title, question, answer, res, meta=None):
    try:
        return svc().repo.save_exchange(user["id"], cid, section, title, question, answer, getattr(res, "prompt_tokens", 0), getattr(res, "completion_tokens", 0),
                                        getattr(res, "provider", "none"), getattr(res, "model", "none"), meta or {})
    except NotFoundError: raise not_found("Conversation")
    except DatabaseError: raise ApiError("persistence_failed", "Your answer could not be saved. Please try again.", 503)

def usage(res): return {"prompt_tokens": res.prompt_tokens, "completion_tokens": res.completion_tokens, "total_tokens": res.total_tokens, "provider": res.provider, "model": res.model}
def title_of(text): return re.sub(r"\s+", " ", text).strip()[:60] or "New chat"

def idempotent(endpoint):
    """Optional Idempotency-Key header: a retried request returns the stored response instead of calling the AI again."""
    def deco(fn):
        @wraps(fn)
        def w(*a, **k):
            key = request.headers.get("Idempotency-Key")
            if not key: return ok(fn(*a, **k))
            if not re.fullmatch(r"[A-Za-z0-9_\-]{8,128}", key): raise ApiError("idempotency_key_invalid", "Idempotency-Key must be 8-128 characters (letters, digits, - _).", 400)
            uid, repo = g.auth_user["id"], svc().repo
            h = hashlib.sha256((endpoint + json.dumps(request.get_json(silent=True), sort_keys=True, default=str)).encode()).hexdigest()
            state, row = repo.idem_begin(uid, key, endpoint, h)
            if state == "exists":
                if row["request_hash"] != h: raise ApiError("idempotency_key_reuse", "This Idempotency-Key was used with a different request.", 422)
                if row["status"] == "completed":
                    r = ok(row["response"]); r.headers["Idempotent-Replay"] = "true"; return r
                raise ApiError("request_in_progress", "The same request is still being processed.", 409, headers={"Retry-After": "2"})
            try: data = fn(*a, **k)
            except BaseException:
                try: repo.idem_abort(uid, key, endpoint)
                except Exception: log.error("idempotency abort failed")
                raise
            try: repo.idem_complete(uid, key, endpoint, data)
            except Exception: log.error("idempotency complete failed")
            return ok(data)
        return w
    return deco
