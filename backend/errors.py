from flask import g, jsonify

class ApiError(Exception):
    def __init__(self, code, message, status=400, details=None, headers=None):
        super().__init__(message); self.code, self.message, self.status, self.details, self.headers = code, message, status, details, headers or {}

def _rid(): return getattr(g, "request_id", None)
def ok(data=None, status=200, **extra):
    r = jsonify({"ok": True, "data": data, "request_id": _rid(), **extra}); r.status_code = status; return r
def fail(code, message, status, details=None, headers=None):
    body = {"ok": False, "error": {"code": code, "message": message}, "request_id": _rid()}
    if details: body["error"]["details"] = details
    r = jsonify(body); r.status_code = status
    for k, v in (headers or {}).items(): r.headers[k] = v
    return r

class DatabaseError(Exception): pass
class NotFoundError(Exception): pass
