"""Provider-independent AI engine: priority order, timeouts, retry with backoff (transient errors only),
fallback between providers, health tracking. Provider exception text is never shown to users or logged."""
import logging, random, time, threading
from dataclasses import dataclass
from logsetup import log_event
log = logging.getLogger("shiv.ai")

AUTH, QUOTA, RATE, TIMEOUT, SERVICE, INVALID, EMPTY, CONFIG, UNKNOWN = "auth", "quota", "rate_limit", "timeout", "service", "invalid_request", "empty", "config", "unknown"
RETRYABLE = {RATE, TIMEOUT, SERVICE}

class AIError(Exception):
    def __init__(self, category, provider="?"): super().__init__(category); self.category, self.provider = category, provider
    @property
    def retryable(self): return self.category in RETRYABLE

class AllProvidersFailed(Exception):
    def __init__(self, errors): super().__init__("all providers failed"); self.errors = errors

@dataclass
class AIResult:
    text: str; prompt_tokens: int; completion_tokens: int; provider: str; model: str; latency_ms: int
    @property
    def total_tokens(self): return self.prompt_tokens + self.completion_tokens

def classify(e) -> str:
    name, msg = type(e).__name__.lower(), str(e).lower()
    if "timeout" in name or isinstance(e, TimeoutError): return TIMEOUT
    status = getattr(e, "status_code", None)
    if not isinstance(status, int): status = getattr(e, "code", None)
    if not isinstance(status, int): status = getattr(getattr(e, "response", None), "status_code", None)
    if isinstance(status, int):
        if "api key" in msg and ("invalid" in msg or "not valid" in msg): return AUTH
        if status in (401, 403): return AUTH
        if status == 402: return QUOTA
        if status == 429: return QUOTA if ("insufficient_quota" in msg or "billing" in msg) else RATE
        if status == 404: return CONFIG
        if status in (408, 504): return TIMEOUT
        if status in (400, 413, 422): return INVALID
        if status >= 500: return SERVICE
    if "connection" in name: return SERVICE
    return UNKNOWN

class Provider:
    name = "base"
    override_model = None
    def __init__(self, settings): self.s = settings
    @property
    def default_model(self): return ""
    @property
    def model(self): return self.override_model or self.default_model
    def configured(self): return False
    def _call(self, system, messages, json_mode, model=None): raise NotImplementedError
    def complete(self, system, messages, json_mode=False, model=None) -> AIResult:
        t0 = time.monotonic()
        use = model or self.model
        try: text, pt, ct = self._call(system, messages, json_mode, use)
        except AIError: raise
        except Exception as e: raise AIError(classify(e), self.name) from None
        if not text or not text.strip(): raise AIError(EMPTY, self.name)
        return AIResult(text.strip(), pt or 0, ct or 0, self.name, use, int((time.monotonic() - t0) * 1000))

class OpenAIProvider(Provider):
    name = "openai"
    default_model = property(lambda s: s.s.openai_model)
    def configured(self): return bool(self.s.openai_api_key)
    def _call(self, system, messages, json_mode, model=None):
        from openai import OpenAI
        kw = {"response_format": {"type": "json_object"}} if json_mode else {}
        r = OpenAI(api_key=self.s.openai_api_key, timeout=self.s.ai_timeout, max_retries=0).chat.completions.create(
            model=model or self.model, messages=[{"role": "system", "content": system}, *messages], **kw)
        ch = r.choices[0]
        if ch.finish_reason == "content_filter": raise AIError(EMPTY, self.name)
        u = r.usage
        return ch.message.content, getattr(u, "prompt_tokens", 0), getattr(u, "completion_tokens", 0)

