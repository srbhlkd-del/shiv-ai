import logging
from flask import Blueprint, g, request, Response
from auth import require_auth
from errors import ApiError, ok
from languages import resolve, public_catalog
from services import svc
from validation import parse_json, Speak
from voice import personalities
from voice.providers import sniff_audio
from routes.helpers import check_voice_limit
log = logging.getLogger("shiv.voice")
bp = Blueprint("voice", __name__, url_prefix="/v1/voice")

def check_moderation(text):
    """Explicit policy: off = skip; fail_open = allow if the check cannot run (logged); fail_closed = block if the check cannot run."""
    s = svc(); mode = s.runtime.get("voice.moderation_mode")
    if mode == "off" or s.moderator is None: return "skipped"
    r = s.moderator(text)
    if r == "flagged": raise ApiError("content_not_allowed", "That content cannot be processed.", 422)
    if r == "unavailable":
        if mode == "fail_closed": raise ApiError("moderation_unavailable", "Safety checking is unavailable right now, so voice features are paused. Please type instead or try later.", 503)
        log.warning("moderation unavailable; allowing (fail_open)"); return "unavailable_allowed"
    return "ok"

def _usage(feature, n):
    try: svc().repo.log_usage(g.auth_user["id"], feature, n)
    except Exception as e: log.error("usage logging failed: %s", type(e).__name__)

@bp.get("/config")
@require_auth
def config():
    s = svc()
    return ok({"server_stt": s.voice_stt is not None and s.runtime.get("voice.stt_enabled"), "server_tts": s.voice_tts is not None and s.runtime.get("voice.tts_enabled"), "personalities": personalities.public(), "languages": public_catalog(),
               "moderation_mode": s.runtime.get("voice.moderation_mode"), "stt_enabled": s.runtime.get("voice.stt_enabled"), "tts_enabled": s.runtime.get("voice.tts_enabled"), "limits": {"max_audio_bytes": s.settings.max_audio_bytes, "max_tts_chars": s.settings.max_tts_chars},
               "notice": "Language support is as documented by providers. It has not been verified for every language."})

@bp.post("/transcribe")
@require_auth
def transcribe():
    s = svc()
    if not s.runtime.get("voice.stt_enabled"): raise ApiError("voice_disabled", "Server speech-to-text has been turned off by the administrator.", 503)
    if s.voice_stt is None: raise ApiError("voice_unavailable", "Server speech-to-text is not configured. Use browser voice or type.", 503)
    check_voice_limit(g.auth_user)
    f = request.files.get("audio")
    if f is None: raise ApiError("audio_required", "Upload audio in the 'audio' field.", 400)
    data = f.read(s.settings.max_audio_bytes + 1)
    if len(data) > s.settings.max_audio_bytes: raise ApiError("audio_too_large", "Audio is too large. Keep it under 5 MB.", 413)
    kind = sniff_audio(data)
    if kind is None: raise ApiError("audio_type_unsupported", "Unsupported audio format.", 415)
    code, lv = None, request.form.get("language")
    if lv:
        lang = resolve(lv)
        if lang is None: raise ApiError("language_not_supported", "Unknown language.", 400)
        if lang["code"] in s.runtime.disabled_languages(): raise ApiError("language_not_supported", "This language is currently disabled.", 400)
        if not lang["server_speech"]: raise ApiError("language_not_supported", f"Server speech recognition is not available for {lang['name']}. Type, or try browser voice.", 400)
        code = lang["whisper"]
    try: text = s.voice_stt.transcribe(data, kind[0], kind[1], code)
    except Exception as e:
        log.error("stt failed: %s", type(e).__name__); raise ApiError("stt_failed", "Could not transcribe the audio. Please try again.", 502)
    finally: del data   # recordings are never stored
    if not text: raise ApiError("no_speech", "No speech detected. Please try again.", 422)
    mod = check_moderation(text); _usage("voice_stt", len(text))
    return ok({"text": text, "language": lv, "moderation": mod})

@bp.post("/speak")
@require_auth
def speak():
    s = svc()
    if not s.runtime.get("voice.tts_enabled"): raise ApiError("voice_disabled", "Server text-to-speech has been turned off by the administrator.", 503)
    if s.voice_tts is None: raise ApiError("voice_unavailable", "Server text-to-speech is not configured. Use browser voice.", 503)
    b = parse_json(Speak); check_voice_limit(g.auth_user)
    if len(b.text) > s.settings.max_tts_chars: raise ApiError("text_too_long", f"Text must be at most {s.settings.max_tts_chars} characters.", 400)
    p = personalities.get(b.personality)
    if p is None: raise ApiError("personality_invalid", "Unknown voice personality.", 400)
    lang = resolve(b.language)
    if lang is None or not lang["server_speech"] or lang["code"] in s.runtime.disabled_languages(): raise ApiError("language_not_supported", "Server voice is not available for this language. Use browser voice.", 400)
    speed = max(0.5, min(2.0, round(b.speed * p["speed"], 2)))
    mod = check_moderation(b.text)
    try: audio, mime = s.voice_tts.synthesize(b.text, p["openai_voice"], speed)
    except Exception as e:
        log.error("tts failed: %s", type(e).__name__); raise ApiError("tts_failed", "Could not generate speech. Please try again.", 502)
    _usage("voice_tts", len(b.text))
    return Response(audio, mimetype=mime, headers={"Cache-Control": "no-store", "X-Moderation": mod})
