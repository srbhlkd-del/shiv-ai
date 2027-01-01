import os
from dataclasses import dataclass, fields, replace
from urllib.parse import urlparse

class ConfigError(Exception): pass
_PLACEHOLDER = ("your-", "your_", "changeme", "xxx", "<")

def _s(env, k, d=""): return (env.get(k, d) or "").strip()
def _i(env, k, d):
    try: return int(_s(env, k, str(d)))
    except ValueError: raise ConfigError(f"{k} must be an integer")
def _f(env, k, d):
    try: return float(_s(env, k, str(d)))
    except ValueError: raise ConfigError(f"{k} must be a number")
def _real(v): return bool(v) and not any(p in v.lower() for p in _PLACEHOLDER)

@dataclass(frozen=True)
class Settings:
    environment: str = "development"
    supabase_url: str = ""
    supabase_service_key: str = ""
    jwt_secret: str = ""
    jwt_issuer: str = ""
    jwt_audience: str = "authenticated"
    jwks_url: str = ""
    openai_api_key: str = ""
    gemini_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    gemini_model: str = "gemini-2.0-flash"
    openai_embed_model: str = "text-embedding-3-small"
    gemini_embed_model: str = "gemini-embedding-001"
    embed_dim: int = 1536
    provider_priority: tuple = ("openai", "gemini")
    ai_timeout: float = 30.0
    ai_max_retries: int = 2
    ai_backoff: float = 0.5
    ai_deadline: float = 60.0
    allowed_origins: tuple = ()
    rate_limit_default: str = "300 per hour"
    rate_limit_ai: str = "20 per minute;300 per day"
    rate_limit_upload: str = "10 per hour"
    rate_limit_storage_uri: str = "memory://"
    max_request_bytes: int = 16 * 1024 * 1024
    max_json_bytes: int = 64 * 1024
    max_message_chars: int = 4000
    history_turns: int = 6
    free_daily_requests: int = 100
    log_level: str = "INFO"
    math_timeout: float = 8.0
    math_isolation: str = "process"
    profile_cache_ttl: int = 15
    trust_proxy_hops: int = 0
    stt_provider: str = "openai"
    tts_provider: str = "openai"
    openai_stt_model: str = "whisper-1"
    openai_tts_model: str = "tts-1"
    voice_moderation: str = "fail_closed"   # off | fail_open | fail_closed
    max_audio_bytes: int = 5 * 1024 * 1024
    max_tts_chars: int = 1500
    doc_max_bytes: int = 15 * 1024 * 1024
    doc_max_pages: int = 300
    doc_max_chars: int = 1_500_000
    doc_max_per_user: int = 1000
    doc_store_originals: bool = True
    doc_bucket: str = "documents"
    ocr_enabled: bool = True
    ocr_langs: str = "eng"
    clamav_host: str = ""
    clamav_port: int = 3310
    app_url: str = "http://localhost:5173"
    billing_currencies: tuple = ("INR", "USD", "EUR", "GBP")
    inr_provider: str = "razorpay"
    default_provider: str = "stripe"
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""
    webhook_tolerance_seconds: int = 300
    billing_grace_days: int = 2
    reminder_days: int = 3
    company_name: str = "SHIV AI"
    company_address: str = ""
    company_tax_id: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""

    @property
    def is_production(self): return self.environment == "production"
    @property
    def provider_keys(self): return {"openai": self.openai_api_key, "gemini": self.gemini_api_key}

    @classmethod
    def from_env(cls, env=None):
        env = os.environ if env is None else env
        url = _s(env, "SUPABASE_URL").rstrip("/")
        prio = [p.strip() for p in _s(env, "AI_PROVIDER_PRIORITY", "openai,gemini").split(",") if p.strip()]
        first = _s(env, "DEFAULT_AI_PROVIDER")
        if first and first in prio: prio.remove(first)
        if first: prio.insert(0, first)
        iso = _s(env, "MATH_ISOLATION", "process" if os.name == "posix" else "inline")
        return cls(
            environment=_s(env, "ENVIRONMENT", _s(env, "FLASK_ENV", "development")),
            supabase_url=url, supabase_service_key=_s(env, "SUPABASE_SERVICE_ROLE_KEY"),
            jwt_secret=_s(env, "SUPABASE_JWT_SECRET"),
            jwt_issuer=_s(env, "SUPABASE_JWT_ISSUER", f"{url}/auth/v1" if url else ""),
            jwt_audience=_s(env, "SUPABASE_JWT_AUDIENCE", "authenticated"),
            jwks_url=_s(env, "SUPABASE_JWKS_URL", f"{url}/auth/v1/.well-known/jwks.json" if url else ""),
            openai_api_key=_s(env, "OPENAI_API_KEY"), gemini_api_key=_s(env, "GEMINI_API_KEY"),
            openai_model=_s(env, "OPENAI_MODEL", "gpt-4o-mini"), gemini_model=_s(env, "GEMINI_MODEL", "gemini-2.0-flash"),
            openai_embed_model=_s(env, "OPENAI_EMBED_MODEL", "text-embedding-3-small"),
            gemini_embed_model=_s(env, "GEMINI_EMBED_MODEL", "gemini-embedding-001"),
            provider_priority=tuple(prio), ai_timeout=_f(env, "AI_TIMEOUT_SECONDS", 30), ai_max_retries=_i(env, "AI_MAX_RETRIES", 2),
            ai_backoff=_f(env, "AI_BACKOFF_SECONDS", 0.5), ai_deadline=_f(env, "AI_DEADLINE_SECONDS", 60),
            allowed_origins=tuple(o.strip().rstrip("/") for o in _s(env, "ALLOWED_ORIGINS").split(",") if o.strip()),
            rate_limit_default=_s(env, "RATE_LIMIT_DEFAULT", "300 per hour"), rate_limit_ai=_s(env, "RATE_LIMIT_AI", "20 per minute;300 per day"),
            rate_limit_upload=_s(env, "RATE_LIMIT_UPLOAD", "10 per hour"), rate_limit_storage_uri=_s(env, "RATE_LIMIT_STORAGE_URI", "memory://"),
            max_message_chars=_i(env, "MAX_MESSAGE_CHARS", 4000), history_turns=_i(env, "HISTORY_TURNS", 6),
            free_daily_requests=_i(env, "FREE_DAILY_REQUESTS", 100), log_level=_s(env, "LOG_LEVEL", "INFO").upper(),
            math_timeout=_f(env, "MATH_TIMEOUT_SECONDS", 8), math_isolation=iso, profile_cache_ttl=_i(env, "PROFILE_CACHE_TTL", 15),
            trust_proxy_hops=_i(env, "TRUST_PROXY_HOPS", 0),
            stt_provider=_s(env, "VOICE_STT_PROVIDER", "openai"), tts_provider=_s(env, "VOICE_TTS_PROVIDER", "openai"),
            openai_stt_model=_s(env, "OPENAI_STT_MODEL", "whisper-1"), openai_tts_model=_s(env, "OPENAI_TTS_MODEL", "tts-1"),
            voice_moderation=_s(env, "VOICE_MODERATION", "fail_closed").lower(),
            doc_max_bytes=_i(env, "DOC_MAX_BYTES", 15 * 1024 * 1024), doc_max_pages=_i(env, "DOC_MAX_PAGES", 300),
            doc_max_chars=_i(env, "DOC_MAX_CHARS", 1_500_000), doc_max_per_user=_i(env, "DOC_MAX_PER_USER", 1000),
            doc_store_originals=_s(env, "DOC_STORE_ORIGINALS", "true").lower() == "true", doc_bucket=_s(env, "DOC_BUCKET", "documents"),
            app_url=_s(env, "APP_URL", (_s(env, "ALLOWED_ORIGINS").split(",")[0].strip() or "http://localhost:5173")).rstrip("/"),
            billing_currencies=tuple(c.strip().upper() for c in _s(env, "BILLING_CURRENCIES", "INR,USD,EUR,GBP").split(",") if c.strip()),
            inr_provider=_s(env, "BILLING_INR_PROVIDER", "razorpay"), default_provider=_s(env, "BILLING_DEFAULT_PROVIDER", "stripe"),
            stripe_secret_key=_s(env, "STRIPE_SECRET_KEY"), stripe_webhook_secret=_s(env, "STRIPE_WEBHOOK_SECRET"),
            razorpay_key_id=_s(env, "RAZORPAY_KEY_ID"), razorpay_key_secret=_s(env, "RAZORPAY_KEY_SECRET"), razorpay_webhook_secret=_s(env, "RAZORPAY_WEBHOOK_SECRET"),
            webhook_tolerance_seconds=_i(env, "WEBHOOK_TOLERANCE_SECONDS", 300), billing_grace_days=_i(env, "BILLING_GRACE_DAYS", 2), reminder_days=_i(env, "RENEWAL_REMINDER_DAYS", 3),
            company_name=_s(env, "COMPANY_NAME", "SHIV AI"), company_address=_s(env, "COMPANY_ADDRESS"), company_tax_id=_s(env, "COMPANY_TAX_ID"),
            smtp_host=_s(env, "SMTP_HOST"), smtp_port=_i(env, "SMTP_PORT", 587), smtp_user=_s(env, "SMTP_USER"), smtp_password=_s(env, "SMTP_PASSWORD"), smtp_from=_s(env, "SMTP_FROM"),
            ocr_enabled=_s(env, "OCR_ENABLED", "true").lower() == "true", ocr_langs=_s(env, "OCR_LANGS", "eng"), clamav_host=_s(env, "CLAMAV_HOST"), clamav_port=_i(env, "CLAMAV_PORT", 3310),
        )

    @classmethod
    def for_testing(cls, **kw):
        base = dict(environment="testing", supabase_url="http://127.0.0.1:54321", supabase_service_key="test-service-key-0000000000",
                    jwt_secret="test-secret-test-secret-test-secret-123456", jwt_issuer="http://127.0.0.1:54321/auth/v1",
                    jwks_url="http://127.0.0.1:54321/auth/v1/.well-known/jwks.json", openai_api_key="sk-test-000000000", gemini_api_key="g-test-000000000",
                    ai_backoff=0.0, math_timeout=10.0, math_isolation="process", profile_cache_ttl=0, voice_moderation="off",
                    allowed_origins=("http://localhost:5173",), stripe_secret_key="sk_test_000000000", stripe_webhook_secret="whsec_test_secret_0000", razorpay_key_id="rzp_test_000000", razorpay_key_secret="rzp_secret_00000", razorpay_webhook_secret="rzp_whsec_test_0000", rate_limit_ai="1000 per minute", rate_limit_default="10000 per hour", rate_limit_upload="1000 per hour")
        base.update(kw); return cls(**base)

    def validate(self):
        """Returns (errors, warnings)."""
        E, W = [], []
        if self.environment not in ("development", "testing", "production"): E.append("ENVIRONMENT must be development, testing or production")
        u = urlparse(self.supabase_url)
        if not self.supabase_url or not u.netloc: E.append("SUPABASE_URL is missing or invalid")
        elif u.scheme != "https" and not (u.hostname in ("localhost", "127.0.0.1") and not self.is_production): E.append("SUPABASE_URL must use https")
        if not _real(self.supabase_service_key): E.append("SUPABASE_SERVICE_ROLE_KEY is missing")
        if not self.jwt_issuer: E.append("JWT issuer could not be derived; set SUPABASE_JWT_ISSUER")
        if not self.jwt_secret: W.append("SUPABASE_JWT_SECRET not set: only asymmetric (JWKS) Supabase tokens will be accepted")
        if not any(_real(k) for k in self.provider_keys.values()): (E if self.is_production else W).append("No AI provider key configured (OPENAI_API_KEY or GEMINI_API_KEY)")
        for p in self.provider_priority:
            if p not in ("openai", "gemini"): E.append(f"Unknown AI provider '{p}'")
        for name, m in (("OPENAI_MODEL", self.openai_model), ("GEMINI_MODEL", self.gemini_model)):
            if not m or not all(c.isalnum() or c in "._:/-" for c in m): E.append(f"{name} is invalid")
        for o in self.allowed_origins:
            if o == "*" and self.is_production: E.append("ALLOWED_ORIGINS must not be * in production")
            elif not o.startswith(("http://", "https://")) and o != "*": E.append(f"ALLOWED_ORIGINS entry '{o}' is invalid")
        try:
            from limits import parse_many
            for n, v in (("RATE_LIMIT_DEFAULT", self.rate_limit_default), ("RATE_LIMIT_AI", self.rate_limit_ai), ("RATE_LIMIT_UPLOAD", self.rate_limit_upload)): parse_many(v)
        except Exception: E.append("A RATE_LIMIT_* value is not valid (example: '20 per minute;300 per day')")
        for n, k, w in (("STRIPE", self.stripe_secret_key, self.stripe_webhook_secret), ("RAZORPAY", self.razorpay_key_id and self.razorpay_key_secret, self.razorpay_webhook_secret)):
            if k and not w: E.append(f"{n}: payments are configured but the webhook secret is missing (never activate plans without verified webhooks)")
            if w and not k: E.append(f"{n}: a webhook secret is set but the API keys are missing")
        if (self.razorpay_key_id and not self.razorpay_key_secret) or (self.razorpay_key_secret and not self.razorpay_key_id): E.append("RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET must be set together")
        if self.inr_provider not in ("razorpay", "stripe") or self.default_provider not in ("razorpay", "stripe"): E.append("BILLING_*_PROVIDER must be razorpay or stripe")
        if any(len(c) != 3 or not c.isalpha() for c in self.billing_currencies) or not self.billing_currencies: E.append("BILLING_CURRENCIES must be 3-letter codes")
        if not self.app_url.startswith(("http://", "https://")): E.append("APP_URL is invalid")
        elif self.is_production and not self.app_url.startswith("https://") and (self.stripe_secret_key or self.razorpay_key_id): E.append("APP_URL must use https when payments are enabled")
        if not 60 <= self.webhook_tolerance_seconds <= 3600: E.append("WEBHOOK_TOLERANCE_SECONDS must be 60-3600")
        if self.log_level not in ("DEBUG", "INFO", "WARNING", "ERROR"): E.append("LOG_LEVEL is invalid")
        if self.math_isolation not in ("process", "inline"): E.append("MATH_ISOLATION must be process or inline")
        if self.voice_moderation not in ("off", "fail_open", "fail_closed"): E.append("VOICE_MODERATION must be off, fail_open or fail_closed")
        if self.is_production and self.rate_limit_storage_uri.startswith("memory"): W.append("Rate limits are stored in memory; use Redis (RATE_LIMIT_STORAGE_URI) with several workers")
        if self.is_production and self.math_isolation == "inline": W.append("MATH_ISOLATION=inline has no timeout protection")
        return E, W
