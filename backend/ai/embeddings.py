"""Embeddings for document search. Vectors from different models are NOT comparable, so each document stores the model
name and search only uses vectors when the model matches; otherwise it falls back to keyword search."""
import logging
from logsetup import log_event
log = logging.getLogger("shiv.embed")

class Embedder:
    def __init__(self, settings, fn=None):
        self.s, self._fn = settings, fn
        self.provider = next((p for p in settings.provider_priority if settings.provider_keys.get(p)), None)
    @property
    def model(self):
        if not self.provider: return None
        return f"{self.provider}:" + (self.s.openai_embed_model if self.provider == "openai" else self.s.gemini_embed_model) + f":{self.s.embed_dim}"
    def available(self): return self.provider is not None
    def _openai(self, texts):
        from openai import OpenAI
        r = OpenAI(api_key=self.s.openai_api_key, timeout=self.s.ai_timeout, max_retries=1).embeddings.create(
            model=self.s.openai_embed_model, input=texts, dimensions=self.s.embed_dim)
        return [d.embedding for d in r.data]
    def _gemini(self, texts):
        from google import genai
        from google.genai import types
        r = genai.Client(api_key=self.s.gemini_api_key).models.embed_content(
            model=self.s.gemini_embed_model, contents=texts, config=types.EmbedContentConfig(output_dimensionality=self.s.embed_dim))
        return [e.values for e in r.embeddings]
    def embed(self, texts, batch=64):
        """Returns a list of vectors, or None if embeddings are unavailable/failed (callers fall back to keyword search)."""
        if not self.available() or not texts: return None
        fn = self._fn or (self._openai if self.provider == "openai" else self._gemini)
        out = []
        try:
            for i in range(0, len(texts), batch):
                part = fn([t[:6000] for t in texts[i:i + batch]])
                if len(part) != len(texts[i:i + batch]) or any(len(v) != self.s.embed_dim for v in part): return None
                out.extend(part)
        except Exception as e:
            log_event(log, "embed_failed", logging.WARNING, provider=self.provider, error=type(e).__name__); return None
        return out
