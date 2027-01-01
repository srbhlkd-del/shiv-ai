from flask import Blueprint, g, request
from auth import require_roles, role_rank
from errors import ApiError, ok, NotFoundError
from languages import LANGUAGES, resolve
from services import svc
from validation import parse_json, Suspension, RoleIn, SupportReply, SupportUpdate, FeedbackUpdate, AnnouncementIn, AnnouncementPatch, SettingIn, LanguageToggle, int_arg, uuid_arg
from routes.helpers import not_found

bp = Blueprint("admin", __name__, url_prefix="/v1/admin")
STAFF, ADMINS, SUPER = ("support", "admin", "super_admin"), ("admin", "super_admin"), ("super_admin",)
_SUPPORT = ["users.read", "support.manage", "feedback.manage", "announcements.read"]
_ADMIN = _SUPPORT + ["analytics.read", "users.suspend", "announcements.manage", "audit.read", "providers.read", "settings.read", "languages.read", "billing.read"]
PERMISSIONS = {"support": _SUPPORT, "admin": _ADMIN, "super_admin": _ADMIN + ["roles.manage", "settings.write", "models.manage", "languages.manage", "voice.manage", "billing.manage"]}

def audit(action, target=None, **details):
    svc().repo.add_audit(g.auth_user["id"], action, target, details, g.request_id)

@bp.get("/me")
@require_roles(*STAFF)
def me(): u = g.auth_user; return ok({"id": u["id"], "role": u["role"], "email": u.get("email"), "permissions": PERMISSIONS[u["role"]]})

@bp.get("/overview")
@require_roles(*ADMINS)
def overview():
    d = svc().repo.admin_overview(int_arg("days", 30, 1, 365))
    d["billing"] = svc().repo.admin_billing_overview(d["days"]); return ok(d)

@bp.get("/providers/health")
@require_roles(*ADMINS)
def health():
    s = svc()
    return ok({"ai": s.ai.health_report(), "embeddings": {"provider": s.embedder.provider, "model": s.embedder.model}, "database": s.repo.ping(),
               "voice": {"stt_configured": s.voice_stt is not None, "tts_configured": s.voice_tts is not None, "stt_enabled": s.runtime.get("voice.stt_enabled"), "tts_enabled": s.runtime.get("voice.tts_enabled"), "moderation_mode": s.runtime.get("voice.moderation_mode")},
               "billing": {"providers_configured": sorted(s.billing.gateways), "grace_days": s.settings.billing_grace_days}, "models": s.runtime.effective_models(), "priority": s.runtime.get("ai.provider_priority"), "maintenance_mode": s.runtime.get("maintenance_mode")})

# ---------- users ----------
@bp.get("/users")
@require_roles(*STAFF)
def users():
    q = (request.args.get("q") or "").strip()[:100]; role = request.args.get("role"); susp = request.args.get("suspended")
    if role and role not in PERMISSIONS and role != "user": raise ApiError("validation_error", "Unknown role.", 422)
    if susp not in (None, "true", "false"): raise ApiError("validation_error", "suspended must be true or false.", 422)
    lim, off = int_arg("limit", 25, 1, 100), int_arg("offset", 0, 0, 100000)
    rows, total = svc().repo.admin_list_users(q or None, role or None, None if susp is None else susp == "true", lim, off)
    return ok({"users": rows, "total": total}, pagination={"limit": lim, "offset": off, "has_more": off + lim < total})

@bp.get("/users/<uid>")
@require_roles(*STAFF)
def user_detail(uid):
    try: return ok(svc().repo.admin_get_user(uuid_arg(uid)))
    except NotFoundError: raise not_found("User")

def _target(uid):
    uid = uuid_arg(uid)
    if uid == g.auth_user["id"]: raise ApiError("forbidden", "You cannot change your own account this way.", 403)
    p = svc().repo.get_profile(uid)
    if not p: raise not_found("User")
    return uid, p

