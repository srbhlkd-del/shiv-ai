import pytest
from config import Settings
from ai.providers import *
from ai import providers as P

S = Settings.for_testing()
class E(Exception):
    def __init__(self, status=None, msg=""): super().__init__(msg); self.status_code = status
class Fake(Provider):
    def __init__(self, name, script): super().__init__(S); self.name, self.script, self.n = name, list(script), 0
    model = "m"
    def configured(self): return True
    def _call(self, sy, m, j, model=None):
        self.n += 1; x = self.script.pop(0) if self.script else "ok"
        if isinstance(x, Exception): raise x
        return x, 3, 4
def eng(*ps, **kw): return AIEngine(S, list(ps), sleep=lambda s: None)

def test_success(): assert eng(Fake("a", ["hi"])).complete("s", []).text == "hi"
def test_transient_retry_then_success():
    a = Fake("a", [E(503), E(429), "ok"]); assert eng(a).complete("s", []).text == "ok" and a.n == 3
def test_retries_are_bounded():
    a = Fake("a", [E(503)] * 10)
    with pytest.raises(AllProvidersFailed): eng(a).complete("s", [])
    assert a.n == S.ai_max_retries + 1
def test_invalid_key_not_retried_and_falls_back():
    a, b = Fake("a", [E(401)]), Fake("b", ["from b"]); assert eng(a, b).complete("s", []).text == "from b" and a.n == 1
def test_quota_not_retried():
    a, b = Fake("a", [E(429, "insufficient_quota")]), Fake("b", ["b"]); assert eng(a, b).complete("s", []).provider == "b" and a.n == 1
def test_timeout_retried_then_fallback():
    class Timeout(Exception): pass
    a, b = Fake("a", [Timeout()] * 5), Fake("b", ["b"]); r = eng(a, b).complete("s", []); assert r.text == "b" and a.n == 3
def test_empty_response_falls_back():
    a, b = Fake("a", ["   "]), Fake("b", ["b"]); assert eng(a, b).complete("s", []).text == "b" and a.n == 1
def test_both_down_reports_categories():
    with pytest.raises(AllProvidersFailed) as x: eng(Fake("a", [E(401)]), Fake("b", [E(500)] * 9)).complete("s", [])
    assert {e.category for e in x.value.errors} == {"auth", "service"}
def test_no_providers_configured():
    with pytest.raises(AllProvidersFailed): AIEngine(Settings.for_testing(openai_api_key="", gemini_api_key="")).complete("s", [])
def test_gemini_bad_key_is_auth():
    assert classify(E(400, "API key not valid. Please pass a valid API key.")) == "auth"
@pytest.mark.parametrize("status,cat", [(401, "auth"), (403, "auth"), (402, "quota"), (404, "config"), (400, "invalid_request"), (408, "timeout"), (500, "service"), (None, "unknown")])
def test_classify(status, cat): assert classify(E(status)) == cat
def test_health_and_circuit():
    a = Fake("a", [E(500)] * 30); e = eng(a)
    for _ in range(3):
        with pytest.raises(AllProvidersFailed): e.complete("s", [])
    h = e.health_report()["a"]; assert h["failed"] >= 3 and h["available"] is False and h["last_error"] == "service"
def test_error_text_never_leaks():
    class Leaky(Fake):
        def _call(self, *a): raise RuntimeError("secret sk-abc123")
    with pytest.raises(AllProvidersFailed) as x: eng(Leaky("a", [])).complete("s", [])
    assert "sk-abc" not in repr(x.value.errors[0].__dict__) and "sk-abc" not in str(x.value)
def test_openai_provider_success(monkeypatch):
    import openai
    class R:
        class _C: message = type("m", (), {"content": "hello"}); finish_reason = "stop"
        choices = [_C()]; usage = type("u", (), {"prompt_tokens": 5, "completion_tokens": 6})()
    class Cl:
        def __init__(s, **k): s.chat = type("c", (), {"completions": type("x", (), {"create": staticmethod(lambda **kw: R())})()})()
    monkeypatch.setattr(openai, "OpenAI", Cl)
    r = P.OpenAIProvider(S).complete("s", [{"role": "user", "content": "q"}]); assert r.text == "hello" and r.total_tokens == 11
def test_gemini_provider_success(monkeypatch):
    from google import genai
    class Cl:
        def __init__(s, **k): s.models = type("m", (), {"generate_content": staticmethod(lambda **kw: type("r", (), {"text": "gem", "usage_metadata": type("u", (), {"prompt_token_count": 2, "candidates_token_count": 3})()})())})()
    monkeypatch.setattr(genai, "Client", Cl)
    r = P.GeminiProvider(S).complete("s", [{"role": "user", "content": "q"}]); assert r.text == "gem" and r.total_tokens == 5
