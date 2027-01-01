from flask import Blueprint, g
from auth import require_auth
from ai.prompts import build_system, data_block, JSON_QUIZ
from errors import ApiError, ok, NotFoundError, DatabaseError
from quizkit import parse_model_json, validate_quiz, public_view, score, weak_from_attempts
from services import svc
from validation import parse_json, QuizGen, QuizSubmit, uuid_arg, int_arg
from routes.helpers import *
import logging
log = logging.getLogger("shiv")
bp = Blueprint("quiz", __name__, url_prefix="/v1")

def make_quiz(user, topic, material, source, kind, count, difficulty, lang, title_hint=None):
    if not (topic or material): raise ApiError("validation_error", "Give a topic or a document.", 422)
    kinds = {"mcq": "multiple-choice questions only", "mixed": "a mix of mcq, short and long questions", "short": "short-answer questions only", "long": "long-answer questions only"}[kind]
    text = f"Create {count} {difficulty} {kinds}" + (f" about: {topic}" if topic else "") + "."
    if material: text += "\n\n" + data_block("Study material", material)
    res = ai_call(build_system("quiz", "student", "teacher", lang, extra=JSON_QUIZ), [{"role": "user", "content": text}], json_mode=True)
    try: title, qs = validate_quiz(parse_model_json(res.text), kind, count)
    except ValueError: raise ApiError("ai_bad_output", "The AI did not return a usable quiz. Please try again.", 502)
    try:
        row = svc().repo.create_quiz(user["id"], title_hint or title, source, kind, qs)
        try: svc().repo.log_usage(user["id"], "quiz", res.total_tokens)
        except Exception: log.error("usage logging failed")
    except DatabaseError: raise ApiError("persistence_failed", "The quiz could not be saved. Please try again.", 503)
    return {**public_view(row), "source": source, "difficulty": difficulty, "dropped_invalid_questions": count - len(qs) if len(qs) < count else 0, "usage": usage(res)}

@bp.post("/quizzes")
@require_auth
def generate():
    b, user = parse_json(QuizGen), g.auth_user
    check_daily_limit(user); _, _, lang = prefs(b, user)
    material = src = None
    if b.doc_id:
        from routes.doc_routes import load_ready, sample_material
        doc = load_ready(user, b.doc_id); material = sample_material(user, doc, 9000); src = f"document:{doc['name']}"
    return ok(make_quiz(user, b.topic, material, src or (f"topic:{b.topic}" if b.topic else None), b.kind, b.count, b.difficulty, lang), 201)

@bp.get("/quizzes/attempts")
@require_auth
def attempts():
    return ok({"attempts": svc().repo.list_attempts(g.auth_user["id"], int_arg("limit", 20, 1, 100))})

@bp.get("/quizzes/<qid>")
@require_auth
def get_quiz(qid):
    try: return ok(public_view(svc().repo.get_quiz(g.auth_user["id"], uuid_arg(qid))))
    except NotFoundError: raise not_found("Quiz")

@bp.post("/quizzes/<qid>/submit")
@require_auth
def submit(qid):
    b, user = parse_json(QuizSubmit), g.auth_user
    try: quiz = svc().repo.get_quiz(user["id"], uuid_arg(qid))
    except NotFoundError: raise not_found("Quiz")
    ids = {q["id"] for q in quiz["questions"]}
    answers = {k: v for k, v in b.answers.items() if k in ids}; marks = {k: v for k, v in b.self_marks.items() if k in ids}
    r = score(quiz["questions"], answers, marks)
    try: att = svc().repo.save_attempt(user["id"], quiz["id"], r["score"], r["max_score"], answers, {"by_topic": r["by_topic"], "weak_topics": r["weak_topics"], "percent": r["percent"]})
    except DatabaseError: raise ApiError("persistence_failed", "Your result could not be saved. Please try again.", 503)
    return ok({**r, "attempt_id": att["id"]})

@bp.get("/study/weak-topics")
@require_auth
def weak():
    rows = weak_from_attempts(svc().repo.list_attempts(g.auth_user["id"], 30))
    return ok({"topics": rows, "weak": [r for r in rows if r["percent"] < 60], "basis": "Computed from your quiz attempts (not guessed by AI)."})
