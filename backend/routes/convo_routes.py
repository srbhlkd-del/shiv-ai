import json
from flask import Blueprint, g, request, Response
from auth import require_auth
from billing.gateways import GatewayError
from errors import ApiError, ok, NotFoundError
from services import svc
from validation import parse_json, ConvPatch, Profile, SavedIn, int_arg, uuid_arg
from constants import SECTIONS
from routes.helpers import not_found

bp = Blueprint("account", __name__, url_prefix="/v1")

@bp.get("/conversations")
@require_auth
def list_convs():
    sec = request.args.get("section")
    if sec and sec not in SECTIONS: raise ApiError("validation_error", "Unknown section.", 422)
    lim, off = int_arg("limit", 20, 1, 50), int_arg("offset", 0, 0, 100000)
    rows, more = svc().repo.list_conversations(g.auth_user["id"], lim, off, sec)
    return ok({"conversations": rows}, pagination={"limit": lim, "offset": off, "has_more": more})

@bp.get("/conversations/search")
@require_auth
def search():
    q = (request.args.get("q") or "").strip()
    if not q or len(q) > 100: raise ApiError("validation_error", "q is required (max 100 characters).", 422)
    return ok({"results": svc().repo.search_conversations(g.auth_user["id"], q, int_arg("limit", 20, 1, 50))})

@bp.delete("/conversations")
@require_auth
def clear():
    if request.args.get("confirm") != "yes": raise ApiError("confirmation_required", "Add ?confirm=yes to delete ALL your conversations.", 400)
    return ok({"deleted": svc().repo.clear_conversations(g.auth_user["id"])})

def _conv(cid):
    try: return svc().repo.get_conversation(g.auth_user["id"], uuid_arg(cid))
    except NotFoundError: raise not_found("Conversation")

@bp.get("/conversations/<cid>")
@require_auth
def get_conv(cid): return ok(_conv(cid))

@bp.get("/conversations/<cid>/messages")
@require_auth
def messages(cid):
    c = _conv(cid); lim = int_arg("limit", 50, 1, 100); before = request.args.get("before_seq", type=int)
    rows, more = svc().repo.list_messages(g.auth_user["id"], c["id"], lim, before)
    return ok({"messages": rows}, pagination={"limit": lim, "has_more": more, "next_before_seq": rows[0]["seq"] if rows and more else None})

@bp.patch("/conversations/<cid>")
@require_auth
def rename(cid):
    b = parse_json(ConvPatch); c = _conv(cid)
    return ok(svc().repo.rename_conversation(g.auth_user["id"], c["id"], b.title))

@bp.delete("/conversations/<cid>")
@require_auth
def delete(cid):
    c = _conv(cid); svc().repo.delete_conversation(g.auth_user["id"], c["id"]); return ok({"deleted": True})

@bp.get("/conversations/<cid>/export")
@require_auth
def export(cid):
    c = _conv(cid); fmt = request.args.get("format", "md")
    if fmt not in ("md", "json"): raise ApiError("validation_error", "format must be md or json.", 422)
    rows, _ = svc().repo.list_messages(g.auth_user["id"], c["id"], 100)
    safe = "".join(ch if ch.isalnum() else "_" for ch in c["title"])[:40] or "conversation"
    if fmt == "json": body, mime = json.dumps({"conversation": c, "messages": rows}, ensure_ascii=False, indent=1), "application/json"
    else: body, mime = f"# {c['title']}\n\n" + "\n\n".join(f"**{'You' if m['role'] == 'user' else 'SHIV AI'}:**\n\n{m['content']}" for m in rows), "text/markdown"
    return Response(body, mimetype=mime, headers={"Content-Disposition": f'attachment; filename="{safe}.{fmt}"', "Cache-Control": "no-store"})

@bp.get("/profile")
@require_auth
def get_profile():
    p = g.auth_user["profile"]; return ok({k: p.get(k) for k in ("id", "full_name", "role", "language", "teaching_mode", "teaching_style", "created_at")} | {"email": g.auth_user.get("email")})

@bp.patch("/profile")
@require_auth
def patch_profile():
    b = parse_json(Profile); f = b.model_dump(exclude_none=True)
    if not f: raise ApiError("validation_error", "Send at least one field to change.", 422)
    p = svc().repo.update_profile(g.auth_user["id"], f); svc().profiles.invalidate(g.auth_user["id"])
    return ok({k: p.get(k) for k in ("id", "full_name", "language", "teaching_mode", "teaching_style")})

@bp.get("/usage")
@require_auth
def usage():
    days = int_arg("days", 30, 1, 365); u = svc().repo.usage_summary(g.auth_user["id"], days)
    today = svc().repo.count_requests_today(g.auth_user["id"]); lim = svc().settings.free_daily_requests
    return ok({**u, "days": days, "today": {"requests": today, "daily_limit": lim, "remaining": max(0, lim - today)}})

@bp.get("/saved")
@require_auth
def saved_list(): return ok({"items": svc().repo.list_saved(g.auth_user["id"], request.args.get("kind"))})
@bp.post("/saved")
@require_auth
def saved_create(): return ok(svc().repo.create_saved(g.auth_user["id"], parse_json(SavedIn).model_dump(exclude_none=True)), 201)
@bp.delete("/saved/<sid>")
@require_auth
def saved_delete(sid):
    try: svc().repo.delete_saved(g.auth_user["id"], uuid_arg(sid))
    except NotFoundError: raise not_found("Saved item")
    return ok({"deleted": True})

@bp.get("/account/export")
@require_auth
def account_export():
    data = svc().repo.export_all(g.auth_user["id"])
    return Response(json.dumps(data, ensure_ascii=False, indent=1, default=str), mimetype="application/json",
                    headers={"Content-Disposition": 'attachment; filename="shiv-ai-data-export.json"', "Cache-Control": "no-store"})

@bp.delete("/account")
@require_auth
def account_delete():
    d = request.get_json(silent=True)
    if not isinstance(d, dict) or d.get("confirm") != "DELETE": raise ApiError("confirmation_required", 'Send {"confirm": "DELETE"} to permanently delete your account and all data.', 400)
    uid, sv = g.auth_user["id"], svc()
    sub = sv.repo.get_subscription(uid)    # never leave a paying subscription running at Stripe/Razorpay after the account is gone
    if sub and sub["provider"] in ("stripe", "razorpay") and sub.get("status") in ("active", "trialing", "past_due", "paused", "incomplete") and sub.get("provider_subscription_id"):
        gw = sv.billing.gateways.get(sub["provider"])
        if gw is None: raise ApiError("payments_unavailable", "Your paid subscription must be cancelled first, but the payment provider is not reachable right now. Your account was NOT deleted. Please try again later.", 503)
        try: gw.cancel(sub["provider_subscription_id"], False)
        except GatewayError: raise ApiError("subscription_cancel_failed", "We could not cancel your subscription with the payment provider, so your account was NOT deleted. Please try again, or cancel it from Billing first.", 502)
    try: svc().repo.add_audit(uid, "account_deleted", uid, {"had_subscription": bool(sub)}, g.request_id)
    except Exception: pass
    svc().repo.delete_account(uid); svc().profiles.invalidate(uid)
    return ok({"deleted": True})
