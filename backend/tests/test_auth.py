import time, jwt, pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from auth import TokenVerifier
from config import Settings
from tests.conftest import *

def get(env, headers): return env.c.get("/v1/profile", headers=headers)
def code(r): return r.json["error"]["code"]

def test_valid_token(env): assert get(env, H()).status_code == 200
def test_missing_token(env): r = get(env, {}); assert r.status_code == 401 and code(r) == "missing_token" and "Bearer" in r.headers["WWW-Authenticate"]
@pytest.mark.parametrize("h", ["Basic abc", "Bearer", "Bearer a b", "Bearer " + "x" * 5000, "bearer"])
def test_malformed_header(env, h): assert get(env, {"Authorization": h}).status_code == 401
def test_garbage_token(env): assert code(get(env, {"Authorization": "Bearer not.a.jwt"})) == "malformed_token"
def test_expired(env): assert code(get(env, H(exp=int(time.time()) - 3600))) == "token_expired"
def test_wrong_audience(env): assert code(get(env, H(aud="other"))) == "invalid_audience"
def test_wrong_issuer(env): assert code(get(env, H(iss="https://evil.example/auth/v1"))) == "invalid_issuer"
def test_missing_subject(env): assert get(env, H(sub=None)).status_code == 401
def test_non_uuid_subject(env): assert code(get(env, H(sub="admin"))) == "invalid_subject"
def test_bad_signature(env):
    t = jwt.encode({"sub": A, "aud": S.jwt_audience, "iss": S.jwt_issuer, "iat": 1, "exp": int(time.time()) + 99}, "x" * 40, algorithm="HS256")
    assert code(get(env, {"Authorization": "Bearer " + t})) == "invalid_token"
def test_alg_none_rejected(env):
    t = jwt.encode({"sub": A, "aud": S.jwt_audience, "iss": S.jwt_issuer, "iat": 1, "exp": int(time.time()) + 99}, None, algorithm="none")
    assert code(get(env, {"Authorization": "Bearer " + t})) == "unsupported_algorithm"
def test_hs256_refused_without_secret(make_env):
    e = make_env(settings=Settings.for_testing(jwt_secret="")); assert get(e, H()).status_code == 401
def test_suspended_user_blocked(env):
    env.repo.add_user(B, suspended=True); r = get(env, H(B)); assert r.status_code == 403 and code(r) == "account_suspended"
def test_role_comes_from_database_not_token(env):
    r = env.c.get("/v1/admin/providers/health", headers=H(A, role="super_admin", app_metadata={"role": "admin"})); assert r.status_code == 403
def test_database_down_fails_closed(env):
    env.repo.fail.add("ensure_profile"); r = get(env, H()); assert r.status_code == 503 and code(r) == "database_unavailable"

class FakeJWKS:
    def __init__(self, key): self.key = key
    def get_signing_key_from_jwt(self, t):
        class K: pass
        k = K(); k.key = self.key; return k
def test_rs256_via_jwks(make_env):
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    e = make_env(settings=Settings.for_testing(jwt_secret=""))
    e.app.extensions["shiv"].verifier = TokenVerifier(e.settings, FakeJWKS(priv.public_key()))
    t = jwt.encode({"sub": A, "aud": S.jwt_audience, "iss": S.jwt_issuer, "iat": int(time.time()) - 1, "exp": int(time.time()) + 99}, priv, algorithm="RS256")
    assert get(e, {"Authorization": "Bearer " + t}).status_code == 200
    forged = jwt.encode({"sub": A, "aud": S.jwt_audience, "iss": S.jwt_issuer, "iat": 1, "exp": int(time.time()) + 99}, rsa.generate_private_key(public_exponent=65537, key_size=2048), algorithm="RS256")
    assert get(e, {"Authorization": "Bearer " + forged}).status_code == 401
