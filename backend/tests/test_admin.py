import json, re, pytest
from tests.conftest import *
from tests.fakes import FakeAI, FakeRepo
from routes.admin_routes import PERMISSIONS
from ai.providers import AIEngine, Provider, AllProvidersFailed
from config import Settings

SUP, ADM, SUPER, U2 = "55555555-5555-4555-8555-555555555555", C, "66666666-6666-4666-8666-666666666666", "77777777-7777-4777-8777-777777777777"
X = "99999999-9999-4999-8999-999999999999"   # a valid id that does not exist
def staffenv(make_env=Env, **kw):
    e = make_env(**kw); e.repo.add_user(SUP, role="support", email="sup@x.test"); e.repo.add_user(SUPER, role="super_admin", email="root@x.test"); e.repo.add_user(U2, email="u2@x.test", name="Uma"); return e
def call(e, m, path, who=None, body=None):
    return getattr(e.c, m)(path, headers=H(who) if who else {}, **({"json": body} if body is not None else {}))
def code(r): return r.json["error"]["code"]

# ------------------------------------------------------------------ role matrix
STAFF, ADMINS, SUPERS = {SUP, ADM, SUPER}, {ADM, SUPER}, {SUPER}
MATRIX = [  # method, path, body, who may call
 ("get", "/v1/admin/me", None, STAFF), ("get", "/v1/admin/overview", None, ADMINS), ("get", "/v1/admin/providers/health", None, ADMINS),
 ("get", "/v1/admin/users", None, STAFF), ("get", f"/v1/admin/users/{A}", None, STAFF),
 ("patch", f"/v1/admin/users/{A}/suspension", {"suspended": False}, ADMINS), ("patch", f"/v1/admin/users/{A}/role", {"role": "user"}, SUPERS),
 ("get", "/v1/admin/support", None, STAFF), ("get", f"/v1/admin/support/{X}", None, STAFF), ("post", f"/v1/admin/support/{X}/reply", {"message": "hi"}, STAFF), ("patch", f"/v1/admin/support/{X}", {"status": "closed"}, STAFF),
 ("get", "/v1/admin/feedback", None, STAFF), ("patch", f"/v1/admin/feedback/{X}", {"status": "reviewed"}, STAFF),
 ("get", "/v1/admin/announcements", None, STAFF), ("post", "/v1/admin/announcements", {"title": "t", "body": "b"}, ADMINS), ("patch", f"/v1/admin/announcements/{X}", {"title": "t"}, ADMINS), ("delete", f"/v1/admin/announcements/{X}", None, ADMINS),
 ("get", "/v1/admin/audit", None, ADMINS), ("get", "/v1/admin/settings", None, ADMINS), ("put", "/v1/admin/settings/maintenance_mode", {"value": False}, SUPERS), ("delete", "/v1/admin/settings/maintenance_mode", None, SUPERS),
 ("get", "/v1/admin/languages", None, ADMINS), ("patch", "/v1/admin/languages/ta", {"enabled": True}, SUPERS), ("get", "/v1/admin/subscriptions", None, ADMINS),
 ("get", "/v1/admin/billing/overview", None, ADMINS), ("get", "/v1/admin/billing/plans", None, ADMINS), ("patch", "/v1/admin/billing/plans/pro", {"name": "Pro"}, SUPERS),
 ("post", "/v1/admin/billing/prices", {"plan": "pro", "interval": "month", "currency": "INR", "amount_minor": 49900, "provider": "razorpay"}, SUPERS), ("delete", f"/v1/admin/billing/prices/{X}", None, SUPERS),
 ("get", "/v1/admin/billing/payments", None, ADMINS), ("get", "/v1/admin/billing/webhooks", None, ADMINS), ("get", f"/v1/admin/users/{A}/billing", None, ADMINS),
 ("post", f"/v1/admin/subscriptions/{A}/grant", {"plan": "pro", "days": 30}, SUPERS), ("delete", f"/v1/admin/subscriptions/{A}/grant", None, SUPERS), ("post", f"/v1/admin/subscriptions/{A}/cancel", None, SUPERS),
]
@pytest.mark.parametrize("m,path,body,allowed", MATRIX)
def test_role_matrix(m, path, body, allowed):
    e = staffenv()
    assert call(e, m, path, None, body).status_code == 401, "anonymous"
    for who, name in ((A, "user"), (SUP, "support"), (ADM, "admin"), (SUPER, "super_admin")):
        s = call(e, m, path, who, body).status_code
        if who in allowed: assert s not in (401, 403), (name, s)
        else: assert s == 403, (name, s)
