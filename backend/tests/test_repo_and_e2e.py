import io, json, os, re, pytest
from tests.conftest import *
from tests.test_documents import pdf_bytes, up
from tests.fakes import FakeAI
from repo import SupabaseRepo
from errors import DatabaseError, NotFoundError

# ---------- SupabaseRepo with a mocked client (real Supabase is NOT TESTED here) ----------
class Res:
    def __init__(s, data=None, count=None): s.data, s.count = data, count
class Q:
    def __init__(s, h, name): s.h, s.name, s.calls = h, name, []
    def __getattr__(s, a): return lambda *x, **k: (s.calls.append((a, x, k)) or s)
    def execute(s): return s.h(s.name, s.calls)
class Client:
    def __init__(s, h): s.h = h
    def table(s, n): return Q(s.h, n)
    def rpc(s, n, p): q = Q(s.h, "rpc:" + n); q.calls.append(("params", (p,), {})); return q
def repo(h): return SupabaseRepo(Settings.for_testing(), client=Client(h))
class PgErr(Exception):
    def __init__(s, code, msg="secret detail"): super().__init__(msg); s.code = code

def test_repo_maps_missing_conversation_to_not_found():
    with pytest.raises(NotFoundError): repo(lambda n, c: Res([])).get_conversation(A, "x")
def test_repo_database_errors_are_wrapped_and_not_leaked():
    def boom(n, c): raise RuntimeError("password=hunter2 host=db.internal")
    with pytest.raises(DatabaseError) as e: repo(boom).list_documents(A, 5, 0)
    assert "hunter2" not in str(e.value)
def test_repo_rpc_conversation_not_found_maps_to_404():
    def h(n, c): raise PgErr("P0002")
    with pytest.raises(NotFoundError): repo(h).save_exchange(A, B, "teacher", "t", "q", "a", 1, 1, "p", "m", {})
def test_repo_ping():
    assert repo(lambda n, c: Res([])).ping() is True
    def down(n, c): raise RuntimeError("x")
    assert repo(down).ping() is False
def test_repo_pagination_has_more():
    rows = [{"id": str(i)} for i in range(4)]; r, more = repo(lambda n, c: Res(rows)).list_conversations(A, 3, 0); assert len(r) == 3 and more is True
def test_repo_queries_are_scoped_by_user():
    seen = []
    def h(n, c): seen.append((n, c)); return Res([{"id": "d", "storage_path": None}])
    repo(h).get_document(A, "d"); calls = seen[0][1]; assert ("eq", ("user_id", A), {}) in calls and ("eq", ("id", "d"), {}) in calls
def test_repo_idempotency_duplicate_returns_existing():
    state = {"n": 0}
    def h(n, c):
        if any(x[0] == "insert" for x in c): raise PgErr("23505")
        return Res([{"request_hash": "h", "status": "completed", "response": {}, "created_at": "2099-01-01T00:00:00+00:00"}])
    assert repo(h).idem_begin(A, "k", "e", "h")[0] == "exists"
def test_repo_vector_is_sent_as_string_and_scoped():
    cap = {}
    def h(n, c): cap["p"] = c[0][1][0]; return Res([])
    repo(h).match_chunks(A, [0.5, 0.25], "a | b", [B], 5, "m"); assert cap["p"]["p_embedding"] == "[0.500000,0.250000]" and cap["p"]["p_user_id"] == A

