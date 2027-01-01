from flask import Blueprint, g
from auth import require_auth
from errors import ApiError, ok, NotFoundError
from services import svc
from validation import parse_json, SupportNew, SupportReply, FeedbackNew, int_arg, uuid_arg
from routes.helpers import not_found

bp = Blueprint("community", __name__, url_prefix="/v1")
MAX_OPEN = 5

@bp.post("/support")
@require_auth
def support_new():
    b, uid = parse_json(SupportNew), g.auth_user["id"]
    if svc().repo.count_open_support(uid) >= MAX_OPEN: raise ApiError("too_many_open_requests", f"You already have {MAX_OPEN} open requests. Please wait for a reply or close one.", 429)
    return ok(svc().repo.create_support(uid, b.subject, b.message), 201)

@bp.get("/support")
@require_auth
def support_list():
    lim, off = int_arg("limit", 20, 1, 50), int_arg("offset", 0, 0, 10000); rows, more = svc().repo.list_support_user(g.auth_user["id"], lim, off)
    return ok({"requests": rows}, pagination={"limit": lim, "offset": off, "has_more": more})

def _mine(rid):
    try: return svc().repo.get_support(uuid_arg(rid), g.auth_user["id"])
    except NotFoundError: raise not_found("Support request")

@bp.get("/support/<rid>")
@require_auth
def support_get(rid): return ok(_mine(rid))

@bp.post("/support/<rid>/reply")
@require_auth
def support_reply(rid):
    b = parse_json(SupportReply); r = _mine(rid)
    if r["status"] == "closed": raise ApiError("request_closed", "This request is closed. Please open a new one.", 409)
    m = svc().repo.add_support_message(r["id"], g.auth_user["id"], False, b.message)
    if r["status"] == "resolved": svc().repo.update_support(r["id"], {"status": "open"})
    return ok(m, 201)

@bp.post("/feedback")
@require_auth
def feedback_new():
    b = parse_json(FeedbackNew)
    if b.rating is None and not b.message: raise ApiError("validation_error", "Give a rating or a message.", 422)
    svc().repo.create_feedback(g.auth_user["id"], b.model_dump(exclude_none=True)); return ok({"received": True}, 201)

@bp.get("/announcements")
@require_auth
def announcements(): return ok({"announcements": svc().repo.active_announcements()})