def test_matrix_covers_every_admin_route():
    e = staffenv(); real = {(m.lower(), re.sub(r"<[^>]+>", "X", r.rule)) for r in e.app.url_map.iter_rules() if r.rule.startswith("/v1/admin") for m in r.methods if m in ("GET", "POST", "PATCH", "PUT", "DELETE")}
    covered = {(m, re.sub(r"/[0-9a-f-]{36}", "/X", re.sub(r"/settings/[a-z_.]+", "/settings/X", re.sub(r"/billing/plans/[a-z]+", "/billing/plans/X", re.sub(r"/languages/[a-z]+", "/languages/X", p))))) for m, p, _, _ in MATRIX}
    assert real == covered
def test_no_admin_route_exposes_user_content():
    e = staffenv(); assert not [r.rule for r in e.app.url_map.iter_rules() if r.rule.startswith("/v1/admin") and re.search(r"messages|conversations|documents|chunks", r.rule)]
def test_me_lists_permissions_from_server():
    e = staffenv()
    for who, role in ((SUP, "support"), (ADM, "admin"), (SUPER, "super_admin")):
        d = call(e, "get", "/v1/admin/me", who).json["data"]; assert d["role"] == role and d["permissions"] == PERMISSIONS[role]
    assert "roles.manage" not in PERMISSIONS["admin"] and "users.suspend" not in PERMISSIONS["support"] and "settings.write" in PERMISSIONS["super_admin"]
def test_suspended_staff_loses_access():
    e = staffenv(); e.repo.profiles[ADM]["is_suspended"] = True; assert call(e, "get", "/v1/admin/me", ADM).status_code == 403
def test_staff_role_cannot_be_forged_in_token():
    e = staffenv(); assert call(e, "get", "/v1/admin/overview", A).status_code == 403
    assert e.c.get("/v1/admin/overview", headers=H(A, role="admin", app_metadata={"role": "super_admin"}, user_metadata={"role": "admin"})).status_code == 403

# ------------------------------------------------------------------ analytics and users
def test_overview_has_real_billing_numbers_and_validates_range():
    e = staffenv(); e.c.post("/v1/teacher", json={"message": "q"}, headers=H(A))
    d = call(e, "get", "/v1/admin/overview?days=7", ADM).json["data"]
    assert d["users"]["total"] == 6 and d["usage"]["requests"] == 1 and d["billing"]["subscribers"]["active_total"] == 0 and d["billing"]["revenue_by_currency"] == []
    assert call(e, "get", "/v1/admin/overview?days=0", ADM).status_code == 422 and call(e, "get", "/v1/admin/overview?days=999", ADM).status_code == 422
def test_user_search_and_filters_and_detail():
    e = staffenv(); r = call(e, "get", "/v1/admin/users?q=uma", SUP).json; assert r["data"]["total"] == 1 and r["data"]["users"][0]["email"] == "u2@x.test"
    assert call(e, "get", "/v1/admin/users?role=support", SUP).json["data"]["total"] == 1 and call(e, "get", "/v1/admin/users?suspended=true", SUP).json["data"]["total"] == 0
    assert call(e, "get", "/v1/admin/users?suspended=maybe", SUP).status_code == 422 and call(e, "get", "/v1/admin/users?role=root", SUP).status_code == 422 and call(e, "get", "/v1/admin/users?limit=500", SUP).status_code == 422
    e.c.post("/v1/teacher", json={"message": "private homework question"}, headers=H(U2)); d = call(e, "get", f"/v1/admin/users/{U2}", SUP)
    assert d.status_code == 200 and "private homework" not in d.get_data(as_text=True) and d.json["data"]["counts"]["conversations"] == 1 and call(e, "get", f"/v1/admin/users/{X}", SUP).status_code == 404
    assert call(e, "get", "/v1/admin/users/not-a-uuid", SUP).status_code == 404
