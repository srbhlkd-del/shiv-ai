"""Replaceable speech providers. Audio is processed in memory only; never written to disk or the database."""
from abc import ABC, abstractmethod
import logging
log = logging.getLogger("shiv.voice")
_SIGS = [(b"\x1a\x45\xdf\xa3", "webm", "audio/webm"), (b"OggS", "ogg", "audio/ogg")]

def sniff_audio(data: bytes):
    """(extension, mime) from magic bytes or None. The client's content-type is never trusted."""
    if len(data) < 12: return None
    for sig, ext, mime in _SIGS:
        if data.startswith(sig): return ext, mime
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE": return "wav", "audio/wav"
    if data[:3] == b"ID3" or (data[0] == 0xFF and (data[1] & 0xE0) == 0xE0): return "mp3", "audio/mpeg"
    if data[4:8] == b"ftyp": return "m4a", "audio/mp4"
    return None

class STTProvider(ABC):
    name = "base"
    @abstractmethod
    def transcribe(self, audio: bytes, ext: str, mime: str, language_code): ...
class TTSProvider(ABC):
    name = "base"
    @abstractmethod
    def synthesize(self, text: str, voice: str, speed: float): ...

class OpenAISTT(STTProvider):
    name = "openai"
    def __init__(self, s): self.s = s
    def transcribe(self, audio, ext, mime, language_code):
        from openai import OpenAI
        kw = {"model": self.s.openai_stt_model, "file": (f"audio.{ext}", audio, mime)}
        if language_code: kw["language"] = language_code
        return (OpenAI(api_key=self.s.openai_api_key, timeout=30, max_retries=0).audio.transcriptions.create(**kw).text or "").strip()
class OpenAITTS(TTSProvider):
    name = "openai"
    def __init__(self, s): self.s = s
    def synthesize(self, text, voice, speed):
        from openai import OpenAI
        r = OpenAI(api_key=self.s.openai_api_key, timeout=30, max_retries=0).audio.speech.create(model=self.s.openai_tts_model, voice=voice, input=text, speed=speed, response_format="mp3")
        return r.content, "audio/mpeg"

STT_PROVIDERS = {"openai": OpenAISTT}; TTS_PROVIDERS = {"openai": OpenAITTS}
def build_stt(s):
    c = STT_PROVIDERS.get(s.stt_provider); return c(s) if c and s.openai_api_key else None
def build_tts(s):
    c = TTS_PROVIDERS.get(s.tts_provider); return c(s) if c and s.openai_api_key else None

def build_moderator(s):
    """Returns fn(text) -> 'ok' | 'flagged' | 'unavailable'. Policy for 'unavailable' is VOICE_MODERATION (see routes)."""
    def moderate(text):
        if not s.openai_api_key: return "unavailable"
        try:
            from openai import OpenAI
            r = OpenAI(api_key=s.openai_api_key, timeout=10, max_retries=0).moderations.create(model="omni-moderation-latest", input=text)
            return "flagged" if r.results[0].flagged else "ok"
        except Exception as e:
            log.warning("moderation unavailable: %s", type(e).__name__); return "unavailable"
    return moderate
