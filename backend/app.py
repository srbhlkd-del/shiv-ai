import logging, re, time, uuid
from flask import Flask, g, request, jsonify
from flask_cors import CORS
from flask_limiter import Limiter
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix
from ai.embeddings import Embedder
from ai.providers import AIEngine
from auth import ProfileCache, TokenVerifier, rate_key
from config import Settings, ConfigError
from errors import ApiError, ok, fail, DatabaseError, NotFoundError
from logsetup import configure_logging, log_event, request_id_var
from repo import SupabaseRepo
from runtime import RuntimeConfig
from billing.gateways import build_gateways
from billing.service import BillingService
from services import Services, svc
from voice.providers import build_stt, build_tts, build_moderator

log = logging.getLogger("shiv")

def create_app(settings=None, repo=None, ai=None, embedder=None, verifier=None, moderator=None):
    s = settings or Settings.from_env()
    errors, warnings = s.validate()
    configure_logging(s.log_level)
    if errors and s.is_production: raise ConfigError("Invalid configuration: " + "; ".join(errors))
    for m in errors + warnings: log_event(log, "config_issue", logging.WARNING, issue=m)
    app = Flask(__name__)
    app.config.update(MAX_CONTENT_LENGTH=s.max_request_bytes, JSON_SORT_KEYS=False, PROPAGATE_EXCEPTIONS=False, DEBUG=False, TESTING=s.environment == "testing")
    if s.trust_proxy_hops: app.wsgi_app = ProxyFix(app.wsgi_app, x_for=s.trust_proxy_hops, x_proto=s.trust_proxy_hops, x_host=s.trust_proxy_hops)
    if s.allowed_origins:
        CORS(app, origins=list(s.allowed_origins), methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"], allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Request-ID"],
             expose_headers=["X-Request-ID", "Retry-After", "Idempotent-Replay", "Content-Disposition", "X-Moderation"], max_age=600, supports_credentials=False)
    limiter = Limiter(key_func=rate_key, app=app, default_limits=[s.rate_limit_default], storage_uri=s.rate_limit_storage_uri, headers_enabled=True, swallow_errors=True)
    ai_engine = ai or AIEngine(s)
    the_repo = repo or SupabaseRepo(s)
    app.extensions["shiv"] = Services(settings=s, repo=the_repo, runtime=(rt := RuntimeConfig(s, the_repo, ttl=s.profile_cache_ttl)), billing=BillingService(s, the_repo, rt, build_gateways(s)), ai=ai_engine, embedder=embedder or Embedder(s), verifier=verifier or TokenVerifier(s),
                                      profiles=ProfileCache(s.profile_cache_ttl), voice_stt=build_stt(s), voice_tts=build_tts(s), moderator=moderator or build_moderator(s))
    app.extensions["limiter"] = limiter

    from routes import ai_routes, tools_routes, quiz_routes, convo_routes, voice_routes, language_routes, admin_routes, doc_routes, community_routes, billing_routes, admin_billing_routes
    for bp in (ai_routes.bp, tools_routes.bp, quiz_routes.bp, voice_routes.bp, language_routes.bp):
        limiter.limit(s.rate_limit_ai)(bp)
    limiter.limit("30 per hour")(community_routes.bp)
    docs_bp = doc_routes.create(limiter, s)
    for bp in (ai_routes.bp, tools_routes.bp, quiz_routes.bp, convo_routes.bp, voice_routes.bp, language_routes.bp, admin_routes.bp, community_routes.bp, admin_billing_routes.bp, billing_routes.create(limiter), docs_bp): app.register_blueprint(bp)

    @app.before_request
    def _start():
        rid = request.headers.get("X-Request-ID", "")
        g.request_id = rid if re.fullmatch(r"[A-Za-z0-9._-]{8,64}", rid) else uuid.uuid4().hex
        request_id_var.set(g.request_id); g.t0 = time.monotonic()

    @app.after_request
    def _headers(r):
        r.headers["X-Request-ID"] = g.get("request_id", "-")
        r.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer", "Cache-Control": r.headers.get("Cache-Control", "no-store"),
                          "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'", "Permissions-Policy": "geolocation=(), camera=(), microphone=()"})
        if s.is_production: r.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        u = g.get("auth_user")
        log_event(log, "request", method=request.method, path=request.path, status=r.status_code, ms=int((time.monotonic() - g.get("t0", time.monotonic())) * 1000), user=u["id"] if u else None)
        return r

    @app.errorhandler(ApiError)
    def _api(e): return fail(e.code, e.message, e.status, e.details, e.headers)
    @app.errorhandler(DatabaseError)
    def _db(e): return fail("database_unavailable", "The service is temporarily unavailable. Please try again.", 503, headers={"Retry-After": "5"})
    @app.errorhandler(NotFoundError)
    def _nf(e): return fail("not_found", "Not found.", 404)
    @app.errorhandler(HTTPException)
    def _http(e):
        code = {404: "not_found", 405: "method_not_allowed", 413: "payload_too_large", 415: "unsupported_media_type", 429: "rate_limited", 400: "bad_request"}.get(e.code, "http_error")
        return fail(code, {429: "Too many requests. Please slow down.", 413: "The request is too large."}.get(e.code, e.name + "."), e.code or 500)
    @app.errorhandler(Exception)
    def _any(e):
        log.error("unhandled error", exc_info=(type(e), None, None))
        return fail("internal_error", "Something went wrong on our side.", 500)

    @limiter.exempt
    @app.get("/health")
    def health(): return jsonify(status="ok")

    @app.get("/v1/health/ready")
    def ready():
        sv = svc(); db = sv.repo.ping(); n = sv.ai.configured_count; good = db and n > 0
        r = ok({"status": "ready" if good else "degraded", "checks": {"database": db, "ai_providers_configured": n}}); r.status_code = 200 if good else 503; return r
    return app
