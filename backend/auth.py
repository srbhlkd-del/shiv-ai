import re, time, threading, uuid
from functools import wraps
import jwt
from flask import request, g
from errors import ApiError
from services import svc

ALLOWED_ALGS = ("HS256", "RS256", "ES256")
_ROLE_RANK = {"user": 0, "support": 1, "admin": 2, "super_admin": 3}

class AuthError(Exception):
    def __init__(self, code, status=401): super().__init__(code); self.code, self.status = code, status

class TokenVerifier:
    """Verifies Supabase access tokens: HS256 shared secret OR asymmetric keys from the project's JWKS.
    The key is chosen from the token's alg header against an allowlist, so 'none' and alg-confusion attacks fail."""
    def __init__(self, settings, jwks_client=None):
        self.s, self._jwks = settings, jwks_client
    def _client(self):
        if self._jwks is None:
            from jwt import PyJWKClient
            self._jwks = PyJWKClient(self.s.jwks_url, cache_keys=True, lifespan=600, timeout=5)
        return self._jwks
    def verify(self, token):
        try: alg = jwt.get_unverified_header(token).get("alg")
        except jwt.PyJWTError: raise AuthError("malformed_token")
        if alg not in ALLOWED_ALGS: raise AuthError("unsupported_algorithm")
        if alg == "HS256":
            if not self.s.jwt_secret: raise AuthError("unsupported_algorithm")
            key = self.s.jwt_secret
        else:
            try: key = self._client().get_signing_key_from_jwt(token).key
            except jwt.PyJWKClientConnectionError: raise AuthError("auth_unavailable", 503)
            except jwt.PyJWTError: raise AuthError("invalid_token")
        try:
            c = jwt.decode(token, key, algorithms=[alg], audience=self.s.jwt_audience, issuer=self.s.jwt_issuer, leeway=10,
                           options={"require": ["exp", "iat", "sub", "aud", "iss"]})
        except jwt.ExpiredSignatureError: raise AuthError("token_expired")
        except jwt.InvalidAudienceError: raise AuthError("invalid_audience")
        except jwt.InvalidIssuerError: raise AuthError("invalid_issuer")
        except jwt.MissingRequiredClaimError: raise AuthError("missing_claim")
        except jwt.PyJWTError: raise AuthError("invalid_token")
        try: uuid.UUID(str(c["sub"]))
        except ValueError: raise AuthError("invalid_subject")
        return c

class ProfileCache:
    def __init__(self, ttl): self.ttl, self._d, self._l = ttl, {}, threading.Lock()
    def get(self, uid, loader):
        now = time.monotonic()
        with self._l:
            hit = self._d.get(uid)
            if hit and hit[0] > now: return hit[1]
        p = loader(uid)
        with self._l: self._d[uid] = (now + self.ttl, p)
        return p
    def invalidate(self, uid):
        with self._l: self._d.pop(uid, None)

def _bearer():
    h = request.headers.get("Authorization", "")
    parts = h.split(" ")
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1] or len(parts[1]) > 4096: return None
    return parts[1]

def _unauth(code, status=401):
    h = {"WWW-Authenticate": f'Bearer error="{code}"'} if status == 401 else {}
    return ApiError(code, "Authentication required." if status == 401 else "Authentication service unavailable.", status, headers=h)

def peek_claims():
    """Verify the token once per request (cached in g); used by the rate limiter and require_auth."""
    if "_claims" in g: return g._claims
    g._claims = None
    t = _bearer()
    if t:
        try: g._claims = svc().verifier.verify(t)
        except AuthError: g._claims = None
    return g._claims

def authenticate():
    if "auth_user" in g: return g.auth_user
    t = _bearer()
    if not t: raise _unauth("missing_token")
    try: claims = g._claims if g.get("_claims") else svc().verifier.verify(t)
    except AuthError as e: raise _unauth(e.code, e.status)
    s = svc(); uid = claims["sub"]
    profile = s.profiles.get(uid, s.repo.ensure_profile)   # DatabaseError -> 503 (fail closed)
    if profile.get("is_suspended"): raise ApiError("account_suspended", "This account is suspended.", 403)
    g.auth_user = {"id": uid, "role": profile.get("role", "user"), "email": claims.get("email"), "profile": profile}
    return g.auth_user

def require_auth(fn):
    @wraps(fn)
    def w(*a, **k): authenticate(); return fn(*a, **k)
    return w

def require_roles(*roles):
    """Server-side role check. Roles come from the database, never from the client."""
    def deco(fn):
        @wraps(fn)
        def w(*a, **k):
            u = authenticate()
            if u["role"] not in roles: raise ApiError("forbidden", "You do not have permission to do this.", 403)
            return fn(*a, **k)
        return w
    return deco

def role_rank(r): return _ROLE_RANK.get(r, 0)
def rate_key():
    c = peek_claims()
    return f"user:{c['sub']}" if c else f"ip:{request.remote_addr or 'unknown'}"