@bp.patch("/users/<uid>/suspension")
@require_roles(*ADMINS)
def suspend(uid):
    b = parse_json(Suspension); uid, p = _target(uid)
    if role_rank(p["role"]) >= role_rank(g.auth_user["role"]): raise ApiError("forbidden", "You cannot change an account with an equal or higher role.", 403)
    try: svc().repo.set_suspension(uid, b.suspended)
    except NotFoundError: raise not_found("User")
    audit("user_suspended" if b.suspended else "user_unsuspended", uid, reason=b.reason); svc().profiles.invalidate(uid)
    return ok({"user_id": uid, "suspended": b.suspended, "note": "Takes effect within the profile cache time (default 15 seconds) on all servers."})

@bp.patch("/users/<uid>/role")
@require_roles(*SUPER)
def set_role(uid):
    b = parse_json(RoleIn); uid, p = _target(uid)
    if p["role"] == "super_admin" and b.role != "super_admin" and svc().repo.count_role("super_admin") <= 1:
        raise ApiError("last_super_admin", "You cannot remove the last super admin.", 409)
    try: svc().repo.set_role(uid, b.role)
    except NotFoundError: raise not_found("User")
    audit("role_changed", uid, **{"from": p["role"], "to": b.role}); svc().profiles.invalidate(uid)
    return ok({"user_id": uid, "role": b.role})

# ---------- support ----------
@bp.get("/support")
@require_roles(*STAFF)
def support_list():
    st = request.args.get("status")
    if st and st not in ("open", "in_progress", "resolved", "closed"): raise ApiError("validation_error", "Unknown status.", 422)
    lim, off = int_arg("limit", 25, 1, 100), int_arg("offset", 0, 0, 100000); rows, more = svc().repo.admin_list_support(st, lim, off)
    return ok({"requests": rows}, pagination={"limit": lim, "offset": off, "has_more": more})

def _req(rid):
    try: return svc().repo.get_support(uuid_arg(rid))
    except NotFoundError: raise not_found("Support request")

@bp.get("/support/<rid>")
@require_roles(*STAFF)
def support_get(rid): return ok(_req(rid))

@bp.post("/support/<rid>/reply")
@require_roles(*STAFF)
def support_reply(rid):
    b = parse_json(SupportReply); r = _req(rid)
    if r["status"] == "closed": raise ApiError("request_closed", "This request is closed.", 409)
    m = svc().repo.add_support_message(r["id"], g.auth_user["id"], True, b.message)
    if r["status"] == "open": svc().repo.update_support(r["id"], {"status": "in_progress", "assigned_to": r.get("assigned_to") or g.auth_user["id"]})
    return ok(m, 201)

@bp.patch("/support/<rid>")
@require_roles(*STAFF)
def support_update(rid):
    b = parse_json(SupportUpdate); f = b.model_dump(exclude_none=True)
    if not f: raise ApiError("validation_error", "Nothing to change.", 422)
    r = _req(rid)
    if "assigned_to" in f and not svc().repo.get_profile(f["assigned_to"]): raise ApiError("validation_error", "Unknown staff member.", 422)
    if "assigned_to" in f and svc().repo.get_profile(f["assigned_to"])["role"] not in STAFF: raise ApiError("validation_error", "Requests can only be assigned to staff.", 422)
    svc().repo.update_support(r["id"], f); audit("support_updated", r["id"], **f); return ok({"updated": True})

# ---------- feedback ----------
@bp.get("/feedback")
@require_roles(*STAFF)
def feedback_list():
    st, kind = request.args.get("status"), request.args.get("kind")
    if st and st not in ("new", "reviewed", "archived"): raise ApiError("validation_error", "Unknown status.", 422)
    if kind and kind not in ("rating", "bug", "idea", "other"): raise ApiError("validation_error", "Unknown kind.", 422)
    lim, off = int_arg("limit", 25, 1, 100), int_arg("offset", 0, 0, 100000); rows, more = svc().repo.admin_list_feedback(st, kind, lim, off)
    return ok({"feedback": rows}, pagination={"limit": lim, "offset": off, "has_more": more})