def test_support_cannot_suspend_or_change_roles():
    e = staffenv(); assert call(e, "patch", f"/v1/admin/users/{A}/suspension", SUP, {"suspended": True}).status_code == 403 and not e.repo.profiles[A]["is_suspended"]
    assert call(e, "patch", f"/v1/admin/users/{A}/role", ADM, {"role": "admin"}).status_code == 403 and e.repo.profiles[A]["role"] == "user"
def test_super_admin_role_changes_follow_rank_rules():
    e = staffenv(); D = "88888888-8888-4888-8888-888888888888"; e.repo.add_user(D, role="super_admin")
    assert call(e, "patch", f"/v1/admin/users/{SUPER}/role", SUPER, {"role": "user"}).status_code == 403          # cannot change yourself
    assert call(e, "patch", f"/v1/admin/users/{D}/role", SUPER, {"role": "admin"}).status_code == 200              # two super admins: demotion allowed
    assert call(e, "patch", f"/v1/admin/users/{SUPER}/role", D, {"role": "admin"}).status_code == 403              # D is no longer a super admin
def test_last_super_admin_guard_holds_even_in_odd_states():
    e = staffenv(); D = "88888888-8888-4888-8888-888888888888"; e.repo.add_user(D, role="super_admin")
    e.repo.count_role = lambda r: 1          # simulate a stale count: the guard must still refuse
    r = call(e, "patch", f"/v1/admin/users/{D}/role", SUPER, {"role": "admin"}); assert r.status_code == 409 and code(r) == "last_super_admin" and e.repo.profiles[D]["role"] == "super_admin"

# ------------------------------------------------------------------ support
def test_support_full_flow_and_privacy():
    e = staffenv(); r = e.c.post("/v1/support", json={"subject": "Upload fails", "message": "My PDF will not upload"}, headers=H(A)); rid = r.json["data"]["id"]; assert r.status_code == 201
    assert e.c.get(f"/v1/support/{rid}", headers=H(B)).status_code == 404 and e.c.post(f"/v1/support/{rid}/reply", json={"message": "x"}, headers=H(B)).status_code == 404
    assert [x["id"] for x in e.c.get("/v1/support", headers=H(A)).json["data"]["requests"]] == [rid] and e.c.get("/v1/support", headers=H(B)).json["data"]["requests"] == []
    lst = call(e, "get", "/v1/admin/support?status=open", SUP).json["data"]["requests"]; assert lst[0]["id"] == rid
    assert call(e, "post", f"/v1/admin/support/{rid}/reply", SUP, {"message": "Please try a smaller file"}).status_code == 201
    d = call(e, "get", f"/v1/admin/support/{rid}", SUP).json["data"]; assert d["status"] == "in_progress" and d["assigned_to"] == SUP and [m["is_staff"] for m in d["messages"]] == [False, True]
    assert [m["is_staff"] for m in e.c.get(f"/v1/support/{rid}", headers=H(A)).json["data"]["messages"]] == [False, True]
    assert e.c.post(f"/v1/support/{rid}/reply", json={"message": "thanks, works"}, headers=H(A)).status_code == 201
    assert call(e, "patch", f"/v1/admin/support/{rid}", SUP, {"status": "resolved", "priority": "low"}).status_code == 200 and e.repo.audit[-1]["action"] == "support_updated"
    e.c.post(f"/v1/support/{rid}/reply", json={"message": "still broken"}, headers=H(A)); assert e.repo.support[rid]["status"] == "open"
    call(e, "patch", f"/v1/admin/support/{rid}", SUP, {"status": "closed"})
    assert e.c.post(f"/v1/support/{rid}/reply", json={"message": "hello?"}, headers=H(A)).status_code == 409 and call(e, "post", f"/v1/admin/support/{rid}/reply", SUP, {"message": "x"}).status_code == 409
