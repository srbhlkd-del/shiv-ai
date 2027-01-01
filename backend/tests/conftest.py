import os, sys, time, uuid
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import jwt, pytest
from config import Settings
from app import create_app
from ai.embeddings import Embedder
from tests.fakes import FakeRepo, FakeAI, FakeGateway

A, B, C = "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222", "33333333-3333-4333-8333-333333333333"
S = Settings.for_testing()
STRIPE_WH, RZP_WH = S.stripe_webhook_secret, S.razorpay_webhook_secret

def token(sub=A, **over):
    c = {"sub": sub, "aud": S.jwt_audience, "iss": S.jwt_issuer, "iat": int(time.time()) - 5, "exp": int(time.time()) + 600, "email": f"{str(sub)[:4]}@x.test"}
    c.update(over); c = {k: v for k, v in c.items() if v is not None}
    return jwt.encode(c, S.jwt_secret, algorithm="HS256")
def H(sub=A, **over): return {"Authorization": f"Bearer {token(sub, **over)}"}

class Env:
    def __init__(self, settings=None, ai=None, repo=None, embedder=None, moderator=None, gateways=True):
        self.settings = settings or S; self.repo = repo or FakeRepo(); self.ai = ai or FakeAI()
        self.embedder = embedder or Embedder(self.settings, fn=lambda texts: [[0.01 * (1 + len(t) % 7)] * self.settings.embed_dim for t in texts])
        self.app = create_app(self.settings, repo=self.repo, ai=self.ai, embedder=self.embedder, moderator=moderator)
        self.gw = {"stripe": FakeGateway("stripe"), "razorpay": FakeGateway("razorpay")}
        self.app.extensions["shiv"].billing.gateways = dict(self.gw) if gateways else {}
        self.c = self.app.test_client()
        for u in (A, B): self.repo.add_user(u)
        self.repo.add_user(C, role="admin")

@pytest.fixture
def env(): return Env()
@pytest.fixture
def make_env(): return Env