@bp.patch("/feedback/<fid>")
@require_roles(*STAFF)
def feedback_update(fid):
    b = parse_json(FeedbackUpdate)
    try: svc().repo.update_feedback(uuid_arg(fid), b.status)
    except NotFoundError: raise not_found("Feedback")
    return ok({"updated": True})

# ---------- announcements ----------
@bp.get("/announcements")
@require_roles(*STAFF)
def ann_list(): return ok({"announcements": svc().repo.admin_list_announcements()})

@bp.post("/announcements")
@require_roles(*ADMINS)
def ann_create():
    b = parse_json(AnnouncementIn); f = {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in b.model_dump(exclude_none=True).items()}
    if b.starts_at and b.ends_at and b.ends_at <= b.starts_at: raise ApiError("validation_error", "ends_at must be after starts_at.", 422)
    a = svc().repo.create_announcement(g.auth_user["id"], f); audit("announcement_created", a["id"], title=b.title); return ok(a, 201)

@bp.patch("/announcements/<aid>")
@require_roles(*ADMINS)
def ann_update(aid):
    b = parse_json(AnnouncementPatch); f = {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in b.model_dump(exclude_none=True).items()}
    if not f: raise ApiError("validation_error", "Nothing to change.", 422)
    try: a = svc().repo.update_announcement(uuid_arg(aid), f)
    except NotFoundError: raise not_found("Announcement")
    audit("announcement_updated", a["id"], fields=sorted(f)); return ok(a)

@bp.delete("/announcements/<aid>")
@require_roles(*ADMINS)
def ann_delete(aid):
    aid = uuid_arg(aid)
    try: svc().repo.delete_announcement(aid)
    except NotFoundError: raise not_found("Announcement")
    audit("announcement_deleted", aid); return ok({"deleted": True})

# ---------- audit, settings, languages, subscriptions ----------
@bp.get("/audit")
@require_roles(*ADMINS)
def audit_list():
    lim, off = int_arg("limit", 50, 1, 200), int_arg("offset", 0, 0, 100000)
    actor = request.args.get("actor"); rows, more = svc().repo.list_audit(request.args.get("action"), uuid_arg(actor) if actor else None, lim, off)
    return ok({"entries": rows}, pagination={"limit": lim, "offset": off, "has_more": more})

@bp.get("/settings")
@require_roles(*ADMINS)
def settings_list(): return ok({"settings": svc().runtime.describe(), "editable": g.auth_user["role"] == "super_admin"})

@bp.put("/settings/<path:key>")
@require_roles(*SUPER)
def settings_set(key):
    b = parse_json(SettingIn); old, new = svc().runtime.set(key, b.value, g.auth_user["id"]); audit("setting_changed", None, key=key, old=old, new=new)
    return ok({"key": key, "value": new, "note": "Applied now on this server; other servers pick it up within 15 seconds."})

@bp.delete("/settings/<path:key>")
@require_roles(*SUPER)
def settings_reset(key):
    old = svc().runtime.reset(key, g.auth_user["id"]); audit("setting_reset", None, key=key, old=old); return ok({"key": key, "reset": True})

@bp.get("/languages")
@require_roles(*ADMINS)
def languages():
    off = svc().runtime.disabled_languages()
    return ok({"languages": [{k: v for k, v in l.items() if k != "whisper"} | {"enabled": l["code"] not in off} for l in LANGUAGES], "notice": "Capabilities are provider-documented, not tested by SHIV AI."})

@bp.patch("/languages/<code>")
@require_roles(*SUPER)
def language_toggle(code):
    b = parse_json(LanguageToggle); lang = resolve(code)
    if not lang: raise not_found("Language")
    if lang["code"] == "en": raise ApiError("forbidden", "English cannot be disabled.", 403)
    cur = sorted(svc().runtime.disabled_languages() - {lang["code"]} | (set() if b.enabled else {lang["code"]}))
    old, new = svc().runtime.set("languages.disabled", cur, g.auth_user["id"]); audit("setting_changed", None, key="languages.disabled", old=old, new=new)
    return ok({"code": lang["code"], "enabled": b.enabled})
