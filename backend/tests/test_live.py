"""Integration tests that need REAL credentials. Skipped unless RUN_LIVE_TESTS=1 and the keys are set.
Run: RUN_LIVE_TESTS=1 OPENAI_API_KEY=... pytest tests/test_live.py  (PowerShell: $env:RUN_LIVE_TESTS=1)"""
import os, pytest
from config import Settings
live = pytest.mark.skipif(os.getenv("RUN_LIVE_TESTS") != "1", reason="set RUN_LIVE_TESTS=1 and provider keys to run")

@live
@pytest.mark.skipif(not os.getenv("OPENAI_API_KEY"), reason="OPENAI_API_KEY not set")
def test_live_openai_roundtrip():
    from ai.providers import OpenAIProvider
    r = OpenAIProvider(Settings.from_env()).complete("Reply with one word.", [{"role": "user", "content": "Say: pong"}]); assert "pong" in r.text.lower()
@live
@pytest.mark.skipif(not os.getenv("GEMINI_API_KEY"), reason="GEMINI_API_KEY not set")
def test_live_gemini_roundtrip():
    from ai.providers import GeminiProvider
    r = GeminiProvider(Settings.from_env()).complete("Reply with one word.", [{"role": "user", "content": "Say: pong"}]); assert "pong" in r.text.lower()
@live
@pytest.mark.skipif(not os.getenv("OPENAI_API_KEY"), reason="OPENAI_API_KEY not set")
def test_live_embeddings_have_configured_dimension():
    from ai.embeddings import Embedder
    s = Settings.from_env(); v = Embedder(s).embed(["hello world"]); assert v and len(v[0]) == s.embed_dim
@live
@pytest.mark.skipif(not os.getenv("SUPABASE_URL"), reason="SUPABASE_URL not set")
def test_live_database_reachable():
    from repo import SupabaseRepo
    assert SupabaseRepo(Settings.from_env()).ping() is True
