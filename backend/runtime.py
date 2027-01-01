"""Settings that a super admin can change while the server runs (stored in system_settings, cached for a few seconds).
Every key has a type check. If the database cannot be read, the last known values (or the .env defaults) are used."""
import logging, re, threading, time
from errors import ApiError
from languages import LANGUAGES, resolve
log = logging.getLogger("shiv.runtime")
_MODEL = re.compile(r"^[A-Za-z0-9._:/-]{1,80}$")
KEYS = {
    "maintenance_mode": ("bool", "Pause all AI features for non-admins (shows a maintenance message)."),
    "free_daily_requests": ("int", "AI requests each normal user can make per day (1-100000)."),
    "ai.provider_priority": ("providers", "Order of AI providers. A provider not in the list is disabled."),
    "ai.openai_model": ("model", "OpenAI chat model name."),
    "ai.gemini_model": ("model", "Gemini chat model name."),
    "ai.openai_model_advanced": ("model", "OpenAI model used for plans with advanced models (default: same as the standard model)."),
    "ai.gemini_model_advanced": ("model", "Gemini model used for plans with advanced models (default: same as the standard model)."),
    "languages.disabled": ("langs", "Language codes users cannot choose (English cannot be disabled)."),
    "voice.stt_enabled": ("bool", "Allow server speech-to-text."),
    "voice.tts_enabled": ("bool", "Allow server text-to-speech."),
    "voice.moderation_mode": ("mod", "If the safety check cannot run: off, fail_open (allow) or fail_closed (block)."),
}

def defaults(s):
    return {"maintenance_mode": False, "free_daily_requests": s.free_daily_requests, "ai.provider_priority": list(s.provider_priority), "ai.openai_model": s.openai_model,
            "ai.gemini_model": s.gemini_model, "ai.openai_model_advanced": s.openai_model, "ai.gemini_model_advanced": s.gemini_model, "languages.disabled": [], "voice.stt_enabled": True, "voice.tts_enabled": True, "voice.moderation_mode": s.voice_moderation}

def validate(key, v):
    if key not in KEYS: raise ApiError("setting_unknown", "Unknown setting.", 404)
    kind, bad = KEYS[key][0], ApiError("validation_error", f"Invalid value for {key}.", 422, details=[{"field": "value", "message": f"expected {KEYS[key][0]}"}])
    if kind == "bool":
        if not isinstance(v, bool): raise bad
        return v
    if kind == "int":
        if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= 100000: raise bad
        return v
    if kind == "model":
        if not isinstance(v, str) or not _MODEL.match(v): raise bad
        return v
    if kind == "mod":
        if v not in ("off", "fail_open", "fail_closed"): raise bad
        return v
    if kind == "providers":
        if not isinstance(v, list) or not 1 <= len(v) <= 2 or len(set(v)) != len(v) or any(p not in ("openai", "gemini") for p in v): raise bad
        return v
    if kind == "langs":
        if not isinstance(v, list) or len(v) > 40 or any(not isinstance(c, str) for c in v): raise bad
        out = []
        for c in v:
            r = resolve(c)
            if r is None or r["code"] == "en": raise bad
            if r["code"] not in out: out.append(r["code"])
        return out
    raise bad

class RuntimeConfig:
    def __init__(self, settings, repo, ttl=15, clock=time.monotonic):
        self.s, self.repo, self.ttl, self.clock = settings, repo, ttl, clock
        self._over, self._meta, self._exp, self._lock = {}, {}, 0.0, threading.Lock()
    def _refresh(self, force=False):
        if not force and self.clock() < self._exp: return
        try:
            rows = self.repo.get_settings(); over, meta = {}, {}
            for r in rows:
                try: over[r["key"]] = validate(r["key"], r["value"]); meta[r["key"]] = {"updated_at": r.get("updated_at"), "updated_by": r.get("updated_by")}
                except ApiError: log.warning("ignoring invalid stored setting %s", r.get("key"))
            with self._lock: self._over, self._meta = over, meta
        except Exception as e:
            log.warning("settings unavailable, using last known values: %s", type(e).__name__)
        self._exp = self.clock() + self.ttl
    def get(self, key):
        self._refresh(); return self._over.get(key, defaults(self.s)[key])
    def describe(self):
        self._refresh(force=True); d = defaults(self.s)
        return [{"key": k, "type": KEYS[k][0], "description": KEYS[k][1], "default": d[k], "value": self._over.get(k, d[k]), "overridden": k in self._over, **self._meta.get(k, {})} for k in KEYS]
    def set(self, key, value, uid):
        v = validate(key, value); old = self.get(key); self.repo.set_setting(key, v, uid)
        with self._lock: self._over[key] = v
        self._exp = 0.0; return old, v
    def reset(self, key, uid):
        validate_key = key in KEYS
        if not validate_key: raise ApiError("setting_unknown", "Unknown setting.", 404)
        old = self.get(key); self.repo.delete_setting(key)
        with self._lock: self._over.pop(key, None)
        self._exp = 0.0; return old
    def disabled_languages(self): return set(self.get("languages.disabled"))
    def effective_models(self, advanced=False):
        sfx = "_advanced" if advanced else ""
        o, g = self.get("ai.openai_model" + sfx), self.get("ai.gemini_model" + sfx)
        if advanced:   # an unset advanced model follows the standard one, including later changes to it
            if "ai.openai_model_advanced" not in self._over: o = self.get("ai.openai_model")
            if "ai.gemini_model_advanced" not in self._over: g = self.get("ai.gemini_model")
        return {"openai": o, "gemini": g}