def test_support_validation_and_limits():
    e = staffenv()
    for b in ({}, {"subject": "ab", "message": "x"}, {"subject": "fine", "message": ""}, {"subject": "fine", "message": "x" * 5001}, {"subject": "fine", "message": "x", "status": "closed"}): assert e.c.post("/v1/support", json=b, headers=H(A)).status_code == 422
    for i in range(5): assert e.c.post("/v1/support", json={"subject": f"Issue {i}", "message": "m"}, headers=H(A)).status_code == 201
    assert code(e.c.post("/v1/support", json={"subject": "One more", "message": "m"}, headers=H(A))) == "too_many_open_requests" and e.c.post("/v1/support", json={"subject": "Mine", "message": "m"}, headers=H(B)).status_code == 201
def test_support_assignment_rules():
    e = staffenv(); rid = e.c.post("/v1/support", json={"subject": "Help me", "message": "m"}, headers=H(A)).json["data"]["id"]
    assert call(e, "patch", f"/v1/admin/support/{rid}", SUP, {"assigned_to": A}).status_code == 422 and call(e, "patch", f"/v1/admin/support/{rid}", SUP, {"assigned_to": X}).status_code == 422
    assert call(e, "patch", f"/v1/admin/support/{rid}", SUP, {"assigned_to": ADM}).status_code == 200 and call(e, "patch", f"/v1/admin/support/{rid}", SUP, {}).status_code == 422 and call(e, "patch", f"/v1/admin/support/{rid}", SUP, {"status": "weird"}).status_code == 422
def test_user_cannot_list_all_support_requests():
    e = staffenv(); e.c.post("/v1/support", json={"subject": "Secret", "message": "m"}, headers=H(A)); assert e.c.get("/v1/admin/support", headers=H(B)).status_code == 403

# ------------------------------------------------------------------ feedback
def test_feedback_flow():
    e = staffenv()
    for b in ({}, {"kind": "bug"}, {"kind": "rating", "rating": 9}, {"kind": "rating", "rating": 0}, {"kind": "praise", "message": "x"}, {"kind": "bug", "message": "   "}, {"kind": "bug", "message": "x" * 3001}): assert e.c.post("/v1/feedback", json=b, headers=H(A)).status_code == 422, b
    assert e.c.post("/v1/feedback", json={"kind": "rating", "rating": 5, "page": "/app"}, headers=H(A)).status_code == 201 and e.c.post("/v1/feedback", json={"kind": "bug", "message": "Chart is broken"}, headers=H(B)).status_code == 201
    assert e.c.get("/v1/admin/feedback", headers=H(A)).status_code == 403
    assert len(call(e, "get", "/v1/admin/feedback", SUP).json["data"]["feedback"]) == 2 and len(call(e, "get", "/v1/admin/feedback?kind=bug", SUP).json["data"]["feedback"]) == 1 and call(e, "get", "/v1/admin/feedback?kind=zzz", SUP).status_code == 422
    fid = call(e, "get", "/v1/admin/feedback?kind=bug", SUP).json["data"]["feedback"][0]["id"]
    assert call(e, "patch", f"/v1/admin/feedback/{fid}", SUP, {"status": "reviewed"}).status_code == 200 and len(call(e, "get", "/v1/admin/feedback?status=new", SUP).json["data"]["feedback"]) == 1
    assert call(e, "patch", f"/v1/admin/feedback/{fid}", SUP, {"status": "deleted"}).status_code == 422