class GeminiProvider(Provider):
    name = "gemini"
    default_model = property(lambda s: s.s.gemini_model)
    def configured(self): return bool(self.s.gemini_api_key)
    def _call(self, system, messages, json_mode, model=None):
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=self.s.gemini_api_key, http_options=types.HttpOptions(timeout=int(self.s.ai_timeout * 1000)))
        contents = [types.Content(role="user" if m["role"] == "user" else "model", parts=[types.Part(text=m["content"])]) for m in messages]
        cfg = types.GenerateContentConfig(system_instruction=system, **({"response_mime_type": "application/json"} if json_mode else {}))
        r = client.models.generate_content(model=model or self.model, contents=contents, config=cfg)
        try: text = r.text
        except Exception: text = None
        u = r.usage_metadata
        return text, getattr(u, "prompt_token_count", 0), getattr(u, "candidates_token_count", 0)

PROVIDER_CLASSES = {"openai": OpenAIProvider, "gemini": GeminiProvider}

class Health:
    def __init__(self): self.ok = self.fail = self.consec = 0; self.last_error = None; self.last_ok = None; self.unhealthy_until = 0.0; self.last_latency = None

class AIEngine:
    def __init__(self, settings, providers=None, sleep=time.sleep, clock=time.monotonic):
        self.s, self.sleep, self.clock = settings, sleep, clock
        self.providers = providers if providers is not None else [PROVIDER_CLASSES[n](settings) for n in settings.provider_priority if n in PROVIDER_CLASSES]
        self.providers = [p for p in self.providers if p.configured()]
        self.health = {p.name: Health() for p in self.providers}; self._lock = threading.Lock(); self._priority = None
    def apply_runtime(self, priority, models):
        """Admin-controlled: provider order (providers not listed are disabled) and model names."""
        with self._lock:
            self._priority = list(priority)
            for p in self.providers: p.override_model = models.get(p.name) or None
    @property
    def configured_count(self): return len(self.providers)

    def _record(self, p, err=None, latency=None):
        h = self.health[p.name]
        with self._lock:
            if err is None: h.ok += 1; h.consec = 0; h.last_ok = time.time(); h.last_latency = latency; return
            h.fail += 1; h.last_error = err.category
            if err.category != INVALID:
                h.consec += 1
                if err.category in (AUTH, CONFIG): h.unhealthy_until = self.clock() + 300
                elif h.consec >= 3: h.unhealthy_until = self.clock() + 30

    def complete(self, system, messages, json_mode=False, models=None) -> AIResult:
        if not self.providers: raise AllProvidersFailed([AIError(CONFIG)])
        start, errors = self.clock(), []
        now = self.clock()
        pri = self._priority
        pool = sorted([p for p in self.providers if pri is None or p.name in pri], key=lambda p: pri.index(p.name) if pri else 0)
        if not pool: raise AllProvidersFailed([AIError(CONFIG)])
        order = sorted(pool, key=lambda p: self.health[p.name].unhealthy_until > now)   # healthy first, keeps priority order
        for p in order:
            attempt = 0
            while True:
                try:
                    r = p.complete(system, messages, json_mode, (models or {}).get(p.name)); self._record(p, latency=r.latency_ms)
                    log_event(log, "ai_ok", provider=p.name, model=r.model, latency_ms=r.latency_ms, tokens=r.total_tokens, attempt=attempt)
                    return r
                except AIError as e:
                    self._record(p, e); errors.append(e)
                    log_event(log, "ai_error", logging.WARNING, provider=p.name, category=e.category, attempt=attempt)
                    if e.retryable and attempt < self.s.ai_max_retries and self.clock() - start < self.s.ai_deadline:
                        self.sleep(min(8.0, self.s.ai_backoff * (2 ** attempt) + random.random() * self.s.ai_backoff)); attempt += 1; continue
                    break
        raise AllProvidersFailed(errors)

    def health_report(self):
        now = self.clock()
        return {n: {"ok": h.ok, "failed": h.fail, "consecutive_failures": h.consec, "last_error": h.last_error, "last_latency_ms": h.last_latency,
                    "available": h.unhealthy_until <= now, "enabled": self._priority is None or n in self._priority,
                    "model": next((p.model for p in self.providers if p.name == n), None)} for n, h in self.health.items()}