# ---------- API-level end-to-end (fake DB and AI; real routes, auth, validation, math sandbox, OCR/PDF parsing) ----------
def test_end_to_end_learning_flow(make_env):
    def ai(system, msgs, json_mode):
        last = msgs[-1]["content"]
        if "Create" in last and "multiple-choice" in last: return json.dumps({"title": "Photo quiz", "questions": [{"type": "mcq", "topic": "Plants", "question": "What absorbs light?", "options": ["Chlorophyll", "Soil", "Wind", "Rock"], "answer_index": 0, "explanation": "e"}]})
        if "Numbered sources" in last: return "Chlorophyll absorbs light [S1]."
        if "SymPy computation" in last: return json.dumps({"given": "g", "find": "f", "formula": "", "steps": [{"expression": "2x+5=15", "explanation": "a"}, {"expression": "2x=10", "explanation": "b"}, {"expression": "x=5", "explanation": "c"}], "final_answer": "x = 5", "verification": "ok", "follow_up_question": ""})
        if json_mode: return json.dumps({"overview": "o", "steps": [], "missing_steps_notes": "", "alternative_methods": [], "corrections": []})
        return "Here is your answer."
    e = make_env(ai=FakeAI(ai)); c = e.c
    assert c.get("/v1/profile", headers=H()).status_code == 200
    assert c.patch("/v1/profile", json={"full_name": "Asha", "language": "mr"}, headers=H()).status_code == 200
    t = c.post("/v1/teacher", json={"message": "What is photosynthesis?"}, headers=H()).json["data"]; assert "Reply in Marathi" in e.ai.calls[-1]["system"]
    c.post("/v1/teacher", json={"message": "Give an example", "conversation_id": t["conversation_id"]}, headers=H())
    m = c.post("/v1/math", json={"message": "Solve 2x+5=15", "operation": "solve", "expression": "2x+5=15"}, headers=H()).json["data"]
    assert m["solution"]["final_answer_check"]["status"] == "VERIFIED" and m["summary"]["INCORRECT"] == 0
    x = c.post("/v1/explain-steps", json={"steps": ["2x+5=15", "2x=10", "x=5"]}, headers=H()).json["data"]; assert not x["has_errors"]
    d = up(e, "bio.pdf", pdf_bytes("Chlorophyll absorbs light in plants")).json["data"]
    a = c.post("/v1/documents/ask", json={"question": "What absorbs light?", "doc_ids": [d["id"]]}, headers=H()).json["data"]; assert a["grounded"] and a["sources"][0]["page"] == 1
    q = c.post("/v1/quizzes", json={"doc_id": d["id"], "topic": "plants"}, headers=H()).json["data"]
    r = c.post(f"/v1/quizzes/{q['id']}/submit", json={"answers": {"q1": 0}}, headers=H()).json["data"]; assert r["percent"] == 100
    cd = c.post("/v1/tools/coding", json={"message": "explain", "task": "explain", "code": "print(1)"}, headers=H()).json["data"]; assert cd["answer"]
    assert c.post("/v1/translate", json={"text": "Hello", "target_language": "Hindi"}, headers=H()).status_code == 200
    convs = c.get("/v1/conversations", headers=H()).json["data"]["conversations"]; assert len(convs) >= 5
    assert c.post("/v1/saved", json={"title": "t", "content": "c"}, headers=H()).status_code == 201
    assert c.get("/v1/usage", headers=H()).json["data"]["totals"]["requests"] >= 5
    assert c.get("/v1/account/export", headers=H()).status_code == 200
    assert c.get("/v1/conversations", headers=H(B)).json["data"]["conversations"] == [] and c.get("/v1/documents", headers=H(B)).json["data"]["documents"] == []
    assert c.delete("/v1/account", json={"confirm": "DELETE"}, headers=H()).status_code == 200

# ---------- contract: docs list exactly the real routes ----------
def test_api_docs_match_routes(env):
    doc = open(os.path.join(os.path.dirname(__file__), "..", "..", "docs", "API.md"), encoding="utf-8").read()
    documented = set(re.findall(r"\| (GET|POST|PATCH|DELETE) \| `([^`]+)`", doc))
    real = {(m, r.rule) for r in env.app.url_map.iter_rules() if r.rule.startswith(("/v1", "/health")) for m in r.methods if m in ("GET", "POST", "PATCH", "DELETE")}
    assert documented == real
def test_every_v1_route_except_public_ones_requires_auth(env):
    public, signed = {"/v1/health/ready", "/v1/plans"}, {"/v1/webhooks/stripe", "/v1/webhooks/razorpay"}
    for r in env.app.url_map.iter_rules():
        if r.rule in signed:   # webhooks have no login: they must refuse anything without a valid provider signature
            assert env.c.post(r.rule, data=b"{}").status_code in (400, 503); continue
        if not r.rule.startswith("/v1") or r.rule in public: continue
        for m in r.methods & {"GET", "POST", "PATCH", "DELETE"}:
            path = re.sub(r"<[^>]+>", "11111111-1111-4111-8111-111111111111", r.rule)
            assert env.c.open(path, method=m).status_code == 401, (m, r.rule)
def test_no_hardcoded_secrets_in_source():
    root = os.path.join(os.path.dirname(__file__), "..", "..")
    pats = [re.compile(p) for p in (r"sk-[A-Za-z0-9]{20,}", r"AIza[0-9A-Za-z_\-]{30,}", r"eyJ[A-Za-z0-9_\-]{30,}\.[A-Za-z0-9_\-]{30,}\.", r"service_role['\"]?\s*[:=]\s*['\"]ey")]
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in ("node_modules", "dist", ".git", "__pycache__", ".venv")]
        for f in files:
            if f.endswith((".py", ".ts", ".tsx", ".json", ".md", ".sql", ".example", ".yml", ".sh", ".ps1")) and f != "package-lock.json":
                t = open(os.path.join(d, f), encoding="utf-8", errors="ignore").read()
                for p in pats: assert not p.search(t), (f, p.pattern)