# ------------------------------------------------------------------ announcements
def test_announcements_visibility_and_audit():
    e = staffenv(); mk = lambda **b: call(e, "post", "/v1/admin/announcements", ADM, {"title": "T", "body": "B", **b})
    live = mk(title="Live").json["data"]; mk(title="Off", active=False); mk(title="Future", starts_at="2999-01-01T00:00:00+00:00"); mk(title="Expired", starts_at="2000-01-01T00:00:00+00:00", ends_at="2000-01-02T00:00:00+00:00", active=True)
    assert [a["title"] for a in e.c.get("/v1/announcements", headers=H(A)).json["data"]["announcements"]] == ["Live"] and e.c.get("/v1/announcements").status_code == 401
    assert len(call(e, "get", "/v1/admin/announcements", SUP).json["data"]["announcements"]) == 4
    assert call(e, "post", "/v1/admin/announcements", SUP, {"title": "x", "body": "y"}).status_code == 403
    assert mk(starts_at="2030-01-02T00:00:00+00:00", ends_at="2030-01-01T00:00:00+00:00").status_code == 422 and mk(level="scary").status_code == 422 and mk(title="").status_code == 422 and call(e, "post", "/v1/admin/announcements", ADM, {"title": "t", "body": "b", "html": "<script>"}).status_code == 422
    assert call(e, "patch", f"/v1/admin/announcements/{live['id']}", ADM, {"active": False}).status_code == 200 and e.c.get("/v1/announcements", headers=H(A)).json["data"]["announcements"] == []
    assert call(e, "patch", f"/v1/admin/announcements/{live['id']}", ADM, {}).status_code == 422 and call(e, "delete", f"/v1/admin/announcements/{live['id']}", ADM).status_code == 200 and call(e, "delete", f"/v1/admin/announcements/{live['id']}", ADM).status_code == 404
    assert [a["action"] for a in e.repo.audit if a["action"].startswith("announcement")][:2] == ["announcement_created", "announcement_created"] and "announcement_deleted" in [a["action"] for a in e.repo.audit]

# ------------------------------------------------------------------ settings: they really change behaviour
def put(e, key, value, who=SUPER): return call(e, "put", f"/v1/admin/settings/{key}", who, {"value": value})
def test_settings_read_vs_write_and_audit():
    e = staffenv(); s = call(e, "get", "/v1/admin/settings", ADM).json["data"]; assert s["editable"] is False and {x["key"] for x in s["settings"]} >= {"maintenance_mode", "free_daily_requests", "ai.provider_priority"}
    assert call(e, "get", "/v1/admin/settings", SUPER).json["data"]["editable"] is True and put(e, "free_daily_requests", 7, ADM).status_code == 403
    assert put(e, "free_daily_requests", 7).status_code == 200 and e.repo.settings["free_daily_requests"] == 7
    a = e.repo.audit[-1]; assert a["action"] == "setting_changed" and a["details"] == {"key": "free_daily_requests", "old": e.settings.free_daily_requests, "new": 7}
    assert [x for x in call(e, "get", "/v1/admin/settings", SUPER).json["data"]["settings"] if x["key"] == "free_daily_requests"][0]["overridden"] is True
    assert call(e, "delete", "/v1/admin/settings/free_daily_requests", SUPER).status_code == 200 and "free_daily_requests" not in e.repo.settings and e.repo.audit[-1]["action"] == "setting_reset"
@pytest.mark.parametrize("key,bad", [("maintenance_mode", "yes"), ("maintenance_mode", 1), ("free_daily_requests", 0), ("free_daily_requests", 10**6), ("free_daily_requests", "50"), ("free_daily_requests", True), ("free_daily_requests", 2.5),
    ("ai.provider_priority", []), ("ai.provider_priority", ["claude"]), ("ai.provider_priority", ["openai", "openai"]), ("ai.provider_priority", "openai"), ("ai.openai_model", "bad model; rm -rf"), ("ai.openai_model", ""), ("ai.gemini_model", "x" * 200),
    ("languages.disabled", ["en"]), ("languages.disabled", ["klingon"]), ("languages.disabled", "ta"), ("voice.stt_enabled", "no"), ("voice.moderation_mode", "whenever")])
def test_setting_values_are_validated(key, bad):
    e = staffenv(); r = put(e, key, bad); assert r.status_code == 422 and key not in e.repo.settings
def test_unknown_setting_rejected():
    e = staffenv(); assert put(e, "debug", True).status_code == 404 and put(e, "../../etc", True).status_code == 404 and call(e, "delete", "/v1/admin/settings/nope", SUPER).status_code == 404
    assert call(e, "put", "/v1/admin/settings/maintenance_mode", SUPER, {"val": 1}).status_code == 422
