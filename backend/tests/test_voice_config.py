import json
import io, pytest
from tests.conftest import *
from config import Settings, ConfigError
from languages import resolve, public_catalog, LANGUAGES
from voice import personalities
from voice.providers import sniff_audio
from app import create_app

WEBM = b"\x1a\x45\xdf\xa3" + b"\x00" * 64
class STT:
    def __init__(self, text="hello world"): self.text, self.calls = text, []
    def transcribe(self, a, e, m, lang): self.calls.append((e, lang)); return self.text
class TTS:
    def __init__(self): self.calls = []
    def synthesize(self, t, v, s): self.calls.append((v, s)); return b"ID3audio", "audio/mpeg"
def venv(make_env, mode="off", mod=None, stt=None, tts=None):
    e = make_env(settings=Settings.for_testing(voice_moderation=mode), moderator=mod); sv = e.app.extensions["shiv"]; sv.voice_stt = stt or STT(); sv.voice_tts = tts or TTS(); return e
def tr(e, data=WEBM, who=A, **form): return e.c.post("/v1/voice/transcribe", data={**form, "audio": (io.BytesIO(data), "a.webm")}, content_type="multipart/form-data", headers=H(who))

def test_catalog(): assert len({l["code"] for l in LANGUAGES}) == len(LANGUAGES) and resolve("HI")["name"] == "Hindi" and resolve("Marathi") and resolve("x") is None and all("whisper" not in l for l in public_catalog())
def test_shared_json_in_sync():
    import os; p = os.path.join(os.path.dirname(__file__), "..", "..", "shared", "languages.json"); assert json.load(open(p, encoding="utf-8")) == public_catalog()
def test_personalities(): assert len(personalities.PERSONALITIES) == 8 and all("openai_voice" not in p for p in personalities.public())
def test_sniff(): assert sniff_audio(WEBM)[0] == "webm" and sniff_audio(b"<html>text only here</html>") is None
def test_transcribe_ok_and_language_mapping(make_env):
    e = venv(make_env); r = tr(e, language="Marathi"); assert r.json["data"]["text"] == "hello world" and e.app.extensions["shiv"].voice_stt.calls[0] == ("webm", "mr")
@pytest.mark.parametrize("kw,status", [({"data": b"plain text, not audio at all"}, 415), ({"language": "Odia"}, 400), ({"language": "Klingon"}, 400)])
def test_transcribe_rejections(make_env, kw, status): assert tr(venv(make_env), **kw).status_code == status
def test_transcribe_size_and_missing(make_env):
    e = venv(make_env); e.app.extensions["shiv"].settings = Settings.for_testing(max_audio_bytes=100); assert tr(e, WEBM + b"\0" * 200).status_code == 413
    assert e.c.post("/v1/voice/transcribe", data={}, content_type="multipart/form-data", headers=H()).status_code == 400 and e.c.post("/v1/voice/transcribe").status_code == 401
def test_no_speech(make_env): assert tr(venv(make_env, stt=STT(""))).status_code == 422
def test_provider_error_hidden(make_env):
    class Boom(STT):
        def transcribe(self, *a): raise RuntimeError("secret sk-zzz")
    r = tr(venv(make_env, stt=Boom())); assert r.status_code == 502 and "sk-zzz" not in r.get_data(as_text=True)
def test_moderation_modes(make_env):
    assert tr(venv(make_env, "fail_closed", lambda t: "flagged")).status_code == 422
    assert tr(venv(make_env, "fail_closed", lambda t: "unavailable")).json["error"]["code"] == "moderation_unavailable"
    r = tr(venv(make_env, "fail_open", lambda t: "unavailable")); assert r.status_code == 200 and r.json["data"]["moderation"] == "unavailable_allowed"
    assert tr(venv(make_env, "fail_closed", lambda t: "ok")).json["data"]["moderation"] == "ok" and tr(venv(make_env, "off", lambda t: "flagged")).status_code == 200
def speak(e, **b): return e.c.post("/v1/voice/speak", json={"text": "Hello", **b}, headers=H())
def test_speak(make_env):
    e = venv(make_env); r = speak(e, personality="calm", language="Hindi", speed=1.5); assert r.status_code == 200 and r.mimetype == "audio/mpeg" and r.headers["Cache-Control"] == "no-store"
    assert e.app.extensions["shiv"].voice_tts.calls[0] == ("fable", round(1.5 * 0.85, 2))
@pytest.mark.parametrize("b,s", [({"text": ""}, 422), ({"text": "x" * 1501}, 422), ({"personality": "robot"}, 400), ({"language": "Odia"}, 400), ({"speed": 5}, 422), ({"speed": "fast"}, 422), ({"extra": 1}, 422)])
def test_speak_validation(make_env, b, s): assert speak(venv(make_env), **b).status_code == s
def test_speak_moderation_blocks_before_tts(make_env):
    tts = TTS(); e = venv(make_env, "fail_closed", lambda t: "flagged", tts=tts); assert speak(e).status_code == 422 and not tts.calls
def test_voice_config_and_unconfigured(make_env):
    e = venv(make_env); d = e.c.get("/v1/voice/config", headers=H()).json["data"]; assert len(d["personalities"]) == 8 and d["server_stt"] and d["moderation_mode"] == "off"
    e.app.extensions["shiv"].voice_tts = None; assert speak(e).status_code == 503

# ---------- config ----------
def test_config_validation():
    assert Settings.for_testing().validate() == ([], [])
    E, W = Settings.from_env({"ENVIRONMENT": "production", "SUPABASE_URL": "http://x.co", "ALLOWED_ORIGINS": "*", "RATE_LIMIT_AI": "banana", "OPENAI_MODEL": "bad model!", "AI_PROVIDER_PRIORITY": "openai,claude"}).validate()
    for needle in ("https", "SERVICE_ROLE", "No AI provider", "ALLOWED_ORIGINS", "RATE_LIMIT", "OPENAI_MODEL", "Unknown AI provider"): assert any(needle in x for x in E), needle
def test_placeholder_secrets_rejected():
    E, _ = Settings.from_env({"SUPABASE_URL": "https://a.supabase.co", "SUPABASE_SERVICE_ROLE_KEY": "your-service-role-key"}).validate(); assert any("SERVICE_ROLE" in x for x in E)
def test_production_refuses_to_start_misconfigured():
    with pytest.raises(ConfigError): create_app(Settings.from_env({"ENVIRONMENT": "production"}))
def test_derived_issuer_and_default_provider():
    s = Settings.from_env({"SUPABASE_URL": "https://abc.supabase.co/", "DEFAULT_AI_PROVIDER": "gemini"}); assert s.jwt_issuer == "https://abc.supabase.co/auth/v1" and s.provider_priority[0] == "gemini" and s.jwks_url.endswith("jwks.json")
def test_bad_numbers_fail_clearly():
    with pytest.raises(ConfigError): Settings.from_env({"AI_MAX_RETRIES": "many"})
def test_debug_is_never_on(env): assert env.app.debug is False
