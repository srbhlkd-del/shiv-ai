import json
from flask import Blueprint, g
from auth import require_auth
from ai.prompts import build_system, data_block
from errors import ApiError
from mathkit.engine import compute, verify_solution
from mathkit.service import run_math
from mathkit.steps import check_steps
from quizkit import parse_model_json
from services import svc
from validation import parse_json, Chat, MathIn, Explain
from routes.helpers import *
from routes.render import math_md, explain_md

bp = Blueprint("ai", __name__, url_prefix="/v1")
DISCLAIMER = ("Statuses come from SymPy checks of the written expressions. VERIFIED means that step's math was confirmed; "
              "it does not verify the AI's wording. INCORRECT means SymPy found the step is not equivalent to the previous one.")
MATH_KEYS = ("expression", "variable", "dependent", "target", "point", "direction", "lower", "upper", "order", "a", "b", "n", "x0", "y0", "tolerance", "matrix")

@bp.post("/teacher")
@require_auth
@idempotent("teacher")
def teacher():
    b, user = parse_json(Chat), g.auth_user
    check_daily_limit(user); mode, style, lang = prefs(b, user)
    msgs = history(user, b.conversation_id) + [{"role": "user", "content": b.message}]
    res = ai_call(build_system("teacher", mode, style, lang, b.second_language, b.voice), msgs)
    cid = save(user, "teacher", b.conversation_id, title_of(b.message), b.message, res.text, res)
    return {"answer": res.text, "conversation_id": cid, "usage": usage(res)}

def _summary(statuses):
    return {k: statuses.count(k) for k in ("VERIFIED", "INCORRECT", "UNVERIFIED", "NOT_APPLICABLE")}

@bp.post("/math")
@require_auth
@idempotent("math")
def math():
    b, user = parse_json(MathIn), g.auth_user
    check_daily_limit(user); mode, style, lang = prefs(b, user)
    req = computation = None
    if b.operation:
        req = {k: getattr(b, k) for k in MATH_KEYS if getattr(b, k) is not None}; req["operation"] = b.operation
        req = {k: (str(v) if k in ("n", "order") else v) for k, v in req.items()}
        computation = run_math(compute, req)
    text = data_block("Problem", b.message)
    if computation: text += "\n\nSymPy computation (authoritative):\n" + json.dumps({k: computation[k] for k in ("operation", "result", "solutions", "solution_kind", "domain", "self_check", "notes")}, ensure_ascii=False)
    res = ai_call(build_system("math", mode, style, lang), history(user, b.conversation_id) + [{"role": "user", "content": text}], json_mode=True)
    obj = parse_model_json(res.text); steps = []
    if obj and isinstance(obj.get("steps"), list):
        for st in obj["steps"][:30]:
            if isinstance(st, dict):
                e = st.get("expression")
                steps.append({"expression": e.strip()[:200] if isinstance(e, str) and e.strip() else None, "explanation": str(st.get("explanation") or "")[:1500]})
    structured = bool(obj and steps)
    final = str((obj or {}).get("final_answer") or "")[:300]
    sol = {"given": str((obj or {}).get("given") or "")[:600], "find": str((obj or {}).get("find") or "")[:600], "formula": str((obj or {}).get("formula") or "")[:600],
           "verification": str((obj or {}).get("verification") or "")[:1500], "follow_up_question": str((obj or {}).get("follow_up_question") or "")[:500], "final_answer": final}
    if structured:
        lines = [x["expression"] for x in steps if x["expression"]]
        ver = run_math(verify_solution, req, lines, final) if (lines or req) else {"steps": [], "final": {"status": "UNVERIFIED", "detail": "Nothing to check."}}
        it = iter(ver["steps"])
        for i, st in enumerate(steps):
            v = next(it) if st["expression"] else None
            st.update(index=i, **(({k: v[k] for k in ("status", "detail", "detected_operation", "possible_skipped_steps")}) if v else
                      {"status": "NOT_APPLICABLE", "detail": "Verbal step (no expression to check).", "detected_operation": None, "possible_skipped_steps": False}))
        sol["final_answer_check"] = ver["final"]
    else:
        steps = []; sol["final_answer_check"] = {"status": "UNVERIFIED", "detail": "The AI did not return a structured solution, so nothing was machine-checked."}
        sol["verification"] = res.text[:3000]
    sol["steps"] = steps
    statuses = [x["status"] for x in steps]
    md = math_md(sol, computation) if structured else res.text
    cid = save(user, "math", b.conversation_id, title_of(b.message), b.message, md, res, {"structured": structured, "summary": _summary(statuses)})
    return {"conversation_id": cid, "structured": structured, "solution": sol, "computation": computation, "summary": _summary(statuses),
            "answer_markdown": md, "disclaimer": DISCLAIMER, "usage": usage(res)}

@bp.post("/explain-steps")
@require_auth
@idempotent("explain")
def explain():
    b, user = parse_json(Explain), g.auth_user
    check_daily_limit(user); mode, style, lang = prefs(b, user)
    checked = run_math(check_steps, b.steps)
    notes = "\n".join(f"{c['index'] + 1}. {c['status']}: {c['detail']}" + (f" [{c['detected_operation']}]" if c["detected_operation"] else "") + (" [possible skipped steps]" if c["possible_skipped_steps"] else "") for c in checked)
    text = data_block("Student's lines", "\n".join(f"{i + 1}. {l}" for i, l in enumerate(b.steps))) + "\n\nSymPy verification (authoritative):\n" + notes
    res = ai_call(build_system("explain", mode, style, lang), history(user, b.conversation_id) + [{"role": "user", "content": text}], json_mode=True)
    obj = parse_model_json(res.text) or {}
    expl = {}
    for e in obj.get("steps", []) if isinstance(obj.get("steps"), list) else []:
        if isinstance(e, dict) and isinstance(e.get("index"), int) and 1 <= e["index"] <= len(b.steps): expl[e["index"] - 1] = e
    steps = [{**c, "what_happened": str(expl.get(c["index"], {}).get("what_happened") or "")[:800], "why": str(expl.get(c["index"], {}).get("why") or "")[:800]} for c in checked]
    lst = lambda k: [str(x)[:500] for x in obj.get(k, [])[:6]] if isinstance(obj.get(k), list) else []
    d = {"overview": str(obj.get("overview") or "")[:1500], "steps": steps, "missing_steps_notes": str(obj.get("missing_steps_notes") or "")[:1500],
         "alternative_methods": lst("alternative_methods"), "corrections": lst("corrections"), "structured": bool(obj),
         "has_errors": any(c["status"] == "INCORRECT" for c in checked), "summary": _summary([c["status"] for c in checked]), "disclaimer": DISCLAIMER}
    md = explain_md(d) if obj else res.text
    cid = save(user, "explain", b.conversation_id, title_of(b.steps[0]), "\n".join(b.steps), md, res, {"summary": d["summary"]})
    return {"conversation_id": cid, **d, "answer_markdown": md, "usage": usage(res)}