def test_maintenance_mode_blocks_users_but_not_admins():
    e = staffenv(); put(e, "maintenance_mode", True)
    r = e.c.post("/v1/teacher", json={"message": "hi"}, headers=H(A)); assert r.status_code == 503 and code(r) == "maintenance" and not e.ai.calls
    assert e.c.post("/v1/teacher", json={"message": "hi"}, headers=H(ADM)).status_code == 200 and e.c.get("/v1/profile", headers=H(A)).status_code == 200
    import io; assert e.c.post("/v1/documents", data={"file": (io.BytesIO(b"hello there friend"), "a.txt")}, content_type="multipart/form-data", headers=H(A)).status_code == 503
    put(e, "maintenance_mode", False); assert e.c.post("/v1/teacher", json={"message": "hi"}, headers=H(A)).status_code == 200
def test_daily_limit_setting_takes_effect():
    e = staffenv(); put(e, "free_daily_requests", 1); assert e.c.post("/v1/teacher", json={"message": "a"}, headers=H(A)).status_code == 200 and code(e.c.post("/v1/teacher", json={"message": "b"}, headers=H(A))) == "daily_limit_reached"
    assert e.c.post("/v1/teacher", json={"message": "b"}, headers=H(ADM)).status_code == 200
def test_ai_priority_and_models_reach_the_engine():
    ai = FakeAI(); e = staffenv(ai=ai); put(e, "ai.provider_priority", ["gemini", "openai"]); put(e, "ai.gemini_model", "gemini-2.5-pro"); e.c.post("/v1/teacher", json={"message": "hi"}, headers=H(A))
    assert ai.applied == (["gemini", "openai"], {"openai": e.settings.openai_model, "gemini": "gemini-2.5-pro"})
    assert call(e, "get", "/v1/admin/providers/health", ADM).json["data"]["models"]["gemini"] == "gemini-2.5-pro"
class P(Provider):
    def __init__(s, name, log): super().__init__(Settings.for_testing()); s.name, s.log = name, log
    default_model = "base"
    def configured(s): return True
    def _call(s, sy, m, j, model=None): s.log.append((s.name, model or s.model)); return "ok from " + s.name, 1, 1
def test_engine_honours_runtime_priority_disable_and_model():
    log = []; eng = AIEngine(Settings.for_testing(), [P("openai", log), P("gemini", log)], sleep=lambda x: None)
    eng.apply_runtime(["gemini", "openai"], {"gemini": "g-big"}); assert eng.complete("s", []).text == "ok from gemini" and log[-1] == ("gemini", "g-big")
    eng.apply_runtime(["openai"], {}); assert eng.complete("s", []).text == "ok from openai" and eng.health_report()["gemini"]["enabled"] is False and eng.health_report()["openai"]["enabled"] is True
    only = AIEngine(Settings.for_testing(), [P("openai", log)], sleep=lambda x: None); only.apply_runtime(["gemini"], {})
    with pytest.raises(AllProvidersFailed): only.complete("s", [])
def test_voice_switches_and_moderation_mode_are_live():
    import io
    class STT:
        def transcribe(self, *a): return "hello"
    class TTS:
        def synthesize(self, *a): return b"ID3x", "audio/mpeg"
    e = staffenv(); sv = e.app.extensions["shiv"]; sv.voice_stt, sv.voice_tts, sv.moderator = STT(), TTS(), (lambda t: "unavailable")
    up = lambda: e.c.post("/v1/voice/transcribe", data={"audio": (io.BytesIO(b"\x1a\x45\xdf\xa3" + b"\0" * 40), "a.webm")}, content_type="multipart/form-data", headers=H(A))
    put(e, "voice.moderation_mode", "fail_open"); assert up().status_code == 200
    put(e, "voice.moderation_mode", "fail_closed"); assert code(up()) == "moderation_unavailable"
    put(e, "voice.moderation_mode", "off"); assert up().status_code == 200
    put(e, "voice.stt_enabled", False); assert code(up()) == "voice_disabled" and e.c.get("/v1/voice/config", headers=H(A)).json["data"]["server_stt"] is False
    put(e, "voice.tts_enabled", False); assert code(e.c.post("/v1/voice/speak", json={"text": "hi"}, headers=H(A))) == "voice_disabled"
