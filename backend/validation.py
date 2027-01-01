import re, uuid
from datetime import datetime
from typing import Literal, Optional
from flask import request
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, ValidationError, field_validator
from constants import *
from errors import ApiError
from languages import resolve
from services import svc

_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
def clean(s: str) -> str:
    if _CTRL.search(s): raise ValueError("contains control characters")
    return s.strip()

class Base(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

def _lang(v):
    if v is None: return None
    if str(v).lower() == "auto": return "auto"
    r = resolve(v)
    if not r: raise ValueError("unsupported language")
    if r["code"] in svc().runtime.disabled_languages(): raise ValueError("this language is currently disabled")
    return r["name"]
def _uuid(v):
    if v is None: return None
    try: return str(uuid.UUID(str(v)))
    except ValueError: raise ValueError("must be a UUID")

class Chat(Base):
    message: str = Field(min_length=1, max_length=20000)
    mode: Optional[Literal[MODES]] = None
    style: Optional[Literal[STYLES]] = None
    language: Optional[str] = None
    second_language: Optional[str] = None
    voice: bool = False
    conversation_id: Optional[str] = None
    @field_validator("message")
    @classmethod
    def _m(cls, v, info):
        v = clean(v); mx = (info.context or {}).get("max_chars", 4000)
        if not v or len(v) > mx: raise ValueError(f"must be 1-{mx} characters")
        return v
    _l = field_validator("language", "second_language")(lambda cls, v: _lang(v))
    _c = field_validator("conversation_id")(lambda cls, v: _uuid(v))

class MathIn(Chat):
    operation: Optional[Literal["simplify","expand","factor","evaluate","differentiate","integrate","limit","solve","determinant","inverse","transpose","laplace","inverse_laplace","dsolve","newton","bisection","trapezoid","simpson","euler"]] = None
    expression: Optional[str] = Field(default=None, max_length=200)
    variable: Optional[str] = Field(default=None, max_length=1)
    dependent: Optional[str] = Field(default=None, max_length=1)
    target: Optional[str] = Field(default=None, max_length=1)
    point: Optional[str] = Field(default=None, max_length=30)
    direction: Optional[str] = Field(default=None, max_length=2)
    lower: Optional[str] = Field(default=None, max_length=50)
    upper: Optional[str] = Field(default=None, max_length=50)
    order: Optional[int] = Field(default=None, ge=1, le=5)
    a: Optional[str] = Field(default=None, max_length=50)
    b: Optional[str] = Field(default=None, max_length=50)
    n: Optional[int] = Field(default=None, ge=1, le=10000)
    x0: Optional[str] = Field(default=None, max_length=50)
    y0: Optional[str] = Field(default=None, max_length=50)
    tolerance: Optional[str] = Field(default=None, max_length=20)
    matrix: Optional[list[list[str]]] = Field(default=None, max_length=4)

class Explain(Base):
    steps: list[str] = Field(min_length=2, max_length=20)
    mode: Optional[Literal[MODES]] = None
    style: Optional[Literal[STYLES]] = None
    language: Optional[str] = None
    conversation_id: Optional[str] = None
    @field_validator("steps")
    @classmethod
    def _s(cls, v):
        out = [clean(x) for x in v]
        if any(not x or len(x) > 200 for x in out): raise ValueError("each step must be 1-200 characters")
        return out
    _l = field_validator("language")(lambda cls, v: _lang(v))
    _c = field_validator("conversation_id")(lambda cls, v: _uuid(v))

class Tool(Chat):
    task: str = Field(min_length=1, max_length=30)
    code: Optional[str] = Field(default=None, max_length=12000)
    programming_language: Optional[str] = Field(default=None, max_length=30)
    doc_ids: Optional[list[str]] = Field(default=None, max_length=5)
    @field_validator("code")
    @classmethod
    def _code(cls, v): return v if v is None else _CTRL.sub("", v)
    @field_validator("doc_ids")
    @classmethod
    def _d(cls, v): return v if v is None else [_uuid(x) for x in v]

class Profile(Base):
    full_name: Optional[str] = Field(default=None, max_length=80)
    language: Optional[str] = None
    teaching_mode: Optional[Literal[MODES]] = None
    teaching_style: Optional[Literal[STYLES]] = None
    @field_validator("language")
    @classmethod
    def _l(cls, v):
        r = _lang(v); return None if r is None else ("auto" if r == "auto" else resolve(r)["code"])

class ConvPatch(Base): title: str = Field(min_length=1, max_length=120)
class SavedIn(Base):
    kind: Literal["answer", "reference", "note"] = "answer"
    title: str = Field(min_length=1, max_length=120)
    content: str = Field(min_length=1, max_length=20000)
    source: Optional[str] = Field(default=None, max_length=300)
class QuizGen(Base):
    topic: Optional[str] = Field(default=None, max_length=300)
    doc_id: Optional[str] = None
    kind: Literal["mcq", "mixed", "short", "long"] = "mcq"
    count: int = Field(default=5, ge=1, le=15)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    language: Optional[str] = None
    _l = field_validator("language")(lambda cls, v: _lang(v))
    _d = field_validator("doc_id")(lambda cls, v: _uuid(v))
class QuizSubmit(Base):
    answers: dict[str, int | str] = Field(max_length=40)
    self_marks: dict[str, float] = Field(default_factory=dict, max_length=40)
class DocAsk(Base):
    question: str = Field(min_length=1, max_length=2000)
    doc_ids: list[str] = Field(min_length=1, max_length=5)
    language: Optional[str] = None
    conversation_id: Optional[str] = None
    _l = field_validator("language")(lambda cls, v: _lang(v))
    _c = field_validator("conversation_id")(lambda cls, v: _uuid(v))
    @field_validator("doc_ids")
    @classmethod
    def _d(cls, v): return [_uuid(x) for x in v]
class DocGen(Base):
    kind: Literal[DOC_KINDS]
    section: Optional[str] = Field(default=None, max_length=200)
    page_from: Optional[int] = Field(default=None, ge=1)
    page_to: Optional[int] = Field(default=None, ge=1)
    count: int = Field(default=5, ge=1, le=15)
    language: Optional[str] = None
    _l = field_validator("language")(lambda cls, v: _lang(v))
class DocCompare(Base):
    doc_ids: list[str] = Field(min_length=2, max_length=4)
    aspect: Optional[str] = Field(default=None, max_length=300)
    language: Optional[str] = None
    _l = field_validator("language")(lambda cls, v: _lang(v))
    @field_validator("doc_ids")
    @classmethod
    def _d(cls, v): return [_uuid(x) for x in v]
class Translate(Base):
    text: str = Field(min_length=1, max_length=4000)
    target_language: str
    bilingual: bool = False
    @field_validator("target_language")
    @classmethod
    def _t(cls, v):
        r = resolve(v)
        if not r: raise ValueError("unsupported language")
        if r["code"] in svc().runtime.disabled_languages(): raise ValueError("this language is currently disabled")
        return r["name"]
class Speak(Base):
    text: str = Field(min_length=1, max_length=1500)
    personality: str = "friendly_teacher"
    language: str = "English"
    speed: float = Field(default=1.0, ge=0.5, le=2.0)
class Suspension(Base):
    suspended: bool
    reason: Optional[str] = Field(default=None, max_length=200)
class RoleIn(Base): role: Literal[ROLES]
class SupportNew(Base):
    subject: str = Field(min_length=3, max_length=150)
    message: str = Field(min_length=1, max_length=5000)
    _s = field_validator("subject", "message")(lambda cls, v: clean(v))
class SupportReply(Base):
    message: str = Field(min_length=1, max_length=5000)
    _s = field_validator("message")(lambda cls, v: clean(v))
class SupportUpdate(Base):
    status: Optional[Literal["open", "in_progress", "resolved", "closed"]] = None
    priority: Optional[Literal["low", "normal", "high"]] = None
    assigned_to: Optional[str] = None
    _a = field_validator("assigned_to")(lambda cls, v: _uuid(v))
class FeedbackNew(Base):
    kind: Literal["rating", "bug", "idea", "other"]
    rating: Optional[int] = Field(default=None, ge=1, le=5)
    message: Optional[str] = Field(default=None, max_length=3000)
    page: Optional[str] = Field(default=None, max_length=200)
    @field_validator("message")
    @classmethod
    def _m(cls, v): return None if v is None or not clean(v) else clean(v)
class FeedbackUpdate(Base): status: Literal["new", "reviewed", "archived"]
class AnnouncementIn(Base):
    title: str = Field(min_length=1, max_length=120)
    body: str = Field(min_length=1, max_length=1000)
    level: Literal["info", "warning", "success"] = "info"
    active: bool = True
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    _s = field_validator("title", "body")(lambda cls, v: clean(v))
class AnnouncementPatch(Base):
    title: Optional[str] = Field(default=None, min_length=1, max_length=120)
    body: Optional[str] = Field(default=None, min_length=1, max_length=1000)
    level: Optional[Literal["info", "warning", "success"]] = None
    active: Optional[bool] = None
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
class SettingIn(Base): value: object
class LanguageToggle(Base): enabled: bool

def parse_json(model):
    s = svc().settings
    if request.mimetype != "application/json": raise ApiError("unsupported_media_type", "Send JSON with Content-Type: application/json.", 415)
    if (request.content_length or 0) > s.max_json_bytes: raise ApiError("payload_too_large", "Request body is too large.", 413)
    data = request.get_json(silent=True)
    if not isinstance(data, dict): raise ApiError("invalid_json", "The request body must be a JSON object.", 400)
    try: return model.model_validate(data, context={"max_chars": s.max_message_chars})
    except ValidationError as e:
        det = [{"field": ".".join(str(x) for x in er["loc"]), "message": er["msg"]} for er in e.errors()][:10]
        raise ApiError("validation_error", "Some fields are invalid.", 422, details=det)

def int_arg(name, default, lo, hi):
    raw = request.args.get(name)
    if raw is None: return default
    try: v = int(raw)
    except ValueError: raise ApiError("validation_error", f"{name} must be an integer.", 422)
    if not lo <= v <= hi: raise ApiError("validation_error", f"{name} must be between {lo} and {hi}.", 422)
    return v
def uuid_arg(v):
    try: return str(uuid.UUID(v))
    except (ValueError, AttributeError, TypeError): raise ApiError("not_found", "Not found.", 404)

class CheckoutIn(Base):
    plan: str = Field(min_length=2, max_length=31)
    interval: Literal["month", "year"]
    currency: str = Field(min_length=3, max_length=3)
    _c = field_validator("currency")(lambda cls, v: v.upper())
class ChangeIn(Base):
    plan: str = Field(min_length=2, max_length=31)
    interval: Literal["month", "year"] = "month"
class PlanPatch(Base):
    name: Optional[str] = Field(default=None, min_length=1, max_length=60)
    description: Optional[str] = Field(default=None, max_length=300)
    features: Optional[list[str]] = Field(default=None, max_length=12)
    limits: Optional[dict[str, StrictInt | StrictBool | None]] = None
    active: Optional[bool] = None
    @field_validator("features")
    @classmethod
    def _f(cls, v):
        if v is None: return v
        out = [clean(x) for x in v]
        if any(not x or len(x) > 120 for x in out): raise ValueError("each feature must be 1-120 characters")
        return out
class PriceIn(Base):
    plan: str = Field(min_length=2, max_length=31)
    interval: Literal["month", "year"]
    currency: str = Field(min_length=3, max_length=3)
    amount_minor: int = Field(ge=1, le=100_000_000)
    provider: Literal["stripe", "razorpay"]
    _c = field_validator("currency")(lambda cls, v: v.upper())
class GrantIn(Base):
    plan: str = Field(min_length=2, max_length=31)
    days: int = Field(ge=1, le=366)