def test_language_management():
    e = staffenv(); assert call(e, "get", "/v1/admin/languages", ADM).json["data"]["languages"][0]["code"] == "en" and all("whisper" not in l for l in call(e, "get", "/v1/admin/languages", ADM).json["data"]["languages"])
    assert call(e, "patch", "/v1/admin/languages/en", SUPER, {"enabled": False}).status_code == 403 and call(e, "patch", "/v1/admin/languages/xx", SUPER, {"enabled": False}).status_code == 404 and call(e, "patch", "/v1/admin/languages/ta", ADM, {"enabled": False}).status_code == 403
    assert call(e, "patch", "/v1/admin/languages/ta", SUPER, {"enabled": False}).status_code == 200 and e.repo.settings["languages.disabled"] == ["ta"]
    r = e.c.post("/v1/teacher", json={"message": "hi", "language": "Tamil"}, headers=H(A)); assert r.status_code == 422 and "disabled" in json.dumps(r.json)
    assert e.c.post("/v1/teacher", json={"message": "hi", "language": "Hindi"}, headers=H(A)).status_code == 200 and e.c.post("/v1/translate", json={"text": "x", "target_language": "ta"}, headers=H(A)).status_code == 422
    assert "ta" not in [l["code"] for l in e.c.get("/v1/languages", headers=H(A)).json["data"]["languages"]] and e.c.patch("/v1/profile", json={"language": "ta"}, headers=H(A)).status_code == 422
    assert [l for l in call(e, "get", "/v1/admin/languages", ADM).json["data"]["languages"] if l["code"] == "ta"][0]["enabled"] is False
    call(e, "patch", "/v1/admin/languages/ta", SUPER, {"enabled": True}); assert e.repo.settings["languages.disabled"] == [] and e.c.post("/v1/teacher", json={"message": "hi", "language": "Tamil"}, headers=H(A)).status_code == 200
def test_disabled_language_in_old_profile_falls_back_to_auto():
    e = staffenv(); e.repo.profiles[A]["language"] = "ta"; put(e, "languages.disabled", ["ta"]); e.c.post("/v1/teacher", json={"message": "hi"}, headers=H(A)); assert "same language the student wrote in" in e.ai.calls[-1]["system"]
def test_settings_survive_restart_and_db_outage():
    e = staffenv(); put(e, "free_daily_requests", 3)
    e2 = Env(repo=e.repo); assert e2.app.extensions["shiv"].runtime.get("free_daily_requests") == 3
    e3 = Env(); e3.repo.fail.add("get_settings"); assert e3.c.post("/v1/teacher", json={"message": "hi"}, headers=H(A)).status_code == 200     # falls back to .env defaults, no crash
def test_invalid_stored_setting_is_ignored():
    e = Env(); e.repo.settings["free_daily_requests"] = "garbage"; e.repo.settings["maintenance_mode"] = "nope"; assert e.c.post("/v1/teacher", json={"message": "hi"}, headers=H(A)).status_code == 200
def test_audit_log_access_and_filters():
    e = staffenv(); put(e, "maintenance_mode", False); call(e, "patch", f"/v1/admin/users/{A}/suspension", ADM, {"suspended": True, "reason": "spam"})
    assert call(e, "get", "/v1/admin/audit", SUP).status_code == 403 and call(e, "get", "/v1/admin/audit", A).status_code == 403
    d = call(e, "get", "/v1/admin/audit", ADM).json["data"]["entries"]; assert {x["action"] for x in d} == {"setting_changed", "user_suspended"}
    assert [x["action"] for x in call(e, "get", "/v1/admin/audit?action=user_suspended", ADM).json["data"]["entries"]] == ["user_suspended"] and len(call(e, "get", f"/v1/admin/audit?actor={SUPER}", ADM).json["data"]["entries"]) == 1
    assert call(e, "get", "/v1/admin/audit?actor=bad", ADM).status_code == 404 and call(e, "get", "/v1/admin/audit?limit=999", ADM).status_code == 422
def test_provider_health_requires_admin_and_shows_state():
    e = staffenv(); h = call(e, "get", "/v1/admin/providers/health", ADM).json["data"]; assert h["database"] is True and "maintenance_mode" in h and h["priority"] == list(e.settings.provider_priority)
